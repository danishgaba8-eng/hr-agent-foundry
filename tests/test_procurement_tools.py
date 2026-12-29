"""Lab 15: the procurement figures, and who may call the server."""
import time

import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa
from starlette.testclient import TestClient

from procurement import tools
from procurement.mcp_server import CallerCheck, build_app

TENANT, API, AGENT = "tenant-1", "api-1", "aaaa-1111"
KEY = rsa.generate_private_key(public_exponent=65537, key_size=2048)
HEADERS = {"Accept": "application/json, text/event-stream"}
LIST = {"jsonrpc": "2.0", "id": 1, "method": "tools/list", "params": {}}


def _token(key=KEY, **changes):
    claims = {"iss": f"https://sts.windows.net/{TENANT}/", "aud": f"api://{API}", "oid": AGENT,
              "exp": int(time.time()) + 600, **changes}
    return jwt.encode(claims, key, algorithm="RS256")


def _status(token=None, allowed=(AGENT,)):
    app = build_app(CallerCheck(TENANT, API, set(allowed), key_resolver=lambda _: KEY.public_key()))
    with TestClient(app) as c:
        extra = {"Authorization": f"Bearer {token}"} if token else {}
        return c.post("/mcp", json=LIST, headers={**HEADERS, **extra}).status_code


def test_figures_match_the_procurement_project():
    # From kpi-expected-values.md in the procurement project.
    totals = tools.spend_totals("category")
    assert totals["total_spend_aed"] == 173145476.21
    assert round(sum(r["spend_aed"] for r in totals["rows"]), 2) == 173145476.21
    late = tools.rank_suppliers("on_time_pct", "lowest", limit=4)["suppliers"]
    assert [(s["supplier_id"], s["on_time_pct"]) for s in late] == [
        ("SUP-0017", 48.6), ("SUP-0004", 50.6), ("SUP-0032", 51.5), ("SUP-0056", 53.3)]


def test_highest_spend_really_is_the_highest():
    rows = tools.rank_suppliers("spend_aed", "highest", "Professional Services")["suppliers"]
    assert rows[0]["supplier_name"] == "Pearl Consulting FZ-LLC" and rows[0]["spend_aed"] == 9924203.47
    assert [r["spend_aed"] for r in rows] == sorted((r["spend_aed"] for r in rows), reverse=True)
    assert {r["category"] for r in rows} == {"Professional Services"}


def test_contract_filters():
    r = tools.contract_terms(supplier_id="SUP-0004")
    assert r["contracts"] and all(c["supplier_id"] == "SUP-0004" and c["status"] == "active" for c in r["contracts"])
    assert all(c["end_date"] < "2027-06-01" for c in tools.contract_terms(expiring_before="2027-06-01")["contracts"])


def test_only_the_listed_agent_gets_in():
    assert _status(_token()) == 200
    assert _status() == 401
    assert _status(_token(oid="someone-else")) == 403
    assert _status(_token(), allowed=()) == 403


@pytest.mark.parametrize("bad", [
    {"aud": "https://ai.azure.com"}, {"iss": "https://sts.windows.net/other/"}, {"exp": int(time.time()) - 60}])
def test_bad_tokens_are_refused(bad):
    assert _status(_token(**bad)) == 401


def test_token_signed_by_someone_else_is_refused():
    assert _status(_token(key=rsa.generate_private_key(public_exponent=65537, key_size=2048))) == 401


def test_server_offers_three_read_only_tools_and_answers():
    with TestClient(build_app(None)) as c:
        listed = c.post("/mcp", json=LIST, headers=HEADERS).json()["result"]["tools"]
        assert {t["name"] for t in listed} == {"rank_suppliers", "spend_totals", "contract_terms"}
        assert all(t["annotations"]["readOnlyHint"] for t in listed)
        call = {"jsonrpc": "2.0", "id": 2, "method": "tools/call", "params": {"name": "rank_suppliers", "arguments": {
            "metric": "spend_aed", "order": "highest", "category": "Professional Services", "limit": 1}}}
        assert "Pearl Consulting" in c.post("/mcp", json=call, headers=HEADERS).text
        call["params"]["arguments"]["category"] = "IT contractor"
        assert c.post("/mcp", json=call, headers=HEADERS).json()["result"]["isError"]
