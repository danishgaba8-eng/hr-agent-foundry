"""Calls the HR MCP server as a signed-in person, outside any model.

The workflow uses this for the steps that decide things (who the user is, whether the request passes policy,
whether the approver may approve), so those results come from code, not from an agent's reading of them.
"""
from __future__ import annotations

import json
from typing import Any, Optional

import httpx2
from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client


class HrTools:
    def __init__(self, url: str, token: Optional[str] = None, subscription_key: Optional[str] = None,
                 demo_user: Optional[str] = None):
        self.url = url
        self.headers = {}
        if token:
            self.headers["Authorization"] = f"Bearer {token}"
        if subscription_key:
            self.headers["Ocp-Apim-Subscription-Key"] = subscription_key
        if demo_user:                       # only honoured by a server running with AUTH_MODE=off
            self.headers["X-Demo-User"] = demo_user

    async def call(self, tool: str, arguments: Optional[dict[str, Any]] = None) -> dict:
        async with httpx2.AsyncClient(headers=self.headers, timeout=60) as http:
            async with streamable_http_client(self.url, http_client=http) as streams:
                read, write = streams[0], streams[1]
                async with ClientSession(read, write) as session:
                    await session.initialize()
                    result = await session.call_tool(tool, arguments or {})
        text = "".join(getattr(c, "text", "") for c in getattr(result, "content", []) or [])
        try:
            return json.loads(text)
        except json.JSONDecodeError:
            return {"status": "error", "message": text[:500]}


def unwrap(response: dict) -> dict:
    """The server answers {"status": "ok", "data": ...}; anything else stops the workflow with its reason."""
    if response.get("status") != "ok":
        raise PermissionError(response.get("reason") or response.get("message") or str(response))
    return response["data"]
