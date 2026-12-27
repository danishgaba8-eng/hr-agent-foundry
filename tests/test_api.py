import pytest

pytest.importorskip("fastapi")
pytest.importorskip("httpx")
from fastapi.testclient import TestClient  # noqa: E402

from conftest import APPROVER, DANISH, HR_HEAD  # noqa: E402


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("AUDIT_DB", str(tmp_path / "audit.db"))
    from hr.config import get_settings
    from hr.api import main
    get_settings.cache_clear(); main.get_runner.cache_clear(); main.get_authenticator.cache_clear()
    return TestClient(main.app)


def test_me_as_demo_user(client):
    assert client.get("/v1/me").json()["employee_id"] == "EMP-0032"


def test_role_switch_by_header(client):
    assert client.get("/v1/workforce/headcount", headers={"X-Demo-User": DANISH}).status_code == 403
    assert client.get("/v1/workforce/headcount", headers={"X-Demo-User": HR_HEAD}).json()["total"]["employees"] == 275
    assert client.get("/v1/team/leave", headers={"X-Demo-User": APPROVER}).json()["count"] == 3


def test_leave_check_route(client):
    r = client.post("/v1/leave/check", json={"start_date": "2026-12-21", "working_days": 5})
    assert r.status_code == 200 and r.json()["verdict"] == "not_allowed"


def test_bad_input_is_422(client):
    assert client.get("/v1/compliance/everything", headers={"X-Demo-User": HR_HEAD}).status_code == 422


def test_entra_mode_requires_token(client, monkeypatch):
    from hr.api import main
    from hr.api.auth import Authenticator
    main.app.dependency_overrides[main.get_authenticator] = lambda: Authenticator("entra", "tid", "cid")
    try:
        assert client.get("/v1/me").status_code == 401
    finally:
        main.app.dependency_overrides.clear()
