"""Lab 10 tracing helpers: safe attribute values, and harmless when tracing isn't installed or is off."""
from hr.workflow import tracing


def test_attributes_are_otel_safe():
    out = tracing._clean({"a": "x", "b": 3, "c": None, "d": ["HR-POL-01 2.4", 7], "e": {"k": 1}, "f": True})
    assert out == {"a": "x", "b": 3, "d": ["HR-POL-01 2.4", 7], "e": "{'k': 1}", "f": True}


def test_helpers_never_fail():
    with tracing.span("leave_request", **{"hr.employee_id": "EMP-0032", "hr.note": None}):
        tracing.note(**{"hr.outcome": "approved"})
        tracing.event("policy_check", **{"hr.passed": True})
    assert tracing.trace_id() is None or len(tracing.trace_id()) == 32


def test_tracing_off_switch(monkeypatch):
    monkeypatch.setenv("TRACING", "off")
    assert tracing.setup_tracing("https://example.services.ai.azure.com/api/projects/p") is False


class _Conn:
    def __init__(self, type_, target):
        self.type, self.target = type_, target


class _Project:
    """Stands in for AIProjectClient when the App Insights connection uses Entra ID, not a key."""
    def __init__(self, endpoint, credential):
        self.telemetry = self
        self.connections = self

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def get_application_insights_connection_string(self):
        raise ValueError("Application Insights connection does not use API Key credentials.")

    def list(self):
        return [_Conn("AzureAISearch", "https://x.search.windows.net"),
                _Conn("AppInsights", "/subscriptions/s/resourceGroups/rg/providers/microsoft.insights/components/ai")]


def test_entra_connection_falls_back_to_the_resource(monkeypatch):
    seen = {}

    def fake_arm(resource_id, credential):
        seen["id"] = resource_id
        return "InstrumentationKey=00000000-0000-0000-0000-000000000000"

    monkeypatch.setattr(tracing, "_arm_connection_string", fake_arm)
    conn = tracing._connection_string_from_project("https://p", _Project, credential=None)
    assert conn.startswith("InstrumentationKey=")
    assert seen["id"].endswith("/components/ai")
