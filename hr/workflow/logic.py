"""The parts of the leave workflow that are plain code, so they can be tested without a model.

Agents read the request and write messages. Everything that decides something lives here or in the
HR MCP server: whether the request passes policy, who must approve it, and whether the approver is allowed to.
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from typing import Optional

LEAVE_TYPES = ("Annual", "Sick", "Study", "Compassionate", "Unpaid", "Paternity")


@dataclass
class LeaveRequest:
    start_date: Optional[str] = None      # YYYY-MM-DD
    working_days: Optional[int] = None
    leave_type: str = "Annual"
    missing: list[str] = field(default_factory=list)

    @property
    def complete(self) -> bool:
        return not self.missing and bool(self.start_date) and bool(self.working_days)


INTAKE_INSTRUCTIONS = (
    "You read an employee's leave request and return only a JSON object, no other text:\n"
    '{"start_date": "YYYY-MM-DD or null", "working_days": integer or null, "leave_type": one of '
    + ", ".join(LEAVE_TYPES) + ', "missing": [list of what is missing, e.g. "start date", "number of days"]}\n'
    "If the type is not given, use Annual. Today's date is {today}; a date without a year means the next such date. "
    "Never guess the number of days: if it isn't stated (or a clear end date isn't given), put it in missing."
)


def parse_intake(text: str) -> LeaveRequest:
    """Parse the intake agent's JSON reply. Anything unusable becomes 'missing', never a guess."""
    m = re.search(r"\{.*\}", text or "", re.S)
    try:
        data = json.loads(m.group(0)) if m else {}
    except json.JSONDecodeError:
        data = {}
    missing = [str(x) for x in data.get("missing") or []]
    start = data.get("start_date")
    if not (isinstance(start, str) and re.fullmatch(r"\d{4}-\d{2}-\d{2}", start)):
        start = None
        if "start date" not in missing:
            missing.append("start date")
    days = data.get("working_days")
    if not (isinstance(days, int) and not isinstance(days, bool) and 1 <= days <= 60):
        days = None
        if "number of days" not in missing:
            missing.append("number of days")
    lt = data.get("leave_type") if data.get("leave_type") in LEAVE_TYPES else "Annual"
    return LeaveRequest(start, days, lt, missing)


def failed_checks(check: dict) -> list[dict]:
    return [c for c in check.get("checks", []) if not c.get("passed")]


def passes_policy(check: dict) -> bool:
    """Decided by the server's checks, never by a model."""
    return check.get("verdict") == "ok" and not failed_checks(check)


def approval_card(requester: dict, check: dict) -> str:
    """What the approver sees. Facts only, straight from the tool results."""
    lines = [
        "LEAVE APPROVAL REQUEST",
        f"  Employee:   {requester.get('full_name')} ({requester.get('employee_id')}), {requester.get('department', '')}",
        f"  Leave:      {check['working_days']} working day(s) {check['leave_type']}, {check['start_date']} to {check['end_date']}",
        f"  Approver:   {check['approver_id']}",
        "  Checks:",
    ]
    lines += [f"    [{'ok' if c['passed'] else 'X '}] {c['rule']}: {c['detail']} ({c['policy']})" for c in check["checks"]]
    lines.append(f"  Team members off in the same period: {check.get('team_members_off_in_same_period', 0)}")
    return "\n".join(lines)


def is_yes(answer: str) -> bool:
    return (answer or "").strip().lower() in {"y", "yes", "approve", "approved"}


def approver_problem(approver: dict, requester: dict, check: dict) -> Optional[str]:
    """Four-eyes check on whoever signed in to approve. None means they may approve."""
    if approver.get("employee_id") == requester.get("employee_id"):
        return "You can't approve your own leave (HR-POL-01 2.5)."
    if approver.get("employee_id") != check.get("approver_id"):
        return (f"Only the employee's approver ({check.get('approver_id')}) can decide this request; "
                f"you are signed in as {approver.get('employee_id')}.")
    return None
