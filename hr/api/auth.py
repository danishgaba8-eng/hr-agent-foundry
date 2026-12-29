"""Microsoft Entra ID sign-in.

AUTH_MODE=off (local work and tests): the caller is DEMO_USER, or the X-Demo-User header,
so you can try the three demo identities without signing in.

AUTH_MODE=entra: a bearer token for this API's app registration is required. The token's
signature, issuer, audience and expiry are checked, and the caller's email is taken from
the token. That email decides which employee record and which access rules apply.
"""
from __future__ import annotations

from typing import Callable, Optional

EMAIL_CLAIMS = ("preferred_username", "upn", "email", "unique_name")


class AuthError(Exception):
    def __init__(self, status: int, detail: str):
        super().__init__(detail)
        self.status, self.detail = status, detail


class Authenticator:
    def __init__(self, auth_mode: str, tenant_id: str = "", client_id: str = "", demo_user: str = "",
                 key_resolver: Optional[Callable[[str], object]] = None):
        self.enabled = auth_mode.lower() == "entra"
        self.tenant_id, self.client_id, self.demo_user = tenant_id, client_id, demo_user
        self._resolve = key_resolver
        if self.enabled and not (tenant_id and client_id):
            raise ValueError("AUTH_MODE=entra needs ENTRA_TENANT_ID and ENTRA_API_CLIENT_ID")

    def _key(self, token: str):
        if self._resolve is None:
            import jwt
            client = jwt.PyJWKClient(f"https://login.microsoftonline.com/{self.tenant_id}/discovery/v2.0/keys",
                                     cache_keys=True, lifespan=3600)
            self._resolve = lambda t: client.get_signing_key_from_jwt(t).key
        return self._resolve(token)

    def email(self, token: Optional[str], demo_header: Optional[str] = None) -> str:
        if not self.enabled:
            return demo_header or self.demo_user
        if not token:
            raise AuthError(401, "Sign in required: send an Entra ID bearer token")
        import jwt
        try:
            claims = jwt.decode(
                token, self._key(token), algorithms=["RS256"],
                audience=[self.client_id, f"api://{self.client_id}"],
                issuer=[f"https://login.microsoftonline.com/{self.tenant_id}/v2.0", f"https://sts.windows.net/{self.tenant_id}/"],
                options={"require": ["exp", "iss", "aud"]},
            )
        except jwt.ExpiredSignatureError:
            raise AuthError(401, "Token expired: get a new one")
        except jwt.PyJWKClientConnectionError:       # Entra's signing keys couldn't be fetched: not the token's fault
            raise AuthError(503, "Sign-in check is unavailable: try again")
        except jwt.PyJWTError as e:
            raise AuthError(401, f"Invalid token: {e}")
        for c in EMAIL_CLAIMS:
            value = claims.get(c)
            if value and "@" in value:
                # v1 tokens for guest users carry unique_name as "live.com#user@outlook.com"
                return value.split("#", 1)[-1]
        raise AuthError(403, "The token has no email or user principal name")
