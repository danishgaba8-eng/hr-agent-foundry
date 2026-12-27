"""HR tools: the only way agents read HR data.

Every function takes the resolved Caller, applies the access rules from access.py, runs
SQL, and does all arithmetic in Python. Results carry the policy clauses they rely on, so
the agents can cite them. No function touches hr_compensation.
"""
from __future__ import annotations

from datetime import date
from typing import Optional

from . import dates
from .access import AccessDenied, Caller, department_scope, require_employee_view, require_hr
from .data.repository import Repository

CLOSED_QUARTERS = ("Q1", "Q2", "Q3")          # Q4 FY2026 is not closed at the data date
VACANCY_REVIEW_DAYS = 180                      # HR-POL-05 1.2
CARRY_FORWARD_CAP = 10                         # HR-POL-01 2.3
LONG_LEAVE_DAYS, LONG_NOTICE, SHORT_NOTICE = 5, 14, 3   # HR-POL-01 2.4
PROBATION_MONTHS, PROBATION_LEAVE_CAP = 6, 7.5           # HR-POL-01 2.2
LEAVE_TYPES = {"Annual", "Sick", "Study", "Compassionate", "Unpaid", "Paternity"}


def _dept_names(repo: Repository) -> dict:
    return {r["dept_id"]: r["department_name"] for r in repo.query("SELECT dept_id, department_name FROM hr_departments")}


def _pct(part: float, whole: float) -> Optional[float]:
    return round(part / whole * 100, 1) if whole else None


# ---------------------------------------------------------------- self-service

def my_profile(repo: Repository, caller: Caller) -> dict:
    e = repo.query("SELECT employee_id, full_name, email, dept_id, position_id, job_title, grade, manager_id, hire_date, "
                   "employment_type, location, employment_status FROM hr_employees WHERE employee_id = :eid",
                   {"eid": caller.employee_id})[0]
    names = _dept_names(repo)
    mgr = repo.query("SELECT full_name FROM hr_employees WHERE employee_id = :m", {"m": e["manager_id"]}) if e["manager_id"] else []
    band = salary_band(repo, e["grade"])
    return {**e, "department": names[e["dept_id"]], "manager_name": mgr[0]["full_name"] if mgr else "Executive Director",
            "role_in_system": caller.role, "direct_and_indirect_reports": len(caller.reports),
            "salary_band": band["band"], "note": "Individual salary is Restricted and not available here (HR-POL-12 2.5)."}


def leave_summary(repo: Repository, caller: Caller, as_of: date, employee_id: Optional[str] = None) -> dict:
    eid = employee_id or caller.employee_id
    require_employee_view(caller, eid)
    b = repo.query("SELECT * FROM hr_leave_balances WHERE employee_id = :eid", {"eid": eid})
    if not b:
        return {"employee_id": eid, "found": False}
    b = b[0]
    reqs = repo.query("SELECT request_id, leave_type, start_date, end_date, working_days, status, submitted_on, approver_id "
                      "FROM hr_leave_requests WHERE employee_id = :eid ORDER BY start_date", {"eid": eid})
    available = b["annual_balance_days"] - b["annual_pending_days"]
    lapse = max(0.0, b["annual_balance_days"] - CARRY_FORWARD_CAP)
    return {
        "employee_id": eid, "leave_year": b["leave_year"], "as_of": as_of.isoformat(),
        "annual_entitlement_days": b["annual_entitlement_days"], "carried_forward_days": b["carried_forward_days"],
        "annual_taken_days": b["annual_taken_days"], "annual_pending_days": b["annual_pending_days"],
        "annual_balance_days": b["annual_balance_days"], "available_to_request_days": available,
        "days_that_would_lapse_at_year_end": lapse, "sick_taken_days": b["sick_taken_days"],
        "pending_requests": [r for r in reqs if r["status"] == "Pending"],
        "upcoming_approved": [r for r in reqs if r["status"] == "Approved" and r["start_date"] >= as_of.isoformat()],
        "requests_this_year": len(reqs),
        "policy": ["HR-POL-01 2.1 (30 days a year)", "HR-POL-01 2.3 (carry forward up to 10 days)",
                   "HR-POL-01 2.6 (requests may not exceed available balance)"],
    }


def team_leave(repo: Repository, caller: Caller, as_of: date, status: str = "Pending") -> dict:
    if not caller.reports:
        raise AccessDenied("You have no reports, so there is no team leave to show (HR-POL-12 2.2).")
    rows = repo.query("SELECT r.request_id, r.employee_id, e.full_name, r.leave_type, r.start_date, r.end_date, r.working_days, "
                      "r.status, r.submitted_on FROM hr_leave_requests r JOIN hr_employees e ON e.employee_id = r.employee_id "
                      "WHERE r.status = :s ORDER BY r.start_date", {"s": status})
    rows = [r for r in rows if r["employee_id"] in caller.reports]
    if status == "Approved":
        rows = [r for r in rows if r["end_date"] >= as_of.isoformat()]
    return {"status": status, "team_size": len(caller.reports), "count": len(rows), "requests": rows}


def check_leave_request(repo: Repository, caller: Caller, as_of: date, start_date: str, working_days: int,
                        leave_type: str = "Annual", employee_id: Optional[str] = None) -> dict:
    """Check a proposed request against HR-POL-01 in code. Nothing is created."""
    eid = employee_id or caller.employee_id
    require_employee_view(caller, eid)
    if leave_type not in LEAVE_TYPES:
        raise ValueError(f"leave_type must be one of {sorted(LEAVE_TYPES)}")
    if working_days < 1 or working_days > 60:
        raise ValueError("working_days must be between 1 and 60")
    start = dates.parse(start_date)
    while start.weekday() >= 5:
        start = start.fromordinal(start.toordinal() + 1)
    end = dates.add_working_days(start, working_days)
    checks = []

    def add(rule, passed, detail, policy):
        checks.append({"rule": rule, "passed": passed, "detail": detail, "policy": policy})

    add("starts_in_future", start > as_of, f"Starts {start.isoformat()}; today is {as_of.isoformat()}.", "HR-POL-01 2.4")
    if leave_type != "Sick":
        need = LONG_NOTICE if working_days >= LONG_LEAVE_DAYS else SHORT_NOTICE
        notice = (start - as_of).days
        add("notice_period", notice >= need, f"{notice} calendar days' notice; {need} required for {working_days} working day(s).",
            "HR-POL-01 2.4")
    b = repo.query("SELECT * FROM hr_leave_balances WHERE employee_id = :eid", {"eid": eid})[0]
    emp = repo.query("SELECT hire_date, manager_id FROM hr_employees WHERE employee_id = :eid", {"eid": eid})[0]
    if leave_type == "Annual":
        available = b["annual_balance_days"] - b["annual_pending_days"]
        add("available_balance", working_days <= available,
            f"Requesting {working_days}; available {available:g} (balance {b['annual_balance_days']:g} minus pending {b['annual_pending_days']:g}).",
            "HR-POL-01 2.6")
        months = dates.months_between(dates.parse(emp["hire_date"]), as_of)
        if months < PROBATION_MONTHS:
            used = b["annual_taken_days"] + b["annual_pending_days"]
            add("first_six_months_cap", used + working_days <= PROBATION_LEAVE_CAP,
                f"{months} months' service; {used:g} days used or pending; cap is {PROBATION_LEAVE_CAP} in the first six months.",
                "HR-POL-01 2.2")
    existing = repo.query("SELECT request_id, start_date, end_date, status FROM hr_leave_requests "
                          "WHERE employee_id = :eid AND status <> 'Rejected'", {"eid": eid})
    clash = [r["request_id"] for r in existing
             if dates.overlaps(start, end, dates.parse(r["start_date"]), dates.parse(r["end_date"]))]
    add("no_overlap", not clash, "No overlap with existing requests." if not clash else f"Overlaps {', '.join(clash)}.", "HR-POL-01 2.6")
    team_off = []
    if emp["manager_id"]:
        peers = repo.query("SELECT r.employee_id, r.start_date, r.end_date FROM hr_leave_requests r JOIN hr_employees e "
                           "ON e.employee_id = r.employee_id WHERE e.manager_id = :m AND r.employee_id <> :eid "
                           "AND r.status <> 'Rejected'", {"m": emp["manager_id"], "eid": eid})
        team_off = sorted({p["employee_id"] for p in peers
                           if dates.overlaps(start, end, dates.parse(p["start_date"]), dates.parse(p["end_date"]))})
    blocking = [c for c in checks if not c["passed"]]
    return {"employee_id": eid, "leave_type": leave_type, "start_date": start.isoformat(), "end_date": end.isoformat(),
            "working_days": working_days, "approver_id": emp["manager_id"] or "EXEC-001",
            "verdict": "ok" if not blocking else "not_allowed", "checks": checks,
            "team_members_off_in_same_period": len(team_off),
            "note": "Team cover is information for the approver, not a policy rule."}


# ---------------------------------------------------------------- workforce and budget

def headcount(repo: Repository, caller: Caller, dept_id: Optional[str] = None) -> dict:
    scope = department_scope(caller, dept_id)
    deps = repo.query("SELECT dept_id, department_name, approved_headcount FROM hr_departments ORDER BY dept_id")
    pos = repo.query("SELECT dept_id, status, approved_in_plan FROM hr_positions")
    emp = repo.query("SELECT dept_id, employment_status FROM hr_employees")
    out = []
    for d in deps:
        if scope and d["dept_id"] != scope:
            continue
        p = [x for x in pos if x["dept_id"] == d["dept_id"]]
        e = [x for x in emp if x["dept_id"] == d["dept_id"]]
        out.append({"dept_id": d["dept_id"], "department": d["department_name"], "approved_headcount": d["approved_headcount"],
                    "positions": len(p), "filled": sum(x["status"] == "Filled" for x in p),
                    "open": sum(x["status"] == "Open" for x in p), "frozen": sum(x["status"] == "Frozen" for x in p),
                    "employees": len(e), "serving_notice": sum(x["employment_status"] == "Notice period" for x in e),
                    "positions_above_plan": sum(not x["approved_in_plan"] for x in p)})
    total = {k: sum(r[k] for r in out) for k in ["approved_headcount", "positions", "filled", "open", "frozen", "employees",
                                                  "serving_notice", "positions_above_plan"]}
    return {"departments": out, "total": total,
            "policy": ["HR-POL-05 1.1 (positions above approved headcount need CFO and Director of HR approval)"]}


def vacancies(repo: Repository, caller: Caller, as_of: date, dept_id: Optional[str] = None,
              min_days_open: Optional[int] = None) -> dict:
    scope = department_scope(caller, dept_id)
    names = _dept_names(repo)
    rows = repo.query("SELECT position_id, dept_id, job_title, grade, opened_date, hire_target_quarter, approved_in_plan "
                      "FROM hr_positions WHERE status = 'Open'")
    out = []
    for r in rows:
        if scope and r["dept_id"] != scope:
            continue
        days = (as_of - dates.parse(r["opened_date"])).days
        if min_days_open is not None and days < min_days_open:
            continue
        out.append({**r, "department": names[r["dept_id"]], "days_open": days,
                    "review_required": days > VACANCY_REVIEW_DAYS, "approved_in_plan": bool(r["approved_in_plan"])})
    out.sort(key=lambda r: -r["days_open"])
    return {"as_of": as_of.isoformat(), "count": len(out), "review_required": sum(r["review_required"] for r in out),
            "vacancies": out, "policy": ["HR-POL-05 1.2 (review vacancies open more than 6 months / 180 days)"]}


def budget_variance(repo: Repository, caller: Caller, dept_id: Optional[str] = None, quarter: Optional[str] = None,
                    category: Optional[str] = None, group_by: str = "department") -> dict:
    scope = department_scope(caller, dept_id)
    if group_by not in ("department", "category", "quarter"):
        raise ValueError("group_by must be department, category or quarter")
    if quarter and quarter not in ("Q1", "Q2", "Q3", "Q4"):
        raise ValueError("quarter must be Q1-Q4")
    names = _dept_names(repo)
    rows = repo.query("SELECT dept_id, quarter, category, budget_aed, actual_aed FROM hr_budget")
    rows = [r for r in rows if (not scope or r["dept_id"] == scope) and (not quarter or r["quarter"] == quarter)
            and (not category or r["category"].lower() == category.lower())]
    key = {"department": "dept_id", "category": "category", "quarter": "quarter"}[group_by]
    groups: dict = {}
    for r in rows:
        g = groups.setdefault(r[key], {"budget_aed": 0.0, "budget_closed_aed": 0.0, "actual_aed": 0.0})
        g["budget_aed"] += r["budget_aed"]
        if r["actual_aed"] is not None:                # only closed quarters count towards variance
            g["budget_closed_aed"] += r["budget_aed"]
            g["actual_aed"] += r["actual_aed"]
    out = []
    for k, g in sorted(groups.items()):
        var = g["actual_aed"] - g["budget_closed_aed"]
        item = {group_by: names.get(k, k) if group_by == "department" else k, "budget_aed": round(g["budget_aed"]),
                "budget_closed_quarters_aed": round(g["budget_closed_aed"]), "actual_aed": round(g["actual_aed"]),
                "variance_aed": round(var), "variance_pct": _pct(var, g["budget_closed_aed"])}
        if group_by == "department":
            item["dept_id"] = k
        out.append(item)
    return {"filters": {"dept_id": scope, "quarter": quarter, "category": category}, "group_by": group_by, "rows": out,
            "note": "Variance compares actuals with budget for closed quarters only; Q4 FY2026 actuals are not available yet."}


def salary_band(repo: Repository, grade: str) -> dict:
    r = repo.query("SELECT * FROM hr_grades WHERE grade = :g", {"g": grade.upper()})
    if not r:
        raise ValueError(f"Unknown grade {grade}")
    r = r[0]
    return {"grade": r["grade"], "band": f"AED {r['min_basic_aed']:,}-{r['max_basic_aed']:,} a month (midpoint {r['mid_basic_aed']:,})",
            **r, "policy": ["HR-POL-02 Annex B"]}


# ---------------------------------------------------------------- HR compliance checks

COMPLIANCE_CHECKS = ("self_approved_leave", "overlapping_leave", "short_notice_leave", "request_exceeds_balance",
                     "leave_at_risk_of_lapse", "vacancy_over_6_months", "positions_above_headcount", "zero_training_spend")


def compliance_issues(repo: Repository, caller: Caller, as_of: date, check: str) -> dict:
    require_hr(caller)
    if check not in COMPLIANCE_CHECKS:
        raise ValueError(f"check must be one of {COMPLIANCE_CHECKS}")
    req = lambda: repo.query("SELECT * FROM hr_leave_requests")
    found, policy = [], ""
    if check == "self_approved_leave":
        found = [r for r in req() if r["employee_id"] == r["approver_id"]]; policy = "HR-POL-01 2.5"
    elif check == "overlapping_leave":
        by: dict = {}
        for r in req():
            if r["status"] != "Rejected":
                by.setdefault(r["employee_id"], []).append(r)
        for eid, rs in by.items():
            rs.sort(key=lambda r: r["start_date"])
            for a, b in zip(rs, rs[1:]):
                if b["start_date"] <= a["end_date"]:
                    found.append({"employee_id": eid, "requests": [a["request_id"], b["request_id"]],
                                  "dates": [f"{a['start_date']}..{a['end_date']}", f"{b['start_date']}..{b['end_date']}"]})
        policy = "HR-POL-01 2.6"
    elif check == "short_notice_leave":
        for r in req():
            if r["leave_type"] == "Annual" and r["working_days"] >= LONG_LEAVE_DAYS:
                notice = (dates.parse(r["start_date"]) - dates.parse(r["submitted_on"])).days
                if notice < LONG_NOTICE:
                    found.append({**r, "notice_days": notice})
        policy = "HR-POL-01 2.4"
    elif check == "request_exceeds_balance":
        found = [b for b in repo.query("SELECT * FROM hr_leave_balances") if b["annual_pending_days"] > b["annual_balance_days"]]
        policy = "HR-POL-01 2.6"
    elif check == "leave_at_risk_of_lapse":
        found = [{**b, "days_over_cap": b["annual_balance_days"] - CARRY_FORWARD_CAP}
                 for b in repo.query("SELECT * FROM hr_leave_balances") if b["annual_balance_days"] > 20]
        policy = "HR-POL-01 2.3 (balances far above the 10-day carry-forward cap in mid-December)"
    elif check == "vacancy_over_6_months":
        found = vacancies(repo, caller, as_of, min_days_open=VACANCY_REVIEW_DAYS + 1)["vacancies"]; policy = "HR-POL-05 1.2"
    elif check == "positions_above_headcount":
        found = [d for d in headcount(repo, caller)["departments"] if d["positions"] > d["approved_headcount"]]
        policy = "HR-POL-05 1.1"
    elif check == "zero_training_spend":
        rows = repo.query("SELECT dept_id, quarter, actual_aed FROM hr_budget WHERE category = 'Training'")
        by = {}
        for r in rows:
            if r["actual_aed"] is not None:
                by.setdefault(r["dept_id"], []).append((r["quarter"], r["actual_aed"]))
        names = _dept_names(repo)
        for d, qs in by.items():
            zero = [q for q, a in sorted(qs) if a == 0]
            if len(zero) >= 2:
                found.append({"dept_id": d, "department": names[d], "quarters_with_no_spend": zero})
        policy = "HR-POL-08 3.1"
    return {"check": check, "count": len(found), "findings": found, "policy": policy}
