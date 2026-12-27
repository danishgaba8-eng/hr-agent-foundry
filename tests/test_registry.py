import pytest

from hr.access import AccessDenied
from conftest import DANISH, HR_HEAD


def test_runner_audits_success_and_denial(runner):
    runner.run(DANISH, "leave_summary", {})
    with pytest.raises(AccessDenied):
        runner.run(DANISH, "headcount", {})
    log = runner.audit.recent()
    assert [(r["tool"], r["outcome"]) for r in log] == [("headcount", "denied"), ("leave_summary", "ok")]
    assert log[0]["employee_id"] == "EMP-0032" and "HR-POL-12" in log[0]["detail"]


def test_runner_rejects_unknown_and_extra_args(runner):
    with pytest.raises(ValueError, match="Unknown tool"):
        runner.run(DANISH, "salaries", {})
    with pytest.raises(ValueError, match="Unexpected"):
        runner.run(DANISH, "my_profile", {"employee_id": "EMP-0001"})
    with pytest.raises(ValueError, match="Missing"):
        runner.run(DANISH, "check_leave_request", {"working_days": 3})


def test_runner_drops_empty_args(runner):
    assert runner.run(HR_HEAD, "vacancies", {"dept_id": "", "min_days_open": None})["count"] == 27
