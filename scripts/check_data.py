"""Independent checks on the generated CSVs: planted issues must be the only issues of their kind."""
import pandas as pd
D = "data/"
AS_OF = pd.Timestamp("2026-12-15")
e = pd.read_csv(D + "hr_employees.csv"); lb = pd.read_csv(D + "hr_leave_balances.csv")
lr = pd.read_csv(D + "hr_leave_requests.csv", parse_dates=["start_date", "end_date", "submitted_on"])
p = pd.read_csv(D + "hr_positions.csv", parse_dates=["opened_date"]); b = pd.read_csv(D + "hr_budget.csv")
dep = pd.read_csv(D + "hr_departments.csv"); iss = pd.read_csv(D + "planted_issues.csv")
out = {}
out["self_approved"] = lr[lr.employee_id == lr.approver_id].request_id.tolist()
a = lr[lr.status != "Rejected"].sort_values(["employee_id", "start_date"])
ov = []
for emp, g in a.groupby("employee_id"):
    g = g.reset_index(drop=True)
    for i in range(len(g) - 1):
        if g.loc[i + 1, "start_date"] <= g.loc[i, "end_date"]:
            ov.append(f"{g.loc[i,'request_id']},{g.loc[i+1,'request_id']}")
out["overlaps"] = ov
sn = lr[(lr.leave_type == "Annual") & (lr.working_days >= 5) & ((lr.start_date - lr.submitted_on).dt.days < 14)]
out["short_notice"] = sn.request_id.tolist()
o = p[p.status == "Open"]
out["vacancy_over_180d"] = o[(AS_OF - o.opened_date).dt.days > 180].position_id.tolist()
out["balance_over_20"] = lb[lb.annual_balance_days > 20].employee_id.tolist()
m = lb.merge(lr[lr.status == "Pending"].groupby("employee_id").working_days.sum().rename("pend_req"), on="employee_id", how="left").fillna(0)
out["pending_mismatch"] = m[m.annual_pending_days != m.pend_req].employee_id.tolist()
ap = lr[(lr.leave_type == "Annual") & (lr.status == "Approved")].groupby("employee_id").working_days.sum()
t = lb.set_index("employee_id").annual_taken_days
out["taken_mismatch"] = [k for k in t.index if t[k] != ap.get(k, 0)]
out["negative_balance"] = lb[lb.annual_balance_days < 0].employee_id.tolist()
exceed = lb[lb.annual_pending_days > lb.annual_balance_days].employee_id.tolist()
out["pending_exceeds_balance"] = exceed
hc = p.groupby("dept_id").size().rename("positions").to_frame().join(dep.set_index("dept_id").approved_headcount)
out["over_headcount"] = hc[hc.positions > hc.approved_headcount].index.tolist()
for k, v in out.items(): print(f"{k:25s} {v}")
print("\nPlanted:"); print(iss[["issue_id", "reference"]].to_string(index=False))
