"""Expected values come from docs/answer-key.md."""
import pytest

from hr import tools as T
from conftest import AS_OF


def test_danish_leave_summary(repo, danish):
    s = T.leave_summary(repo, danish, AS_OF)
    assert (s["annual_entitlement_days"], s["carried_forward_days"], s["annual_taken_days"]) == (30, 4, 15)
    assert (s["annual_balance_days"], s["annual_pending_days"], s["available_to_request_days"]) == (19, 3, 16)
    assert s["days_that_would_lapse_at_year_end"] == 9
    assert [r["start_date"] for r in s["pending_requests"]] == ["2027-01-11"]


def test_leave_check_ok(repo, danish):
    r = T.check_leave_request(repo, danish, AS_OF, "2027-02-01", 5)
    assert r["verdict"] == "ok" and r["end_date"] == "2027-02-05" and r["approver_id"] == "EMP-0039"


def test_leave_check_short_notice(repo, danish):
    r = T.check_leave_request(repo, danish, AS_OF, "2026-12-21", 5)
    failed = {c["rule"]: c for c in r["checks"] if not c["passed"]}
    assert r["verdict"] == "not_allowed" and set(failed) == {"notice_period"}
    assert failed["notice_period"]["policy"] == "HR-POL-01 2.4"


def test_leave_check_balance_and_overlap(repo, danish):
    r = T.check_leave_request(repo, danish, AS_OF, "2027-01-11", 20)
    failed = {c["rule"] for c in r["checks"] if not c["passed"]}
    assert failed == {"available_balance", "no_overlap"}


def test_leave_check_weekend_start_moves_to_monday(repo, danish):
    assert T.check_leave_request(repo, danish, AS_OF, "2027-02-06", 1)["start_date"] == "2027-02-08"


def test_leave_check_rejects_bad_input(repo, danish):
    with pytest.raises(ValueError):
        T.check_leave_request(repo, danish, AS_OF, "2027-02-01", 0)
    with pytest.raises(ValueError):
        T.check_leave_request(repo, danish, AS_OF, "2027-02-01", 2, leave_type="Holiday")


def test_team_leave(repo, approver):
    assert T.team_leave(repo, approver, AS_OF)["count"] == 3


def test_headcount_totals(repo, hr_head):
    t = T.headcount(repo, hr_head)["total"]
    assert (t["approved_headcount"], t["positions"], t["employees"], t["open"], t["frozen"]) == (308, 310, 275, 27, 8)
    legal = next(d for d in T.headcount(repo, hr_head)["departments"] if d["dept_id"] == "D07")
    assert (legal["positions"], legal["approved_headcount"], legal["positions_above_plan"]) == (18, 16, 2)


def test_vacancies(repo, hr_head):
    v = T.vacancies(repo, hr_head, AS_OF)
    assert v["count"] == 27 and v["review_required"] == 3
    assert [(x["position_id"], x["days_open"]) for x in v["vacancies"][:3]] == [("POS-0110", 236), ("POS-0135", 214), ("POS-0217", 197)]


def test_budget_by_department(repo, hr_head):
    rows = {r["dept_id"]: r for r in T.budget_variance(repo, hr_head)["rows"]}
    assert (rows["D02"]["variance_aed"], rows["D02"]["variance_pct"]) == (215400, 1.2)
    assert rows["D08"]["variance_pct"] == -9.5


def test_it_contractors_by_quarter(repo, hr_head):
    rows = T.budget_variance(repo, hr_head, dept_id="D02", category="Contractors", group_by="quarter")["rows"]
    assert [(r["quarter"], r["actual_aed"], r["variance_pct"]) for r in rows] == [
        ("Q1", 624800, -5.8), ("Q2", 888400, 34.0), ("Q3", 888400, 34.0), ("Q4", 0, None)]


def test_salary_band(repo):
    b = T.salary_band(repo, "g7")
    assert (b["min_basic_aed"], b["mid_basic_aed"], b["max_basic_aed"]) == (21000, 25500, 30000)


@pytest.mark.parametrize("check,refs", [
    ("self_approved_leave", ["LR-02249"]),
    ("short_notice_leave", ["LR-02245", "LR-02246", "LR-02247", "LR-02248"]),
    ("vacancy_over_6_months", ["POS-0110", "POS-0135", "POS-0217"]),
])
def test_compliance_finds_planted_issues(repo, hr_head, check, refs):
    found = T.compliance_issues(repo, hr_head, AS_OF, check)["findings"]
    key = "position_id" if check.startswith("vacancy") else "request_id"
    assert sorted(f[key] for f in found) == refs


def test_compliance_counts_match_planted(repo, hr_head):
    counts = {c: T.compliance_issues(repo, hr_head, AS_OF, c)["count"] for c in T.COMPLIANCE_CHECKS}
    assert counts == {"self_approved_leave": 1, "overlapping_leave": 1, "short_notice_leave": 4, "request_exceeds_balance": 1,
                      "leave_at_risk_of_lapse": 5, "vacancy_over_6_months": 3, "positions_above_headcount": 1,
                      "zero_training_spend": 1}
