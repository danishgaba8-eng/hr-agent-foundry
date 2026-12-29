"""Lab 11: answer clean-up, and the web app's sign-in, consent and session rules (Entra and Foundry are stand-ins)."""
import json

import httpx2
import pytest
from starlette.testclient import TestClient

from hr.web.answer import clean_text, read_response
from hr.web.app import build_app
from hr.web.foundry import FoundryAgent

BASE = "http://localhost:8030"
POST = {"origin": BASE}


def message(text, annotations=()):
    return {"type": "message", "content": [{"type": "output_text", "text": text, "annotations": list(annotations)}]}


@pytest.mark.parametrize("raw, shown", [
    ("Give 30 days' notice (HR-POL-01, clause 2.4)【4:0†source】.", "Give 30 days' notice (HR-POL-01, clause 2.4)."),
    ("Give notice【4:0†HR-POL-01 Leave Policy, clause 2.4】.", "Give notice (HR-POL-01, clause 2.4)."),
    ("Rates 【4:1†HR-POL-02, Annex B】", "Rates (HR-POL-02, Annex B)"),
    ("A (HR-POL-01, clause 2.4) 【4:0†HR-POL-01, clause 2.4】", "A (HR-POL-01, clause 2.4)"),
    ("AED 9,924,203.47 in total", "AED 9,924,203.47 in total"),
])
def test_markers(raw, shown):
    assert clean_text(raw) == shown


def test_policies_listed_once():
    out = read_response({"output": [message("X (HR-POL-12, clause 2.2). Y (HR-POL-01, clause 2.4), Z (HR-POL-12, clause 2.3)")]})
    assert out["policies"] == ["HR-POL-12 HR Data Protection and Access", "HR-POL-01 Leave Policy"]


@pytest.mark.parametrize("output", [
    "Pearl: AED 9,924,203.47",
    json.dumps({"kind": "task", "history": [{"parts": [{"text": "Top suppliers?"}]}],
                "artifacts": [{"parts": [{"kind": "text", "text": "Pearl: AED 9,924,203.47"}]}]}),
    [{"type": "output_text", "text": "Pearl: AED 9,924,203.47"}],
])
@pytest.mark.parametrize("kind", ["a2a_call", "a2a_preview_call"])
def test_procurement_label_comes_from_the_call(kind, output):
    out = read_response({"output": [
        {"type": kind, "arguments": json.dumps({"message": "Top suppliers?"}), "status": "completed"},
        {"type": f"{kind}_output", "output": output, "status": "completed"},
        message("IT is over.\nFrom the procurement agent: Pearl leads.")]})
    assert out["procurement"] == {"asked": "Top suppliers?", "answer": "Pearl: AED 9,924,203.47", "failed": False}
    assert out["text"] == "IT is over.\nFrom the procurement agent: Pearl leads."
    assert not out["unconfirmed_procurement"]


def test_claim_without_a_call_is_flagged():
    out = read_response({"output": [message("From the procurement agent: Pearl leads.")]})
    assert out["procurement"] is None and out["unconfirmed_procurement"]


def test_consent_link_must_be_https():
    item = {"type": "oauth_consent_request", "consent_link": "javascript:alert(1)"}
    assert read_response({"output": [item]})["kind"] == "error"
    item["consent_link"] = "https://login.example.com/x"
    assert read_response({"output": [item]}) == {"kind": "consent", "link": "https://login.example.com/x"}


class FakeSignIn:
    def new_client(self):
        return object()

    def start(self, client):
        return {"auth_uri": "https://login.microsoftonline.com/x", "state": "s1"}

    def finish(self, client, flow, query):
        if query.get("state") != flow["state"]:
            raise ValueError("state mismatch")
        return {"name": "Danish", "preferred_username": "danish@example.com"}

    def token(self, client):
        return "user-token"


@pytest.fixture
def web():
    calls, replies = [], []

    def foundry(request):
        calls.append(request)
        reply = replies.pop(0)
        return reply if isinstance(reply, httpx2.Response) else httpx2.Response(200, json=reply)

    agent = FoundryAgent("https://f.example.com/api/projects/p", "hr-assistant-a2a", httpx2.MockTransport(foundry), retry_seconds=0)
    with TestClient(build_app(FakeSignIn(), agent, BASE), base_url=BASE, follow_redirects=False) as client:
        yield client, calls, replies


def sign_in(client):
    client.get("/login")
    assert client.get("/auth/callback?state=s1&code=c").headers["location"] == "/"


def test_sign_in_required_and_state_checked(web):
    client, calls, _ = web
    assert client.post("/api/chat", json={"message": "hi"}, headers=POST).status_code == 401
    client.get("/login")
    assert client.get("/auth/callback?state=wrong&code=c").headers["location"] == "/?signin=failed"
    assert client.get("/api/me").json() == {"signed_in": False}
    assert not calls


def test_cookie_changes_at_sign_in_and_dies_at_sign_out(web):
    client, _, _ = web
    client.get("/login")
    before = client.cookies["hr_chat"]
    reply = client.get("/auth/callback?state=s1&code=c")
    assert "HttpOnly" in reply.headers["set-cookie"] and client.cookies["hr_chat"] != before
    after = client.cookies["hr_chat"]
    client.post("/logout", headers=POST)
    client.cookies.set("hr_chat", after)
    assert client.get("/api/me").json()["signed_in"] is False


def test_each_question_carries_the_persons_token_and_the_conversation(web):
    client, calls, replies = web
    sign_in(client)
    replies += [{"id": "r1", "output": [message("One")]}, {"id": "r2", "output": [message("Two")]}]
    assert client.post("/api/chat", json={"message": "a"}, headers=POST).json()["text"] == "One"
    client.post("/api/chat", json={"message": "b"}, headers=POST)
    assert calls[0].url.path.endswith("/agents/hr-assistant-a2a/endpoint/protocols/openai/responses")
    assert calls[0].headers["authorization"] == "Bearer user-token"
    assert "previous_response_id" not in json.loads(calls[0].content)
    assert json.loads(calls[1].content)["previous_response_id"] == "r1"


def test_consent_then_the_same_question_again(web):
    client, calls, replies = web
    sign_in(client)
    replies += [{"id": "r1", "output": [{"type": "oauth_consent_request", "consent_link": "https://c.example.com/"}]},
                {"id": "r2", "output": [message("16 days")]}]
    assert client.post("/api/chat", json={"message": "My leave?"}, headers=POST).json()["kind"] == "consent"
    assert client.post("/api/resume", json={}, headers=POST).json()["text"] == "16 days"
    assert json.loads(calls[1].content) == {"input": "My leave?", "store": True, "previous_response_id": "r1"}


def test_other_sites_cannot_post(web):
    client, calls, _ = web
    sign_in(client)
    assert client.post("/api/chat", json={"message": "hi"}, headers={"origin": "https://evil.example"}).status_code == 403
    assert not calls


def test_errors_are_plain_words(web):
    client, _, replies = web
    sign_in(client)
    replies += [httpx2.Response(403, json={"error": {"code": "x", "message": "secret detail"}}),
                httpx2.Response(400, json={"error": {"code": "content_filter"}})]
    first = client.post("/api/chat", json={"message": "a"}, headers=POST)
    assert first.status_code == 403 and "Foundry Agent Consumer" in first.text and "secret detail" not in first.text
    assert "safety filter" in client.post("/api/chat", json={"message": "a"}, headers=POST).text


def test_only_files_from_your_own_answers(web):
    client, calls, replies = web
    sign_in(client)
    note = {"type": "container_file_citation", "container_id": "cntr_1", "file_id": "cfile_1", "filename": "chart.png"}
    replies += [{"id": "r1", "output": [message("Chart", [note])]}, httpx2.Response(200, content=b"PNG")]
    shown = client.post("/api/chat", json={"message": "chart"}, headers=POST).json()["files"]
    assert shown == [{"url": "/files/0", "name": "chart.png", "image": True}]
    assert client.get("/files/0").content == b"PNG"
    assert client.get("/files/1").status_code == 404


def test_page_and_safety_headers(web):
    client, _, _ = web
    page = client.get("/")
    assert "Sign in with Microsoft" in page.text and "script-src 'self'" in page.headers["content-security-policy"]
    assert client.get("/static/app.js").headers["content-type"].startswith("text/javascript")


def test_a_waking_tool_server_gets_one_more_try(web):
    client, calls, replies = web
    sign_in(client)
    waking = httpx2.Response(400, json={"error": {"code": "tool_user_error"}})
    replies += [waking, {"id": "r1", "output": [message("16 days")]}, waking, waking]
    assert client.post("/api/chat", json={"message": "a"}, headers=POST).json()["text"] == "16 days"
    assert len(calls) == 2
    assert "didn't answer" in client.post("/api/chat", json={"message": "b"}, headers=POST).text
    assert len(calls) == 4
