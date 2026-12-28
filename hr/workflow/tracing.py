"""Lab 10: traces for the leave workflow, sent to the Foundry project's Application Insights.

One leave request is one trace: the agents' model calls (Agent Framework's own spans), every HR MCP call,
and the approval gate, with the decision the code made at each step. Messages and answers are not recorded
(enable_sensitive_data=False): an HR trace keeps IDs, policy references and outcomes, never what people wrote.

The connection string comes from the Foundry project (your az login), so no key is needed in .env.
TRACING=off turns it all off. Without the tracing packages installed, every helper here does nothing.
"""
from __future__ import annotations

import os
from contextlib import contextmanager
from typing import Any, Iterator, Optional

try:
    from opentelemetry import trace as _otel
except ImportError:                                  # tracing packages not installed: helpers do nothing
    _otel = None

TRACER_NAME = "hr.workflow"


def setup_tracing(project_endpoint: str) -> bool:
    """Send traces to the project's Application Insights. Returns False if tracing stays off."""
    if os.environ.get("TRACING", "on").strip().lower() in {"off", "0", "false", "no"}:
        return False
    try:
        from agent_framework.observability import create_resource, enable_instrumentation
        from azure.ai.projects import AIProjectClient
        from azure.identity import AzureCliCredential
        from azure.monitor.opentelemetry import configure_azure_monitor
    except ImportError as e:
        print(f"[Tracing off: {e.name} is not installed. Run: uv sync --group workflow]")
        return False

    conn = os.environ.get("APPLICATIONINSIGHTS_CONNECTION_STRING")
    if not conn:
        try:
            conn = _connection_string_from_project(project_endpoint, AIProjectClient, AzureCliCredential())
        except Exception as e:                       # tracing must never stop the workflow
            print(f"[Tracing off: couldn't get the Application Insights connection string ({e}). "
                  "Copy it from Azure portal -> Application Insights -> Overview -> Connection String "
                  "into APPLICATIONINSIGHTS_CONNECTION_STRING in .env.]")
            return False
    if not conn:
        print("[Tracing off: the Foundry project has no Application Insights connected.]")
        return False

    os.environ.setdefault("OTEL_SERVICE_NAME", "hr-leave-workflow")
    configure_azure_monitor(connection_string=conn, resource=create_resource())
    enable_instrumentation(enable_sensitive_data=False)
    return True


def _connection_string_from_project(project_endpoint: str, project_client_cls: Any, credential: Any) -> Optional[str]:
    """The project's Application Insights connection string.

    The SDK only hands it out when the project connects to Application Insights with a key. When the connection
    uses Entra ID ("does not use API Key credentials"), read it from the Application Insights resource instead,
    as the signed-in user (needs Reader on the resource).
    """
    with project_client_cls(endpoint=project_endpoint, credential=credential) as project:
        try:
            return project.telemetry.get_application_insights_connection_string()
        except ValueError:
            resource_id = _app_insights_resource_id(project.connections.list())
    if not resource_id:
        return None
    return _arm_connection_string(resource_id, credential)


def _app_insights_resource_id(connections: Any) -> Optional[str]:
    """The Azure resource ID of the project's Application Insights connection, if it has one."""
    for c in connections:
        kind = str(getattr(c, "type", "") or getattr(c, "connection_type", "")).lower().replace("_", "")
        target = str(getattr(c, "target", "") or "")
        if ("appinsights" in kind or "applicationinsights" in kind) and target.lower().startswith("/subscriptions/"):
            return target
    return None


def _arm_connection_string(resource_id: str, credential: Any) -> Optional[str]:
    """Read properties.ConnectionString of an Application Insights resource through Azure Resource Manager."""
    import json
    import urllib.request

    token = credential.get_token("https://management.azure.com/.default").token
    url = f"https://management.azure.com{resource_id}?api-version=2020-02-02"
    req = urllib.request.Request(url, headers={"Authorization": f"Bearer {token}"})
    with urllib.request.urlopen(req, timeout=30) as resp:
        return json.load(resp).get("properties", {}).get("ConnectionString")


def _clean(attributes: dict[str, Any]) -> dict[str, Any]:
    """OpenTelemetry attributes must be str, bool, int, float or lists of those; drop None, stringify the rest."""
    out: dict[str, Any] = {}
    for key, value in attributes.items():
        if value is None:
            continue
        if isinstance(value, (str, bool, int, float)):
            out[key] = value
        elif isinstance(value, (list, tuple)):
            out[key] = [v if isinstance(v, (str, bool, int, float)) else str(v) for v in value]
        else:
            out[key] = str(value)
    return out


@contextmanager
def span(name: str, **attributes: Any) -> Iterator[Optional[Any]]:
    """A child span of whatever is current (yields None when tracing isn't installed)."""
    if _otel is None:
        yield None
        return
    with _otel.get_tracer(TRACER_NAME).start_as_current_span(name, attributes=_clean(attributes)) as s:
        yield s


def note(**attributes: Any) -> None:
    """Add attributes to the current span, e.g. the outcome of a decision made in code."""
    if _otel is None:
        return
    current = _otel.get_current_span()
    for key, value in _clean(attributes).items():
        current.set_attribute(key, value)


def event(name: str, **attributes: Any) -> None:
    """Record a point in time on the current span, e.g. 'paused for approval'."""
    if _otel is None:
        return
    _otel.get_current_span().add_event(name, attributes=_clean(attributes))


def trace_id() -> Optional[str]:
    """The current trace ID as Foundry shows it (32 hex characters), to print next to the result."""
    if _otel is None:
        return None
    ctx = _otel.get_current_span().get_span_context()
    return format(ctx.trace_id, "032x") if ctx and ctx.trace_id else None
