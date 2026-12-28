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
