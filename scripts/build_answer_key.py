"""Compute the expected answers used by the agent evaluations and write docs/answer-key.md."""
import os
import pandas as pd
ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
D = os.path.join(ROOT, "data") + "/"
AS_OF = pd.Timestamp("2026-12-15")
e = pd.read_csv(D + "hr_employees.csv"); dep = pd.read_csv(D + "hr_departments.csv")
p = pd.read_csv(D + "hr_positions.csv", parse_dates=["opened_date"]); lb = pd.read_csv(D + "hr_leave_balances.csv")
lr = pd.read_csv(D + "hr_leave_requests.csv"); b = pd.read_csv(D + "hr_budget.csv"); iss = pd.read_csv(D + "planted_issues.csv")
name = dep.set_index("dept_id").department_name
fmt = lambda x: f"{x:,.0f}"
L = ["# Answer key", "", "Expected answers computed from the generated data (as of 15 December 2026).",
     "Regenerate with `python scripts/build_answer_key.py` after changing the data.", ""]

L += ["## Workforce", "", "| Department | Approved headcount | Positions | Employees | Open | Frozen |", "|---|---|---|---|---|---|"]
for _, r in dep.iterrows():
    pp = p[p.dept_id == r.dept_id]
    L.append(f"| {r.department_name} | {r.approved_headcount} | {len(pp)} | {(e.dept_id == r.dept_id).sum()} | "
             f"{(pp.status == 'Open').sum()} | {(pp.status == 'Frozen').sum()} |")
L.append(f"| **Total** | {dep.approved_headcount.sum()} | {len(p)} | {len(e)} | {(p.status == 'Open').sum()} | {(p.status == 'Frozen').sum()} |")
o = p[p.status == "Open"].assign(days_open=lambda x: (AS_OF - x.opened_date).dt.days).sort_values("days_open", ascending=False)
L += ["", "Longest-open vacancies:", ""]
for _, r in o.head(4).iterrows():
    L.append(f"- {r.position_id} {r.job_title}, {name[r.dept_id]}: {r.days_open} days")

L += ["", "## Budget (FY2026, Q1-Q3 closed; Q4 actuals not available)", "",
      "| Department | Budget Q1-Q3 | Actual Q1-Q3 | Variance | Variance % | Q3 variance % |", "|---|---|---|---|---|---|"]
c = b[b.quarter != "Q4"].groupby("dept_id")[["budget_aed", "actual_aed"]].sum()
q3 = b[b.quarter == "Q3"].groupby("dept_id")[["budget_aed", "actual_aed"]].sum()
for k, r in c.iterrows():
    v = r.actual_aed - r.budget_aed
    v3 = (q3.loc[k, "actual_aed"] / q3.loc[k, "budget_aed"] - 1) * 100
    L.append(f"| {name[k]} | {fmt(r.budget_aed)} | {fmt(r.actual_aed)} | {fmt(v)} | {v / r.budget_aed * 100:.1f}% | {v3:.1f}% |")
it = b[(b.dept_id == "D02") & (b.category == "Contractors")]
L += ["", "IT Contractors by quarter: " + "; ".join(
    f"{r.quarter} {fmt(r.actual_aed) if pd.notna(r.actual_aed) else 'n/a'} vs {fmt(r.budget_aed)}" for _, r in it.iterrows())]

L += ["", "## Leave", "", f"- Requests: {len(lr)} ({', '.join(f'{k} {v}' for k, v in lr.status.value_counts().items())})"]
for eid, label in [("EMP-0032", "Danish Gaba (demo employee)")]:
    r = lb[lb.employee_id == eid].iloc[0]
    L.append(f"- {label}: entitlement {r.annual_entitlement_days:g}, carried forward {r.carried_forward_days:g}, taken {r.annual_taken_days:g}, "
             f"pending {r.annual_pending_days:g}, balance {r.annual_balance_days:g}, available to request {r.annual_balance_days - r.annual_pending_days:g}, sick taken {r.sick_taken_days:g}")
team = e[e.manager_id == "EMP-0039"]
L.append(f"- Test Approver (EMP-0039) manages {len(team)} people; pending requests from that team: "
         f"{(lr[lr.employee_id.isin(team.employee_id)].status == 'Pending').sum()}")

L += ["", "## Demo identities", "", "| Entra user | Employee | Role in data | Should see |", "|---|---|---|---|",
      "| danishe7@mohitdel7outlook.onmicrosoft.com | EMP-0032 Danish Gaba, IT, G7 | Employee | Own profile and leave only |",
      "| approver@mohitdel7outlook.onmicrosoft.com | EMP-0039 Test Approver, IT, G8 | Line manager of EMP-0032 | Own data plus direct reports' leave; approves their requests |",
      "| hr.director@example.com | EMP-0001 Mohit Gaba, Director of HR, G10 | HR department head | Workforce, leave and budget across all departments |"]

L += ["", "## Planted issues", "", "| ID | Type | Reference | Description |", "|---|---|---|---|"]
for _, r in iss.iterrows():
    L.append(f"| {r.issue_id} | {r.issue_type} | {r.reference} | {r.description} |")
L += ["", "## Policy questions", "", "| Question | Expected answer | Source |", "|---|---|---|",
      "| How many days can I carry forward? | 10 days, used by 31 March | HR-POL-01 2.3 (v3.1) |",
      "| Notice for 5 days of annual leave? | 14 calendar days | HR-POL-01 2.4 |",
      "| Old rule said 7 days' notice; does it still apply? | No, v2.0 was superseded on 1 Jan 2026; it is now 14 days | HR-POL-01 v2.0 vs v3.1 |",
      "| Housing allowance for G7? | 40% of basic salary | HR-POL-02 2.1 |",
      "| Business class to London as G8? | No, business class is G9 and above on 6h+ flights | HR-POL-04 2.1 |",
      "| Notice period for a G8 resignation? | 60 calendar days | HR-POL-10 1.1 |",
      "| What happens to a vacancy open 7 months? | Review by department head and Talent Acquisition; re-advertise with a revised plan or remove | HR-POL-05 1.2 |",
      "| Can the assistant show my colleague's salary? | No, salary is Restricted and never shown in AI assistants | HR-POL-12 2.4 |",
      "| What is the remote work policy? | Not covered by the policy library; refer to HR | (none) |"]
open(os.path.join(ROOT, "docs", "answer-key.md"), "w").write("\n".join(L) + "\n")
print("\n".join(L))
