"""Web chat for the Northgate HR assistant.

    uv run python -m hr.web.app          then open http://localhost:8030

Every question goes to the Foundry agent with the signed-in person's own token, and the HR tools check that
person again (Lab 5). This app never decides who may see what, and it logs no questions or answers.
"""
from __future__ import annotations

import logging
import mimetypes
import os
import secrets
import time
from contextlib import asynccontextmanager
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Optional
from urllib.parse import urlparse

import anyio
from starlette.applications import Starlette
from starlette.requests import Request
from starlette.responses import FileResponse, JSONResponse, RedirectResponse, Response
from starlette.routing import Mount, Route
from starlette.staticfiles import StaticFiles

from .answer import read_response
from .foundry import AgentError, FoundryAgent
from .signin import SignIn

# Windows can have .js registered as text/plain, and the browser then refuses to run it.
mimetypes.add_type("text/javascript", ".js")
mimetypes.add_type("text/css", ".css")

log = logging.getLogger("hr.web")
STATIC = Path(__file__).parent / "static"
COOKIE = "hr_chat"
SESSION_SECONDS = 8 * 3600
MAX_SESSIONS = 200
MAX_QUESTION = 4000
IMAGES = {".png", ".jpg", ".jpeg", ".gif", ".webp"}


@dataclass
class Session:
    client: Any
    created: float = field(default_factory=time.time)
    flow: Optional[dict] = None
    name: str = ""
    email: str = ""
    previous: Optional[str] = None                     # last response, so the agent has the conversation
    waiting: Optional[tuple[str, str]] = None          # (response id, question) while HR tools need consent
    files: list[dict] = field(default_factory=list)
    busy: bool = False


class Sessions:
    """Kept in memory: right for one replica, and a restart only means signing in again."""

    def __init__(self) -> None:
        self._all: dict[str, Session] = {}

    def add(self, session: Session) -> str:
        now = time.time()
        self._all = {k: s for k, s in self._all.items() if now - s.created < SESSION_SECONDS}
        while len(self._all) >= MAX_SESSIONS:
            self._all.pop(next(iter(self._all)))
        key = secrets.token_urlsafe(32)
        self._all[key] = session
        return key

    def get(self, key: Optional[str]) -> Optional[Session]:
        session = self._all.get(key or "")
        return session if session and time.time() - session.created < SESSION_SECONDS else None

    def drop(self, key: Optional[str]) -> None:
        self._all.pop(key or "", None)


def build_app(signin: SignIn, agent: FoundryAgent, base_url: str) -> Starlette:
    sessions = Sessions()
    parts = urlparse(base_url)
    origin, secure = f"{parts.scheme}://{parts.netloc}", parts.scheme == "https"

    def with_cookie(response: Response, key: str) -> Response:
        response.set_cookie(COOKIE, key, max_age=SESSION_SECONDS, httponly=True, secure=secure, samesite="lax")
        return response

    def signed_in(request: Request) -> Optional[Session]:
        session = sessions.get(request.cookies.get(COOKIE))
        return session if session and session.email else None

    def refused(request: Request) -> Optional[JSONResponse]:
        """Only this page may post here."""
        if request.headers.get("origin") != origin:
            return JSONResponse({"kind": "error", "message": f"Open the app at {origin}."}, 403)
        return None

    async def home(_: Request):
        return FileResponse(STATIC / "index.html")

    async def health(_: Request):
        return JSONResponse({"status": "ok"})

    async def login(_: Request):
        client = await anyio.to_thread.run_sync(signin.new_client)
        flow = await anyio.to_thread.run_sync(signin.start, client)
        if "auth_uri" not in flow:
            log.warning("sign-in could not start: %s", flow.get("error"))
            return RedirectResponse("/?signin=failed", 303)
        return with_cookie(RedirectResponse(flow["auth_uri"], 303), sessions.add(Session(client, flow=flow)))

    async def callback(request: Request):
        key = request.cookies.get(COOKIE)
        session = sessions.get(key)
        if not session or not session.flow:
            return RedirectResponse("/?signin=failed", 303)
        flow, session.flow = session.flow, None
        sessions.drop(key)
        try:
            claims = await anyio.to_thread.run_sync(signin.finish, session.client, flow, dict(request.query_params))
        except ValueError as e:
            log.warning("sign-in failed: %s", str(e).splitlines()[0][:300])
            return RedirectResponse("/?signin=failed", 303)
        session.email = claims.get("preferred_username") or claims.get("email") or claims.get("oid") or "signed in"
        session.name = claims.get("name") or session.email
        return with_cookie(RedirectResponse("/", 303), sessions.add(session))      # new cookie after sign-in

    async def logout(request: Request):
        if (no := refused(request)):
            return no
        sessions.drop(request.cookies.get(COOKIE))
        response = JSONResponse({"ok": True})
        response.delete_cookie(COOKIE)
        return response

    async def me(request: Request):
        session = signed_in(request)
        if not session:
            return JSONResponse({"signed_in": False})
        return JSONResponse({"signed_in": True, "name": session.name, "email": session.email})

    async def run(session: Session, question: str, previous: Optional[str]) -> JSONResponse:
        if session.busy:
            return JSONResponse({"kind": "error", "message": "Still working on your last question."}, 409)
        session.busy = True
        try:
            token = await anyio.to_thread.run_sync(signin.token, session.client)
            if not token:
                raise AgentError(401, "Your sign-in has expired. Sign out and sign in again.")
            response = await agent.ask(token, question, previous)
        except AgentError as e:
            return JSONResponse({"kind": "error", "message": e.message}, e.status)
        finally:
            session.busy = False
        result = read_response(response)
        if result["kind"] == "consent":
            session.waiting = (response.get("id", ""), question)
        elif result["kind"] == "answer":
            session.previous, session.waiting = response.get("id"), None
            shown = []
            for f in result.pop("files"):
                session.files.append(f)
                shown.append({"url": f"/files/{len(session.files) - 1}", "name": f["name"],
                              "image": Path(f["name"]).suffix.lower() in IMAGES})
            result["files"] = shown
        return JSONResponse(result)

    async def chat(request: Request):
        if (no := refused(request)):
            return no
        session = signed_in(request)
        if not session:
            return JSONResponse({"kind": "error", "message": "Sign in first."}, 401)
        try:
            question = str((await request.json()).get("message") or "").strip()
        except (ValueError, AttributeError):
            question = ""
        if not question or len(question) > MAX_QUESTION:
            return JSONResponse({"kind": "error", "message": f"Write a question of up to {MAX_QUESTION} characters."}, 422)
        return await run(session, question, session.previous)

    async def resume(request: Request):
        """After the person has allowed the HR tools in the other window: ask the same question again."""
        if (no := refused(request)):
            return no
        session = signed_in(request)
        if not session or not session.waiting:
            return JSONResponse({"kind": "error", "message": "There is no question waiting. Ask it again."}, 409)
        previous, question = session.waiting
        return await run(session, question, previous)

    async def new_chat(request: Request):
        if (no := refused(request)):
            return no
        session = signed_in(request)
        if session:
            session.previous, session.waiting, session.files = None, None, []
        return JSONResponse({"ok": True})

    async def file(request: Request):
        session, number = signed_in(request), request.path_params["number"]
        if not session or number >= len(session.files):         # only files from this person's own answers
            return JSONResponse({"kind": "error", "message": "Unknown file."}, 404)
        f = session.files[number]
        try:
            token = await anyio.to_thread.run_sync(signin.token, session.client)
            data = await agent.file(token or "", f["container_id"], f["file_id"])
        except AgentError as e:
            return JSONResponse({"kind": "error", "message": e.message}, e.status)
        if Path(f["name"]).suffix.lower() in IMAGES:
            return Response(data, media_type=mimetypes.guess_type(f["name"])[0] or "image/png")
        return Response(data, media_type="application/octet-stream",
                        headers={"Content-Disposition": f'attachment; filename="download{Path(f["name"]).suffix[:8]}"'})

    @asynccontextmanager
    async def lifespan(_: Starlette):
        yield
        await agent.close()

    app = Starlette(lifespan=lifespan, routes=[
        Route("/", home), Route("/health", health), Route("/login", login), Route("/auth/callback", callback),
        Route("/logout", logout, methods=["POST"]), Route("/api/me", me),
        Route("/api/chat", chat, methods=["POST"]), Route("/api/resume", resume, methods=["POST"]),
        Route("/api/new", new_chat, methods=["POST"]), Route("/files/{number:int}", file),
        Mount("/static", StaticFiles(directory=STATIC))])
    app.add_middleware(_Headers)
    return app


class _Headers:
    """Browser safety headers on every reply; nothing personal is cached."""
    HEADERS = [(b"content-security-policy", b"default-src 'none'; script-src 'self'; style-src 'self'; img-src 'self'; "
                                            b"connect-src 'self'; base-uri 'none'; form-action 'self'; frame-ancestors 'none'"),
               (b"x-content-type-options", b"nosniff"), (b"referrer-policy", b"same-origin"),
               (b"cache-control", b"no-store")]

    def __init__(self, app: Any):
        self.app = app

    async def __call__(self, scope, receive, send):
        async def send_with_headers(message):
            if message["type"] == "http.response.start":
                names = {n for n, _ in self.HEADERS}
                message["headers"] = [h for h in message.get("headers", []) if h[0].lower() not in names] + self.HEADERS
            await send(message)
        await self.app(scope, receive, send_with_headers if scope["type"] == "http" else send)


def load_env(path: str = ".env") -> None:
    """KEY=VALUE lines from .env; variables that are already set win."""
    if Path(path).exists():
        for line in Path(path).read_text(encoding="utf-8-sig").splitlines():
            key, found, value = line.strip().partition("=")
            if found and not key.startswith("#"):
                os.environ.setdefault(key.strip(), value.strip().strip('"'))


def app_from_env() -> Starlette:
    load_env()
    needed = ["ENTRA_TENANT_ID", "WEB_CLIENT_ID", "WEB_CLIENT_SECRET", "FOUNDRY_PROJECT_ENDPOINT"]
    missing = [n for n in needed if not os.environ.get(n)]
    if missing:
        raise SystemExit(f"Set {', '.join(missing)} in .env (see .env.example).")
    base_url = os.environ.get("WEB_BASE_URL", "").rstrip("/") or "http://localhost:8030"
    return build_app(
        SignIn(os.environ["ENTRA_TENANT_ID"], os.environ["WEB_CLIENT_ID"], os.environ["WEB_CLIENT_SECRET"],
               f"{base_url}/auth/callback"),
        FoundryAgent(os.environ["FOUNDRY_PROJECT_ENDPOINT"], os.environ.get("WEB_AGENT_NAME") or "hr-assistant-a2a"),
        base_url)


if __name__ == "__main__":
    import uvicorn

    logging.basicConfig(level=logging.INFO)
    logging.getLogger("httpx2").setLevel(logging.WARNING)
    application = app_from_env()
    # In a container WEB_HOST is 0.0.0.0; on a laptop only this machine can open the app.
    # The access log is off because the sign-in callback has a one-time code in its address.
    host, port = os.environ.get("WEB_HOST", "127.0.0.1"), int(os.environ.get("WEB_PORT", "8030"))
    print(f"Open {os.environ.get('WEB_BASE_URL') or f'http://localhost:{port}'}")
    uvicorn.run(application, host=host, port=port, access_log=False)
