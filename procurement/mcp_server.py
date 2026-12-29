"""Lab 15: the procurement tools as a remote MCP server for one Foundry agent.

    procurement-desk agent --(its own Entra identity)--> this server --> snapshot.json

There is no signed-in person here, unlike the HR server: the caller is an agent. A request gets in only if its
token was issued by our tenant, for this API, to an identity listed in ALLOWED_CALLERS. An empty list lets
nobody in.

Run locally:  uv run python -m procurement.mcp_server    (AUTH_MODE=off by default)
In Azure:     same image as hr-mcp, started with "-m procurement.mcp_server", plus AUTH_MODE=entra,
              ENTRA_TENANT_ID, API_CLIENT_ID and ALLOWED_CALLERS (comma-separated object IDs).
"""
from __future__ import annotations

import logging
import os
from typing import Any, Callable, Literal, Optional

import jwt
from mcp.server.mcpserver import MCPServer
from mcp.server.transport_security import TransportSecuritySettings
from mcp.types import ToolAnnotations
from starlette.applications import Starlette
from starlette.concurrency import run_in_threadpool
from starlette.requests import Request
from starlette.responses import JSONResponse

from . import tools
from .tools import Category, GroupBy, Metric

log = logging.getLogger("procurement.mcp")
READ_ONLY = ToolAnnotations(readOnlyHint=True, destructiveHint=False, idempotentHint=True, openWorldHint=False)


class Denied(Exception):
    def __init__(self, status: int, detail: str):
        super().__init__(detail)
        self.status, self.detail = status, detail


class CallerCheck:
    def __init__(self, tenant_id: str, client_id: str, allowed: set[str],
                 key_resolver: Optional[Callable[[str], Any]] = None):
        if not (tenant_id and client_id):
            raise ValueError("AUTH_MODE=entra needs ENTRA_TENANT_ID and API_CLIENT_ID")
        self.tenant_id, self.client_id = tenant_id, client_id
        self.allowed = {a.strip().lower() for a in allowed if a.strip()}
        if key_resolver is None:
            keys = jwt.PyJWKClient(f"https://login.microsoftonline.com/{tenant_id}/discovery/v2.0/keys",
                                   cache_keys=True, lifespan=3600)
            key_resolver = lambda t: keys.get_signing_key_from_jwt(t).key  # noqa: E731
        self._key = key_resolver

    def check(self, authorization: str) -> str:
        """The caller's object ID, or Denied."""
        scheme, _, token = authorization.partition(" ")
        if scheme.lower() != "bearer" or not token.strip():
            raise Denied(401, "An Entra ID bearer token is required")
        token = token.strip()
        try:
            claims = jwt.decode(token, self._key(token), algorithms=["RS256"],
                                audience=[self.client_id, f"api://{self.client_id}"],
                                issuer=[f"https://login.microsoftonline.com/{self.tenant_id}/v2.0",
                                        f"https://sts.windows.net/{self.tenant_id}/"],
                                options={"require": ["exp", "iss", "aud"]})
        except jwt.PyJWTError as e:
            raise Denied(401, f"Invalid token: {e}")
        caller = str(claims.get("oid", "")).lower()
        if caller not in self.allowed:
            log.warning("caller not allowed: %s", caller or "no oid")     # the ID to add, if it should be
            raise Denied(403, "This identity may not use the procurement tools")
        return caller


class AuthMiddleware:
    def __init__(self, app, checker: Optional[CallerCheck]):
        self.app, self.checker = app, checker

    async def __call__(self, scope, receive, send):
        if self.checker and scope["type"] == "http" and scope["path"] != "/health":
            headers = {k.decode().lower(): v.decode("latin-1") for k, v in scope["headers"]}
            try:
                await run_in_threadpool(self.checker.check, headers.get("authorization", ""))
            except Denied as e:
                return await JSONResponse({"error": e.detail}, status_code=e.status)(scope, receive, send)
        await self.app(scope, receive, send)


def build_app(checker: Optional[CallerCheck]) -> Starlette:
    mcp = MCPServer(name="northgate-procurement", title="Northgate procurement tools", version="0.1.0",
                    instructions="Read-only supplier, spend and contract figures. Report numbers exactly as returned.")

    @mcp.tool(annotations=READ_ONLY)
    def rank_suppliers(metric: Metric, order: Literal["highest", "lowest"], category: Optional[Category] = None,
                       limit: int = 5) -> dict:
        """Suppliers ranked on one measure over the last 12 months. For 'top suppliers by spend' use
        metric=spend_aed, order=highest. For the worst on delivery use metric=on_time_pct, order=lowest.
        Contractors and consultants are in the category Professional Services; there is no contractor category."""
        return tools.rank_suppliers(metric, order, category, limit)

    @mcp.tool(annotations=READ_ONLY)
    def spend_totals(group_by: GroupBy) -> dict:
        """Total spend in AED over the last 12 months, grouped by supplier category, buying department, month or
        contract status (on or off contract)."""
        return tools.spend_totals(group_by)

    @mcp.tool(annotations=READ_ONLY)
    def contract_terms(supplier_id: Optional[str] = None, category: Optional[Category] = None,
                       status: Literal["active", "expired", "any"] = "active", expiring_before: Optional[str] = None,
                       limit: int = 10) -> dict:
        """Contract dates, value, payment days, lead time and late-delivery penalty, soonest to expire first.
        supplier_id looks like SUP-0004 (get it from rank_suppliers). expiring_before: YYYY-MM-DD."""
        return tools.contract_terms(supplier_id, category, status, expiring_before, limit)

    @mcp.custom_route("/health", methods=["GET"])
    async def health(_: Request):
        return JSONResponse({"status": "ok", "auth": "entra" if checker else "off"})

    app = mcp.streamable_http_app(stateless_http=True, json_response=True, host="0.0.0.0",
                                  transport_security=TransportSecuritySettings(enable_dns_rebinding_protection=False))
    app.add_middleware(AuthMiddleware, checker=checker)  # type: ignore[arg-type]
    return app


def checker_from_env() -> Optional[CallerCheck]:
    mode = os.environ.get("AUTH_MODE", "off").strip().lower()
    if mode == "off":
        return None
    if mode != "entra":
        raise ValueError("AUTH_MODE must be off or entra")
    return CallerCheck(os.environ.get("ENTRA_TENANT_ID", ""), os.environ.get("API_CLIENT_ID", ""),
                       set(os.environ.get("ALLOWED_CALLERS", "").split(",")))


if __name__ == "__main__":
    import uvicorn

    logging.basicConfig(level=logging.INFO)
    uvicorn.run(build_app(checker_from_env()), host="0.0.0.0", port=int(os.environ.get("PORT", "8000")))
