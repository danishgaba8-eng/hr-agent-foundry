"""Calls the HR agent in Foundry with the signed-in person's own token."""
from __future__ import annotations

import logging
import re
from typing import Any, Optional

import anyio
import httpx2

log = logging.getLogger("hr.web")
_ID = re.compile(r"^[A-Za-z0-9_-]{1,200}$")


class AgentError(Exception):
    def __init__(self, status: int, message: str, code: str = ""):
        super().__init__(message)
        self.status, self.message, self.code = status, message, code


class FoundryAgent:
    def __init__(self, project_endpoint: str, agent: str, transport: Any = None, retry_seconds: float = 4):
        self.retry_seconds = retry_seconds
        self.project = project_endpoint.rstrip("/")
        self.url = f"{self.project}/agents/{agent}/endpoint/protocols/openai/responses"
        # The first question after a quiet spell wakes the tool servers, which can take over a minute.
        self.http = httpx2.AsyncClient(timeout=httpx2.Timeout(230, connect=20), transport=transport)

    async def close(self) -> None:
        await self.http.aclose()

    async def ask(self, token: str, question: str, previous: Optional[str] = None) -> dict:
        """One question. If a tool server was still waking up, wait a moment and ask once more.
        Asking twice is safe: every tool only reads."""
        try:
            return await self._ask(token, question, previous)
        except AgentError as e:
            if e.code != "tool_user_error":
                raise
            log.info("tool error, asking once more")
            await anyio.sleep(self.retry_seconds)
            return await self._ask(token, question, previous)

    async def _ask(self, token: str, question: str, previous: Optional[str]) -> dict:
        body: dict[str, Any] = {"input": question, "store": True}
        if previous:
            body["previous_response_id"] = previous
        try:
            r = await self.http.post(self.url, params={"api-version": "v1"}, json=body,
                                     headers={"Authorization": f"Bearer {token}"})
        except httpx2.TimeoutException:
            raise AgentError(504, "The agent took too long to answer. It may have been waking up, so please ask again.")
        except httpx2.HTTPError as e:
            log.warning("foundry unreachable: %s", type(e).__name__)
            raise AgentError(502, "I couldn't reach the agent. Check the connection and try again.")
        if r.status_code >= 400:
            raise _error(r)
        data = r.json()
        # Types only, never text: enough to see which tools ran.
        log.info("response status=%s items=%s", data.get("status"),
                 [i.get("type") for i in data.get("output") or [] if isinstance(i, dict)])
        return data

    async def file(self, token: str, container_id: str, file_id: str) -> bytes:
        if not (_ID.match(container_id) and _ID.match(file_id)):
            raise AgentError(400, "Unknown file.")
        try:
            r = await self.http.get(f"{self.project}/openai/v1/containers/{container_id}/files/{file_id}/content",
                                    headers={"Authorization": f"Bearer {token}"})
        except httpx2.HTTPError:
            raise AgentError(502, "I couldn't fetch the file.")
        if r.status_code >= 400:
            raise _error(r)
        return r.content


def _error(r: Any) -> AgentError:
    code = ""
    try:
        code = str((r.json().get("error") or {}).get("code") or "")
    except (ValueError, AttributeError):
        pass
    log.warning("foundry error status=%s code=%s", r.status_code, code)
    if r.status_code == 400 and "content" in code.lower():
        return AgentError(400, "The safety filter blocked this message or its answer. Try asking in another way.")
    if code == "tool_user_error":
        return AgentError(502, "One of the HR tools didn't answer. Wait a few seconds and ask again.", code)
    messages = {
        401: "Your sign-in has expired. Sign out and sign in again.",
        403: "Your account isn't allowed to use this agent. It needs the Foundry Agent Consumer role on the project.",
        404: "The agent wasn't found. Check FOUNDRY_PROJECT_ENDPOINT and WEB_AGENT_NAME.",
        429: "Too many questions at once. Wait a minute and try again.",
    }
    return AgentError(r.status_code, messages.get(r.status_code, "The agent returned an error. Please try again."))
