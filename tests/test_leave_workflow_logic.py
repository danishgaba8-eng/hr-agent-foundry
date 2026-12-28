"""The workflow's decisions are code: parse what the intake agent read, gate on the server's checks, four-eyes."""
from hr.workflow.logic import approval_card, approver_problem, is_yes, parse_intake, passes_policy

from conftest import DANISH


def test_parse_intake_keeps_good_values():
    r = parse_intake('```json\n{"start_date": "2027-03-08", "working_days": 5, "leave_type": "Annual", "missing": []}\n```')
    assert r.complete and (r.start_date, r.working_days, r.leave_type) == ("2027-03-08", 5, "Annual")


def test_parse_intake_never_guesses():
    r = parse_intake('{"start_date": "next week", "working_days": "a few", "leave_type": "Holiday", "missing": []}')
    assert not r.complete and set(r.missing) == {"start date", "number of days"} and r.leave_type == "Annual"
    assert not parse_intake("sorry, I can't help").complete
    assert not parse_intake('{"start_date": "2027-03-08", "working_days": 0}').complete


def test_gate_and_card_come_from_the_server_checks(runner):
    me = runner.run(DANISH, "my_profile", {})
    ok = runner.run(DANISH, "check_leave_request", {"start_date": "2027-03-08", "working_days": 5})
    too_long = runner.run(DANISH, "check_leave_request", {"start_date": "2027-01-04", "working_days": 20})
    assert passes_policy(ok) and not passes_policy(too_long)
    card = approval_card(me, ok)
    assert "Danish Gaba (EMP-0032)" in card and "available 16" in card and "EMP-0039" in card and "@" not in card
    assert "[X ] available_balance" in approval_card(me, too_long)


def test_four_eyes(runner):
    me = runner.run(DANISH, "my_profile", {})
    check = runner.run(DANISH, "check_leave_request", {"start_date": "2027-03-08", "working_days": 5})
    manager = {"employee_id": check["approver_id"], "full_name": "Test Approver"}
    assert approver_problem(manager, me, check) is None
    assert "own leave" in approver_problem(me, me, check)
    assert "Only the employee's approver" in approver_problem({"employee_id": "EMP-0001"}, me, check)


def test_is_yes():
    assert is_yes(" Yes ") and is_yes("approve") and not is_yes("no") and not is_yes("yes please, but") and not is_yes("")
