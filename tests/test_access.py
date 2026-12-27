import pytest

from hr import tools as T
from hr.access import AccessDenied, UnknownUser, resolve_caller
from conftest import AS_OF


def test_roles(danish, approver, hr_head):
    assert (danish.employee_id, danish.role) == ("EMP-0032", "employee")
    assert (approver.employee_id, approver.role) == ("EMP-0039", "manager")
    assert "EMP-0032" in approver.reports and len(approver.reports) == 20
    assert (hr_head.employee_id, hr_head.role) == ("EMP-0001", "hr")


def test_email_is_case_insensitive(repo):
    assert resolve_caller(repo, "DANISHE7@mohitdel7outlook.onmicrosoft.com").employee_id == "EMP-0032"


def test_unknown_user(repo):
    with pytest.raises(UnknownUser):
        resolve_caller(repo, "stranger@example.com")


def test_employee_cannot_see_colleague_leave(repo, danish):
    with pytest.raises(AccessDenied, match="HR-POL-12 2.2"):
        T.leave_summary(repo, danish, AS_OF, employee_id="EMP-0035")


def test_manager_can_see_report_leave(repo, approver):
    assert T.leave_summary(repo, approver, AS_OF, employee_id="EMP-0032")["annual_balance_days"] == 19


def test_manager_cannot_see_outside_team(repo, approver):
    with pytest.raises(AccessDenied):
        T.leave_summary(repo, approver, AS_OF, employee_id="EMP-0100")


def test_employee_has_no_workforce_or_budget_access(repo, danish, approver):
    for c in (danish, approver):
        with pytest.raises(AccessDenied):
            T.headcount(repo, c)
        with pytest.raises(AccessDenied):
            T.budget_variance(repo, c)


def test_department_head_limited_to_own_department(repo):
    it_head = resolve_caller(repo, repo.query("SELECT e.email FROM hr_departments d JOIN hr_employees e "
                                              "ON e.employee_id = d.head_employee_id WHERE d.dept_id = 'D02'")[0]["email"])
    assert it_head.role == "department_head"
    assert [d["dept_id"] for d in T.headcount(repo, it_head)["departments"]] == ["D02"]
    with pytest.raises(AccessDenied, match="own department"):
        T.budget_variance(repo, it_head, dept_id="D03")


def test_compliance_is_hr_only(repo, approver):
    with pytest.raises(AccessDenied):
        T.compliance_issues(repo, approver, AS_OF, "overlapping_leave")


def test_no_tool_reads_compensation():
    import hr.tools, hr.access, hr.registry, inspect
    import re
    for mod in (hr.tools, hr.access, hr.registry):
        assert not re.search(r"(FROM|JOIN)\s+hr_compensation", inspect.getsource(mod), re.I)


def test_profile_has_band_not_salary(repo, danish):
    p = T.my_profile(repo, danish)
    assert p["salary_band"].startswith("AED 21,000-30,000")
    assert not any("salary_aed" in k for k in p)
