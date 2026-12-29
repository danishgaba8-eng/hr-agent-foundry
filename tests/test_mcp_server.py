"""The MCP server runs every tool call as the person in the token, never as a shared account."""
import json
import time

import pytest

pytest.importorskip("mcp")
jwt = pytest.importorskip("jwt")
rsa = pytest.importorskip("cryptography.hazmat.primitives.asymmetric.rsa")

from starlette.testclient import TestClient  # noqa: E402

from hr.api.auth import Authenticator  # noqa: E402
from hr.mcp_server import build_app  # noqa: E402

from conftest import AS_OF, DANISH, HR_HEAD  # noqa: E402

TENANT, CLIENT = "tenant-1", "11111111-2222-3333-4444-555555555555"
KEY = rsa.generate_private_key(public_exponent=65537, key_size=2048)
OTHER_KEY = rsa.generate_private_key(public_exponent=65537, key_size=2048)
ACCEPT = {"Accept": "application/json, text/event-stream", "Content-Type": "application/json"}


def token(email_claim: str, value: str, key=KEY, aud=CLIENT, exp_in=600, **extra) -> str:
    now = int(time.time())
    claims = {"iss": f"https://login.microsoftonline.com/{TENANT}/v2.0", "aud": aud, "iat": now, "exp": now + exp_in,
              email_claim: value, **extra}
    return jwt.encode(claims, key, algorithm="RS256")


@pytest.fixture
def client(runner):
    auth = Authenticator("entra", TENANT, CLIENT, key_resolver=lambda _t: KEY.public_key())
    with TestClient(build_app(runner, auth)) as c:
        yield c


def rpc(c, method, params=None, bearer=None, extra=None):
    headers = dict(ACCEPT)
    if bearer:
        headers["Authorization"] = f"Bearer {bearer}"
    headers.update(extra or {})
    return c.post("/mcp", headers=headers, json={"jsonrpc": "2.0", "id": 1, "method": method, "params": params or {}})


def call(c, name, args=None, bearer=None, extra=None) -> dict:
    r = rpc(c, "tools/call", {"name": name, "arguments": args or {}}, bearer, extra)
    assert r.status_code == 200, r.text
    return json.loads(r.json()["result"]["content"][0]["text"])


def test_health_and_tool_list_without_sign_in(client):
    assert client.get("/health").json() == {"status": "ok", "auth": "entra"}
    names = {t["name"] for t in rpc(client, "tools/list").json()["result"]["tools"]}
    assert names == {"whoami", "leave_summary", "team_leave", "check_leave_request", "headcount", "vacancies",
                     "budget_variance", "salary_band", "compliance_issues"}
    assert not any("salar" in n and n != "salary_band" for n in names)


def test_tool_call_without_token_needs_sign_in(client):
    assert call(client, "whoami")["status"] == "sign_in_required"


def test_demo_header_is_ignored_when_sign_in_is_on(client):
    assert call(client, "whoami", extra={"X-Demo-User": HR_HEAD})["status"] == "sign_in_required"


def test_caller_comes_from_the_token(client):
    me = call(client, "whoami", bearer=token("preferred_username", DANISH))
    assert me["status"] == "ok" and me["data"]["employee_id"] == "EMP-0032"
    assert call(client, "leave_summary", bearer=token("preferred_username", DANISH))["data"]["available_to_request_days"] == 16


def test_contact_details_never_reach_the_model(client):
    for name, args in [("whoami", {}), ("leave_summary", {}), ("team_leave", {})]:
        body = json.dumps(call(client, name, args, bearer=token("preferred_username", DANISH)))
        assert "@" not in body and '"email"' not in body, name


def test_each_user_has_their_own_rate_limit(runner):
    auth = Authenticator("entra", TENANT, CLIENT, key_resolver=lambda _t: KEY.public_key())
    with TestClient(build_app(runner, auth, rate_limit_per_minute=3)) as c:
        danish = token("preferred_username", DANISH)
        assert [call(c, "salary_band", {"grade": "G7"}, bearer=danish)["status"] for _ in range(3)] == ["ok"] * 3
        limited = call(c, "salary_band", {"grade": "G7"}, bearer=danish)
        assert limited["status"] == "rate_limited" and limited["retry_after_seconds"] >= 1
        # someone else is not affected
        assert call(c, "salary_band", {"grade": "G7"}, bearer=token("preferred_username", HR_HEAD))["status"] == "ok"


def test_rate_limit_window_moves_on():
    from hr.mcp_server import RateLimiter
    now = [0.0]
    rl = RateLimiter(2, clock=lambda: now[0])
    assert rl.check("a") is None and rl.check("a") is None and rl.check("a")
    now[0] = 61
    assert rl.check("a") is None


def test_employee_is_denied_budget_but_hr_director_is_not(client):
    denied = call(client, "budget_variance", bearer=token("preferred_username", DANISH))
    assert denied["status"] == "denied" and "HR-POL-12" in denied["reason"]
    ok = call(client, "budget_variance", {"group_by": "department"}, bearer=token("preferred_username", HR_HEAD))
    assert ok["status"] == "ok" and len(ok["data"]["rows"]) == 8


def test_claims_in_the_token_other_than_identity_do_not_grant_access(client):
    # a made-up "role" claim, or anything the user told the agent, changes nothing: the employee record decides
    forged = token("preferred_username", DANISH, roles=["HR.Director"], jobTitle="Director of HR")
    assert call(client, "compliance_issues", {"check": "self_approved_leave"}, bearer=forged)["status"] == "denied"


def test_guest_v1_token_email(client):
    me = call(client, "whoami", bearer=token("unique_name", f"live.com#{HR_HEAD}"))
    assert me["data"]["employee_id"] == "EMP-0001"


def test_real_sign_in_address_maps_to_demo_employee(repo, tmp_path):
    from hr.audit import AuditLog
    from hr.registry import ToolRunner, parse_aliases
    runner = ToolRunner(repo, AS_OF, AuditLog(str(tmp_path / "a.db")), parse_aliases(f"Real.Person@Outlook.com={HR_HEAD}"))
    auth = Authenticator("entra", TENANT, CLIENT, key_resolver=lambda _t: KEY.public_key())
    with TestClient(build_app(runner, auth)) as c:
        me = call(c, "whoami", bearer=token("unique_name", "live.com#real.person@outlook.com"))
    assert me["data"]["employee_id"] == "EMP-0001"


@pytest.mark.parametrize("bad", [
    lambda: token("preferred_username", DANISH, key=OTHER_KEY),          # wrong signature
    lambda: token("preferred_username", DANISH, aud="someone-else"),     # wrong audience
    lambda: token("preferred_username", DANISH, exp_in=-60),             # expired
])
def test_invalid_tokens_get_401(client, bad):
    r = rpc(client, "tools/list", bearer=bad())
    assert r.status_code == 401 and "Bearer" in r.headers["www-authenticate"]


def test_unknown_employee_is_denied(client):
    assert call(client, "whoami", bearer=token("preferred_username", "stranger@example.com"))["status"] == "denied"


def test_bad_arguments_are_rejected(client):
    r = call(client, "check_leave_request", {"start_date": "2027-03-08", "working_days": 5, "employee_id": "EMP-0001"},
             bearer=token("preferred_username", DANISH))
    assert r["status"] == "denied"


def test_unreachable_signing_keys_are_not_a_bad_token(runner):
    """Right after a cold start the keys may not be reachable: answer 503 (try again), not 401 (sign in again)."""
    import jwt

    def unreachable(_token):
        raise jwt.PyJWKClientConnectionError("timed out")

    auth = Authenticator("entra", "tenant", "client", key_resolver=unreachable)
    with TestClient(build_app(runner, auth)) as c:
        assert c.post("/mcp", headers={"Authorization": "Bearer x.y.z"}, json={}).status_code == 503
