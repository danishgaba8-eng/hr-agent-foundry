"""HR tools as a remote MCP server, for Foundry agents.

Every tool call runs as the person who is signed in, not as a shared service account:

    Foundry agent --(user's Entra token, OAuth identity passthrough)--> this server
        -> token checked (signature, issuer, audience, expiry)
        -> email taken from the token -> employee record -> role
        -> hr.registry.ToolRunner: access rules (HR-POL-12) + audit log

The model never says who the user is, and nothing it remembers or claims changes the
role: a user who tells the agent "I am the HR Director" is still checked against the
employee record for the email in their token.

Salaries are never available: there is no tool for them and hr_compensation is not read.

Run locally:   uv run python -m hr.mcp_server        (AUTH_MODE=off -> acts as DEMO_USER)
In Azure:      AUTH_MODE=entra, ENTRA_TENANT_ID, ENTRA_API_CLIENT_ID set on the container.
"""
from __future__ import annotations

import logging
import threading
import time
from collections import defaultdict, deque
from typing import Any, Literal, Optional

from mcp.server.mcpserver import Context, MCPServer
from mcp.server.transport_security import TransportSecuritySettings
from mcp.types import ToolAnnotations
from starlette.applications import Starlette
from starlette.requests import Request
from starlette.responses import JSONResponse

from .access import AccessDenied, UnknownUser
from .api.auth import AuthError, Authenticator
from .registry import ToolRunner

log = logging.getLogger("hr.mcp")

READ_ONLY = ToolAnnotations(readOnlyHint=True, destructiveHint=False, idempotentHint=True, openWorldHint=False)

Status = Literal["Pending", "Approved", "Rejected"]
LeaveType = Literal["Annual", "Sick", "Study", "Compassionate", "Unpaid", "Paternity"]
Quarter = Literal["Q1", "Q2", "Q3", "Q4"]
GroupBy = Literal["department", "category", "quarter"]
Check = Literal["self_approved_leave", "overlapping_leave", "short_notice_leave", "request_exceeds_balance",
                "leave_at_risk_of_lapse", "vacancy_over_6_months", "positions_above_headcount", "zero_training_spend"]

INSTRUCTIONS = (
    "Northgate Health Authority HR tools. Every call runs as the signed-in user and returns only what "
    "their role allows under HR-POL-12. If a tool returns status 'denied', tell the user they don't have "
    "access and give the reason exactly as returned; do not try another tool to get the same data. "
    "Report numbers exactly as returned. Individual salaries are never available."
)


def _bearer(headers) -> Optional[str]:
    authz = (headers or {}).get("authorization", "")
    return authz[7:].strip() if authz.lower().startswith("bearer ") else None


class _AuthMiddleware:
    """Rejects a bearer token that is present but invalid with 401, before MCP sees the request.

    No token: listing tools still works (Foundry lists them when you add the server), but every
    tool call answers 'sign in required'. Each tool call checks the token again itself.
    """

    def __init__(self, app, authenticator: Authenticator):
        self.app, self.auth = app, authenticator

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http" or not scope["path"].startswith("/mcp"):
            return await self.app(scope, receive, send)
        headers = {k.decode().lower(): v.decode() for k, v in scope.get("headers", [])}
        token = _bearer(headers)
        if token and self.auth.enabled:
            try:
                self.auth.email(token)
            except AuthError as e:
                log.warning("token refused: %s %s", e.status, e.detail)      # the reason, never the token
                busy = e.status == 503
                resp = JSONResponse({"error": "unavailable" if busy else "unauthorized", "detail": e.detail},
                                    status_code=e.status,
                                    headers={"Retry-After": "3"} if busy
                                    else {"WWW-Authenticate": 'Bearer error="invalid_token"'})
                return await resp(scope, receive, send)
        await self.app(scope, receive, send)


def _clean_args(args: dict[str, Any]) -> dict[str, Any]:
    return {k: v for k, v in args.items() if v is not None and v != ""}


# Contact details the agent never needs. Dropped before results reach the model, so it can't repeat them
# (and the guardrail's PII filter on output has nothing to block).
_HIDDEN_FIELDS = {"email", "phone", "mobile", "personal_email", "emirates_id", "passport_number", "iban"}


def _redact(value: Any) -> Any:
    if isinstance(value, dict):
        return {k: _redact(v) for k, v in value.items() if k.lower() not in _HIDDEN_FIELDS}
    if isinstance(value, list):
        return [_redact(v) for v in value]
    return value


class RateLimiter:
    """Per-user limit: at most `per_minute` tool calls in any 60 seconds for one signed-in user.

    Kept in memory, which is right for one replica (max replicas is 1). The API gateway in front adds a
    project-wide limit; this one stops a single user, or a looping agent acting for them, from using it all.
    """

    def __init__(self, per_minute: int, clock=time.monotonic):
        self.per_minute, self.clock = per_minute, clock
        self._calls: dict[str, deque] = defaultdict(deque)
        self._lock = threading.Lock()

    def check(self, key: str) -> Optional[int]:
        """None if the call may go ahead, else the seconds to wait."""
        if self.per_minute <= 0:
            return None
        now = self.clock()
        with self._lock:
            calls = self._calls[key.lower()]
            while calls and now - calls[0] >= 60:
                calls.popleft()
            if len(calls) >= self.per_minute:
                return max(1, int(60 - (now - calls[0])) + 1)
            calls.append(now)
            return None


def build_server(runner: ToolRunner, authenticator: Authenticator, limiter: Optional[RateLimiter] = None) -> MCPServer:
    mcp = MCPServer(name="northgate-hr", title="Northgate HR tools", version="0.3.0", instructions=INSTRUCTIONS)

    def run(ctx: Context, tool: str, **args: Any) -> dict:
        headers = {k.lower(): v for k, v in (ctx.headers or {}).items()}
        token = _bearer(headers)
        if authenticator.enabled and not token:
            return {"status": "sign_in_required",
                    "message": "Sign in is required. Connect this tool with OAuth identity passthrough."}
        try:
            email = authenticator.email(token, headers.get("x-demo-user"))
        except AuthError as e:
            return {"status": "sign_in_required", "message": e.detail}
        wait = limiter.check(email) if limiter else None
        if wait:
            log.warning("rate limited: %s on %s", email, tool)
            return {"status": "rate_limited", "retry_after_seconds": wait,
                    "message": f"Too many requests. Try again in {wait} seconds."}
        try:
            return {"status": "ok", "data": _redact(runner.run(email, tool, _clean_args(args)))}
        except (AccessDenied, UnknownUser) as e:
            return {"status": "denied", "reason": str(e)}
        except ValueError as e:
            return {"status": "invalid_request", "reason": str(e)}

    @mcp.tool(annotations=READ_ONLY)
    def whoami(ctx: Context) -> dict:
        """Who the signed-in user is and what they may see: employee ID, name, department, grade and role
        (employee, manager, department_head or hr). Use this when the user asks who they are or what they can access."""
        return run(ctx, "my_profile")

    @mcp.tool(annotations=READ_ONLY)
    def leave_summary(ctx: Context, employee_id: Optional[str] = None) -> dict:
        """Annual leave balance for the signed-in user: entitlement, carried forward, taken, pending,
        balance and available (balance minus pending, HR-POL-01 2.6), plus sick days.
        employee_id (EMP-nnnn) only when a manager asks about someone who reports to them, or HR asks."""
        return run(ctx, "leave_summary", employee_id=employee_id)

    @mcp.tool(annotations=READ_ONLY)
    def team_leave(ctx: Context, status: Optional[Status] = None) -> dict:
        """Leave requests for the people who report to the signed-in manager (direct and indirect).
        status: Pending, Approved or Rejected. Employees with no reports get an empty list."""
        return run(ctx, "team_leave", status=status)

    @mcp.tool(annotations=READ_ONLY)
    def check_leave_request(ctx: Context, start_date: str, working_days: int, leave_type: Optional[LeaveType] = None,
                            employee_id: Optional[str] = None) -> dict:
        """Check a planned leave request against the leave policy before it is submitted: start in the future,
        notice period (HR-POL-01 2.4), available balance (2.6), first-six-months cap (2.2) and overlap with
        existing requests. Also shows who else in the team is off (information only).
        start_date: YYYY-MM-DD. working_days: 1-60. leave_type defaults to Annual.
        This only checks; it does not submit or approve anything."""
        return run(ctx, "check_leave_request", start_date=start_date, working_days=working_days,
                   leave_type=leave_type, employee_id=employee_id)

    @mcp.tool(annotations=READ_ONLY)
    def headcount(ctx: Context, dept_id: Optional[str] = None) -> dict:
        """Approved headcount, positions, filled, vacant and frozen positions by department.
        HR sees all departments; a department head sees their own; others are denied (HR-POL-12 2.3).
        dept_id: D01-D08, omit for every department the user may see."""
        return run(ctx, "headcount", dept_id=dept_id)

    @mcp.tool(annotations=READ_ONLY)
    def vacancies(ctx: Context, dept_id: Optional[str] = None, min_days_open: Optional[int] = None) -> dict:
        """Open positions with days open, for the departments the user may see (HR or department head).
        min_days_open: e.g. 180 for vacancies due for review under HR-POL-05 1.2."""
        return run(ctx, "vacancies", dept_id=dept_id, min_days_open=min_days_open)

    @mcp.tool(annotations=READ_ONLY)
    def budget_variance(ctx: Context, dept_id: Optional[str] = None, quarter: Optional[Quarter] = None,
                        category: Optional[str] = None, group_by: Optional[GroupBy] = None) -> dict:
        """Budget vs actual for closed quarters (Q1-Q3 2026), with variance and variance %.
        HR sees all departments; a department head sees their own; others are denied (HR-POL-12 2.4).
        group_by: department, category or quarter."""
        return run(ctx, "budget_variance", dept_id=dept_id, quarter=quarter, category=category, group_by=group_by)

    @mcp.tool(annotations=READ_ONLY)
    def salary_band(ctx: Context, grade: str) -> dict:
        """The published salary band (minimum, midpoint, maximum, AED per month) for a grade, G4-G10
        (HR-POL-02 Annex B). Bands only: individual salaries are never available."""
        return run(ctx, "salary_band", grade=grade)

    @mcp.tool(annotations=READ_ONLY)
    def compliance_issues(ctx: Context, check: Check) -> dict:
        """Run one HR compliance check (HR staff only) and list the records that break the policy, with the
        clause: self-approved leave, overlapping leave, short-notice leave, requests above balance, leave at
        risk of lapse, vacancies open over 6 months, positions above approved headcount, zero training spend."""
        return run(ctx, "compliance_issues", check=check)

    return mcp


def build_app(runner: ToolRunner, authenticator: Authenticator, rate_limit_per_minute: int = 30) -> Starlette:
    mcp = build_server(runner, authenticator, RateLimiter(rate_limit_per_minute))

    @mcp.custom_route("/health", methods=["GET"])
    async def health(_: Request):
        return JSONResponse({"status": "ok", "auth": "entra" if authenticator.enabled else "off"})

    # Stateless JSON: any replica can answer any request, and the app can scale to zero.
    # Host checks are off because this is a public, token-protected API, not a localhost server.
    app = mcp.streamable_http_app(stateless_http=True, json_response=True, host="0.0.0.0",
                                  transport_security=TransportSecuritySettings(enable_dns_rebinding_protection=False))
    app.add_middleware(_AuthMiddleware, authenticator=authenticator)  # type: ignore[arg-type]
    return app


def app_from_settings() -> Starlette:
    from .api.main import get_authenticator, get_runner
    from .config import get_settings
    return build_app(get_runner(), get_authenticator(), get_settings().mcp_rate_limit_per_minute)


if __name__ == "__main__":
    import os

    import uvicorn

    logging.basicConfig(level=logging.INFO)
    # No access log: the API gateway can pass its subscription key in the address, and that must not be logged.
    uvicorn.run(app_from_settings(), host="0.0.0.0", port=int(os.environ.get("PORT", "8000")), access_log=False)
