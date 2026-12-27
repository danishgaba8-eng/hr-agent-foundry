"""Who is asking, and what may they see (HR-POL-12 section 2).

- Everyone: their own profile, leave and requests.
- Line managers: leave and position data for direct and indirect reports.
- Department heads: workforce and budget data for their own department.
- HR department members: workforce, leave and budget data for every department.
- Nobody, through this system: individual salaries (hr_compensation is never queried).

The caller is resolved from the signed-in email; the model never decides who someone is.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Optional

from .data.repository import Repository


class AccessDenied(Exception):
    """The caller is not allowed to see this. The message says why, citing the policy."""


class UnknownUser(Exception):
    """The signed-in email does not match any employee."""


@dataclass(frozen=True)
class Caller:
    employee_id: str
    full_name: str
    email: str
    dept_id: str
    grade: str
    is_hr: bool
    is_dept_head: bool
    reports: frozenset = field(default_factory=frozenset)   # direct and indirect reports

    @property
    def is_manager(self) -> bool:
        return bool(self.reports)

    @property
    def role(self) -> str:
        if self.is_hr:
            return "hr"
        if self.is_dept_head:
            return "department_head"
        return "manager" if self.is_manager else "employee"


def resolve_caller(repo: Repository, email: str) -> Caller:
    rows = repo.query("SELECT employee_id, full_name, email, dept_id, grade, is_hr_team FROM hr_employees "
                      "WHERE LOWER(email) = LOWER(:email)", {"email": email})
    if not rows:
        raise UnknownUser(f"No employee record for {email}")
    e = rows[0]
    heads = repo.query("SELECT dept_id FROM hr_departments WHERE head_employee_id = :eid", {"eid": e["employee_id"]})
    links = repo.query("SELECT employee_id, manager_id FROM hr_employees WHERE manager_id IS NOT NULL")
    children: dict[str, list[str]] = {}
    for r in links:
        children.setdefault(r["manager_id"], []).append(r["employee_id"])
    reports, stack = set(), list(children.get(e["employee_id"], []))
    while stack:
        x = stack.pop()
        if x not in reports:
            reports.add(x)
            stack.extend(children.get(x, []))
    return Caller(employee_id=e["employee_id"], full_name=e["full_name"], email=e["email"], dept_id=e["dept_id"],
                  grade=e["grade"], is_hr=bool(e["is_hr_team"]), is_dept_head=bool(heads), reports=frozenset(reports))


def require_employee_view(caller: Caller, employee_id: str) -> None:
    if employee_id == caller.employee_id or caller.is_hr or employee_id in caller.reports:
        return
    raise AccessDenied("You can only see leave and records for yourself and the people who report to you (HR-POL-12 2.2).")


def department_scope(caller: Caller, dept_id: Optional[str]) -> Optional[str]:
    """Return the department filter to apply. None means all departments (HR only)."""
    if caller.is_hr:
        return dept_id
    if caller.is_dept_head:
        if dept_id and dept_id != caller.dept_id:
            raise AccessDenied("Department heads can only see workforce and budget data for their own department (HR-POL-12 2.3).")
        return caller.dept_id
    raise AccessDenied("Workforce and budget data is available to department heads (own department) and the HR department (HR-POL-12 2.3-2.4).")


def require_hr(caller: Caller) -> None:
    if not caller.is_hr:
        raise AccessDenied("Cross-department compliance checks are limited to the HR department (HR-POL-12 2.4).")
