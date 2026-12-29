"""Entra sign-in for the web app (authorization code flow with PKCE, through MSAL).

The token is for Foundry (https://ai.azure.com) and stays on the server. The browser only gets a random
session cookie, so page code never sees a token.
"""
from __future__ import annotations

from typing import Any, Optional

SCOPES = ["https://ai.azure.com/user_impersonation"]


class SignIn:
    def __init__(self, tenant_id: str, client_id: str, client_secret: str, redirect_uri: str):
        self.tenant_id, self.client_id = tenant_id, client_id
        self._secret, self.redirect_uri = client_secret, redirect_uri

    def new_client(self) -> Any:
        """One MSAL client, with its own token cache, per browser session."""
        import msal
        return msal.ConfidentialClientApplication(
            self.client_id, client_credential=self._secret, token_cache=msal.TokenCache(),
            authority=f"https://login.microsoftonline.com/{self.tenant_id}")

    def start(self, client: Any) -> dict:
        return client.initiate_auth_code_flow(SCOPES, redirect_uri=self.redirect_uri, prompt="select_account")

    def finish(self, client: Any, flow: dict, query: dict) -> dict:
        """The person's ID token claims. Raises ValueError if anything doesn't match."""
        result = client.acquire_token_by_auth_code_flow(flow, query)      # checks state, PKCE and nonce
        if "error" in result:
            raise ValueError(result.get("error_description") or result["error"])
        claims = result.get("id_token_claims") or {}
        if claims.get("tid") != self.tenant_id:
            raise ValueError("Signed in to a different tenant")
        return claims

    def token(self, client: Any) -> Optional[str]:
        """An access token from the cache, refreshed if it's about to expire. None means sign in again."""
        accounts = client.get_accounts()
        if not accounts:
            return None
        result = client.acquire_token_silent(SCOPES, account=accounts[0])
        return (result or {}).get("access_token")
