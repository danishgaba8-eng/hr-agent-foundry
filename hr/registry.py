"""One place that runs an HR tool for a signed-in caller.

The API routes, the Foundry agents' function tools and (later) the MCP server all go
through `ToolRunner.run`, so access checks and the audit log apply the same way
whichever door a request comes in by.
"""
from __future__ import annotations

from datetime import date
from typing import Any, Callable

from . import tools as T
from .access import AccessDenied, Caller, UnknownUser, resolve_caller
from .audit import AuditLog
from .data.repository import Repository

# name -> (function, needs_as_of, JSON schema of the arguments the model may send)
TOOLS: dict[str, tuple[Callable, bool, dict]] = {
    "my_profile": (T.my_profile, False, {"type": "object", "properties": {}}),
    "leave_summary": (T.leave_summary, True, {"type": "object", "properties": {
        "employee_id": {"type": "string", "description": "EMP-nnnn. Omit for the signed-in user."}}}),
    "team_leave": (T.team_leave, True, {"type": "object", "properties": {
        "status": {"type": "string", "enum": ["Pending", "Approved", "Rejected"]}}}),
    "check_leave_request": (T.check_leave_request, True, {"type": "object", "required": ["start_date", "working_days"], "properties": {
        "start_date": {"type": "string", "description": "YYYY-MM-DD"},
        "working_days": {"type": "integer", "minimum": 1, "maximum": 60},
        "leave_type": {"type": "string", "enum": sorted(T.LEAVE_TYPES)},
        "employee_id": {"type": "string", "description": "Only when a manager checks for a report."}}}),
    "headcount": (T.headcount, False, {"type": "object", "properties": {
        "dept_id": {"type": "string", "description": "D01-D08. Omit for all departments the caller may see."}}}),
    "vacancies": (T.vacancies, True, {"type": "object", "properties": {
        "dept_id": {"type": "string"}, "min_days_open": {"type": "integer", "minimum": 0}}}),
    "budget_variance": (T.budget_variance, False, {"type": "object", "properties": {
        "dept_id": {"type": "string"}, "quarter": {"type": "string", "enum": ["Q1", "Q2", "Q3", "Q4"]},
        "category": {"type": "string"}, "group_by": {"type": "string", "enum": ["department", "category", "quarter"]}}}),
    "salary_band": (None, False, {"type": "object", "required": ["grade"], "properties": {
        "grade": {"type": "string", "description": "G4-G10"}}}),
    "compliance_issues": (T.compliance_issues, True, {"type": "object", "required": ["check"], "properties": {
        "check": {"type": "string", "enum": list(T.COMPLIANCE_CHECKS)}}}),
}


def parse_aliases(text: str) -> dict[str, str]:
    """"real@a.com=demo@b.com, other@c.com=demo2@d.com" -> {real: demo}. Lets a real sign-in
    address map to a demo employee without that address being in the code or the data."""
    pairs = (p.split("=", 1) for p in (text or "").replace(";", ",").split(",") if "=" in p)
    return {a.strip().lower(): b.strip() for a, b in pairs if a.strip() and b.strip()}


class ToolRunner:
    def __init__(self, repo: Repository, as_of: date, audit: AuditLog, aliases: dict[str, str] | None = None):
        self.repo, self.as_of, self.audit = repo, as_of, audit
        self.aliases = {k.lower(): v for k, v in (aliases or {}).items()}

    def caller(self, email: str) -> Caller:
        return resolve_caller(self.repo, self.aliases.get(email.lower(), email))

    def run(self, email: str, name: str, args: dict[str, Any]) -> dict:
        if name not in TOOLS:
            raise ValueError(f"Unknown tool {name}")
        fn, needs_as_of, schema = TOOLS[name]
        allowed = set(schema.get("properties", {}))
        args = {k: v for k, v in (args or {}).items() if v is not None and v != ""}
        extra = set(args) - allowed
        if extra:
            raise ValueError(f"Unexpected arguments for {name}: {sorted(extra)}")
        missing = [k for k in schema.get("required", []) if k not in args]
        if missing:
            raise ValueError(f"Missing arguments for {name}: {missing}")
        caller = None
        try:
            caller = self.caller(email)
            if name == "salary_band":
                result = T.salary_band(self.repo, args["grade"])
            elif needs_as_of:
                result = fn(self.repo, caller, self.as_of, **args)
            else:
                result = fn(self.repo, caller, **args)
            self.audit.record(employee_id=caller.employee_id, email=email, role=caller.role, tool=name, args=args, outcome="ok")
            return result
        except (AccessDenied, UnknownUser) as e:
            self.audit.record(employee_id=caller.employee_id if caller else None, email=email,
                              role=caller.role if caller else None, tool=name, args=args, outcome="denied", detail=str(e))
            raise
        except ValueError as e:
            self.audit.record(employee_id=caller.employee_id if caller else None, email=email,
                              role=caller.role if caller else None, tool=name, args=args, outcome="invalid", detail=str(e))
            raise
