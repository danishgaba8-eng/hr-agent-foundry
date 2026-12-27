# Databricks notebook source
# MAGIC %md
# MAGIC # Generate the Northgate HR dataset
# MAGIC
# MAGIC Builds a fictional HR dataset for **Northgate Health Authority** in `workspace.hr`:
# MAGIC departments, grades, positions, employees, compensation (restricted), leave balances,
# MAGIC leave requests and HR budget, as of **15 December 2026**.
# MAGIC
# MAGIC The data has problems planted on purpose. `planted_issues` records each one, so the
# MAGIC agent evaluations can check that the agents find them. Everything is generated from a
# MAGIC fixed seed, so every run produces the same rows.
# MAGIC
# MAGIC The same file runs locally (`python notebooks/01_generate_hr_data.py`) and writes CSVs to `data/`.

# COMMAND ----------

import random, datetime as dt
from collections import defaultdict

SEED = 2026
AS_OF = dt.date(2026, 12, 15)
FY = 2026
CATALOG, SCHEMA = "workspace", "hr"
rnd = random.Random(SEED)

DEPARTMENTS = [  # dept_id, name, cost_center, approved_headcount
    ("D01", "Human Resources", "CC-1100", 34),
    ("D02", "Information Technology", "CC-1200", 58),
    ("D03", "Finance", "CC-1300", 40),
    ("D04", "Procurement", "CC-1400", 28),
    ("D05", "Healthcare Quality", "CC-2100", 46),
    ("D06", "Public Health", "CC-2200", 72),
    ("D07", "Legal", "CC-1500", 16),
    ("D08", "Internal Audit", "CC-1600", 14),
]
GRADES = [  # grade, min, mid, max monthly basic salary AED
    ("G4", 9000, 11500, 14000), ("G5", 12000, 15000, 18000), ("G6", 16000, 19500, 23000),
    ("G7", 21000, 25500, 30000), ("G8", 28000, 33500, 39000), ("G9", 36000, 43000, 50000),
    ("G10", 46000, 55000, 64000),
]
TITLES = {
    "D01": [("HR Business Partner", "G8"), ("Recruiter", "G6"), ("Payroll Specialist", "G6"), ("HR Analyst", "G7"), ("HR Officer", "G5")],
    "D02": [("Data Engineer", "G8"), ("Cloud Engineer", "G8"), ("Service Desk Analyst", "G5"), ("Security Analyst", "G7"), ("BI Developer", "G7"), ("Systems Administrator", "G6")],
    "D03": [("Accountant", "G6"), ("Financial Analyst", "G7"), ("Budget Controller", "G8"), ("Accounts Payable Officer", "G5")],
    "D04": [("Procurement Officer", "G6"), ("Category Manager", "G8"), ("Contracts Specialist", "G7")],
    "D05": [("Quality Auditor", "G7"), ("Clinical Quality Specialist", "G8"), ("Accreditation Officer", "G6"), ("Patient Safety Officer", "G7")],
    "D06": [("Epidemiologist", "G8"), ("Public Health Officer", "G6"), ("Health Promotion Specialist", "G6"), ("Data Analyst", "G7"), ("Field Inspector", "G5")],
    "D07": [("Legal Counsel", "G8"), ("Paralegal", "G5"), ("Compliance Officer", "G7")],
    "D08": [("Internal Auditor", "G7"), ("IT Auditor", "G8"), ("Audit Analyst", "G6")],
}
HEAD_TITLES = {"D01": "Director of Human Resources", "D02": "Director of IT", "D03": "Chief Financial Officer",
               "D04": "Head of Procurement", "D05": "Director of Healthcare Quality", "D06": "Director of Public Health",
               "D07": "General Counsel", "D08": "Head of Internal Audit"}
FIRST = ["Aisha", "Omar", "Fatima", "Rahul", "Priya", "Khalid", "Maryam", "Arjun", "Noura", "Yousef", "Sara", "Imran",
         "Layla", "Vikram", "Hessa", "Ahmed", "Meera", "Saeed", "Rania", "Karan", "Hamdan", "Anita", "Mohammed", "Leena",
         "Tariq", "Deepa", "Salem", "Nadia", "Rohan", "Amna", "Faisal", "Kavya", "Sultan", "Grace", "Ibrahim", "Zainab"]
LAST = ["Al Mansoori", "Khan", "Nair", "Al Hashimi", "Sharma", "Haddad", "Pillai", "Al Ketbi", "Fernandes", "Rahman",
        "Iyer", "Al Suwaidi", "Menon", "Saleh", "Das", "Al Dhaheri", "Joseph", "Qureshi", "Al Nuaimi", "Varghese",
        "Al Falasi", "Kapoor", "Mathew", "Al Shamsi", "Hussain"]
LOCATIONS = ["Abu Dhabi HQ"] * 7 + ["Al Ain Office"] * 2 + ["Al Dhafra Office"]

def d(s): return dt.date.fromisoformat(s)
def daterange_workdays(start, n):
    """Return end date after n working days (Mon-Fri) starting at start."""
    days, cur = 0, start
    while True:
        if cur.weekday() < 5:
            days += 1
            if days == n: return cur
        cur += dt.timedelta(days=1)

# COMMAND ----------
# MAGIC %md ## Positions and employees

# COMMAND ----------

positions, employees, compensation = [], [], []
issues = []
used_names = set()
def new_name():
    while True:
        n = f"{rnd.choice(FIRST)} {rnd.choice(LAST)}"
        if n not in used_names:
            used_names.add(n); return n

pos_n = emp_n = 0
dept_heads = {}
for dept_id, dname, cc, approved in DEPARTMENTS:
    extra = 2 if dept_id == "D07" else 0           # PLANTED: Legal has positions above approved headcount
    for i in range(approved + extra):
        pos_n += 1
        pid = f"POS-{pos_n:04d}"
        if i == 0:
            title, grade = HEAD_TITLES[dept_id], "G10"
        else:
            title, grade = rnd.choice(TITLES[dept_id])
        status = "Filled"
        if i > 0:
            status = rnd.choices(["Filled", "Open", "Frozen"], [0.85, 0.12, 0.03])[0]
        opened = None; target_q = None
        if status == "Open":
            opened = AS_OF - dt.timedelta(days=rnd.randint(12, 170))
            target_q = rnd.choice(["Q1-2027", "Q2-2027", "Q4-2026"])
        positions.append(dict(position_id=pid, dept_id=dept_id, job_title=title, grade=grade, status=status,
                              employee_id=None, opened_date=opened, hire_target_quarter=target_q,
                              approved_in_plan=(i < approved)))
# PLANTED: three vacancies open longer than the 6-month review limit (HR-POL-05 clause 1.2)
long_open = [("D03", 236), ("D04", 214), ("D06", 197)]
for k, (dept_id, age) in enumerate(long_open):
    p = next(p for p in positions if p["dept_id"] == dept_id and p["status"] == "Open")
    p["opened_date"] = AS_OF - dt.timedelta(days=age)
    issues.append((f"ISS-01{'abc'[k]}", "vacancy_over_6_months", p["position_id"], f"{p['job_title']} open {age} days; HR-POL-05 1.2 requires review after 6 months"))
legal_extra = [p["position_id"] for p in positions if p["dept_id"] == "D07" and not p["approved_in_plan"]]
issues.append(("ISS-02", "positions_above_approved_headcount", "D07", f"Legal has {len(legal_extra)} positions above its approved headcount of 16 ({', '.join(legal_extra)}); needs CFO + Director of HR approval (HR-POL-05 1.1)"))

for p in positions:
    if p["status"] != "Filled": continue
    emp_n += 1
    eid = f"EMP-{emp_n:04d}"
    name = new_name()
    first, last = name.split(" ", 1)
    hire = AS_OF - dt.timedelta(days=rnd.randint(60, 3800))
    etype = rnd.choices(["Permanent", "Fixed-term"], [0.88, 0.12])[0]
    employees.append(dict(employee_id=eid, full_name=name,
        email=f"{first.lower()}.{last.lower().replace(' ', '')}.{emp_n}@northgate-demo.example",
        dept_id=p["dept_id"], position_id=p["position_id"], job_title=p["job_title"], grade=p["grade"],
        manager_id=None, hire_date=hire, employment_type=etype, location=rnd.choice(LOCATIONS),
        employment_status="Active", is_hr_team=(p["dept_id"] == "D01"), is_people_manager=False))
    p["employee_id"] = eid
    g = next(x for x in GRADES if x[0] == p["grade"])
    basic = rnd.randrange(g[1], g[3], 250)
    housing = round(basic * (0.40 if int(p["grade"][1:]) >= 7 else 0.35), -1)
    transport = 2500 if int(p["grade"][1:]) >= 7 else 1500
    compensation.append(dict(employee_id=eid, basic_salary_aed=basic, housing_allowance_aed=housing,
                             transport_allowance_aed=transport, effective_date=max(hire, d("2026-01-01"))))

# managers: dept head manages G8+ in dept; G8 staff manage some juniors
by_dept = defaultdict(list)
for e in employees: by_dept[e["dept_id"]].append(e)
for dept_id, staff in by_dept.items():
    head = next(e for e in staff if e["grade"] == "G10")
    dept_heads[dept_id] = head["employee_id"]; head["is_people_manager"] = True
    leads = [e for e in staff if e["grade"] in ("G8", "G9") and e is not head][:3] or [head]
    for l in leads: l["manager_id"] = head["employee_id"]; l["is_people_manager"] = True
    for e in staff:
        if e is head or e in leads: continue
        e["manager_id"] = rnd.choice(leads)["employee_id"]
    head["manager_id"] = None

# demo identities mapped to the real Entra tenant users
def make_demo(emp, name, email, title=None):
    emp.update(full_name=name, email=email)
    if title: emp["job_title"] = title
it_staff = [e for e in by_dept["D02"] if e["manager_id"] and e["grade"] in ("G6", "G7")]
danish = it_staff[0]; make_demo(danish, "Danish Gaba", "danishe7@mohitdel7outlook.onmicrosoft.com", "BI Developer")
danish["grade"] = "G7"
danish_mgr = next(e for e in employees if e["employee_id"] == danish["manager_id"])
make_demo(danish_mgr, "Test Approver", "approver@mohitdel7outlook.onmicrosoft.com")
hr_head = next(e for e in employees if e["employee_id"] == dept_heads["D01"])
make_demo(hr_head, "Mohit Gaba", "hr.director@example.com")   # real sign-in email mapped by EMAIL_ALIASES
# PLANTED: two resignations serving notice
for e in rnd.sample([x for x in employees if x["grade"] in ("G5", "G6", "G7") and x is not danish], 2):
    e["employment_status"] = "Notice period"

DEMO = dict(danish=danish["employee_id"], approver=danish_mgr["employee_id"], hr_head=hr_head["employee_id"])

# COMMAND ----------
# MAGIC %md ## Leave balances and requests

# COMMAND ----------

leave_requests = []
booked = defaultdict(list)          # employee_id -> [(start, end)] to stop overlaps
req_n = 0

def workdays_end(start, n):
    return daterange_workdays(start, n)

def free(eid, start, end):
    return all(end < s0 or start > e0 for s0, e0 in booked[eid])

def add_req(emp, ltype, start, days, status, submitted=None, approver=None, decided=None, check=True):
    """Add one leave request. Returns None if it would overlap an existing booking (when check=True)."""
    global req_n
    while start.weekday() >= 5: start += dt.timedelta(days=1)
    end = workdays_end(start, days)
    if check and not free(emp["employee_id"], start, end): return None
    req_n += 1
    if submitted is None:
        submitted = start if ltype == "Sick" else start - dt.timedelta(days=rnd.randint(15, 45))
    approver = approver or emp["manager_id"] or "EXEC-001"   # department heads report to the Executive Director
    if status != "Pending" and decided is None:
        decided = min(submitted + dt.timedelta(days=rnd.randint(0, 3)), AS_OF)
    r = dict(request_id=f"LR-{req_n:05d}", employee_id=emp["employee_id"], leave_type=ltype, start_date=start,
             end_date=end, working_days=days, status=status, submitted_on=submitted, approver_id=approver,
             decided_on=decided if status != "Pending" else None)
    leave_requests.append(r)
    if status != "Rejected": booked[emp["employee_id"]].append((start, end))
    return r

YEAR_START, YEAR_END = d("2026-01-04"), AS_OF - dt.timedelta(days=3)
def random_start(lo=YEAR_START, hi=YEAR_END):
    return lo + dt.timedelta(days=rnd.randint(0, (hi - lo).days))

lapse_ids = set(e["employee_id"] for e in rnd.sample([x for x in employees if x["hire_date"] < d("2025-06-01")
                                                      and x["employee_id"] != DEMO["danish"]], 5))
leave_balances = []
for e in employees:
    eid = e["employee_id"]
    months = (AS_OF.year - e["hire_date"].year) * 12 + AS_OF.month - e["hire_date"].month
    entitlement = 30.0 if months >= 12 else round(2.5 * max(months, 0), 1)
    cf = float(rnd.choice([0, 0, 2, 4, 5, 8, 10])) if e["hire_date"] < d("2026-01-01") else 0.0
    if eid == DEMO["danish"]:
        cf = 4.0
    if eid in lapse_ids:                       # PLANTED: balance far above the 10-day carry-forward cap
        target_bal = float(rnd.randint(22, 27))
    else:
        target_bal = float(min(entitlement + cf, rnd.choice([0, 1, 2, 3, 4, 5, 6, 8, 10, 12])))
    to_take = int(entitlement + cf - target_bal)
    taken = 0
    if eid == DEMO["danish"]:
        for st, n in [("2026-03-16", 5), ("2026-08-17", 10)]:
            add_req(e, "Annual", d(st), n, "Approved"); taken += n
    else:
        tries = 0
        while taken < to_take and tries < 200:
            tries += 1
            n = min(to_take - taken, rnd.choice([1, 2, 3, 5, 5, 5, 10]))
            hi_start = max(e["hire_date"], YEAR_START)
            r = add_req(e, "Annual", random_start(hi_start), n, "Approved")
            if r: taken += n
        # a rejected request now and then (no effect on balance)
        if rnd.random() < 0.15:
            add_req(e, "Annual", random_start(max(e["hire_date"], YEAR_START)), rnd.choice([3, 5]), "Rejected", check=False)
    # sick and other leave
    sick = 0
    for _ in range(rnd.choice([0, 0, 1, 1, 2, 3])):
        n = rnd.choice([1, 1, 2, 3])
        if add_req(e, "Sick", random_start(max(e["hire_date"], YEAR_START)), n, "Approved"): sick += n
    if rnd.random() < 0.08:
        add_req(e, rnd.choice(["Study", "Compassionate", "Unpaid", "Paternity"]), random_start(max(e["hire_date"], YEAR_START)),
                rnd.choice([2, 3, 5]), "Approved")
    # future requests
    pend = 0
    if rnd.random() < 0.25 and target_bal >= 2:
        n = int(min(target_bal, rnd.choice([2, 3, 5])))
        r = add_req(e, "Annual", AS_OF + dt.timedelta(days=rnd.randint(20, 75)), n, "Pending",
                    submitted=AS_OF - dt.timedelta(days=rnd.randint(1, 10)))
        if r: pend += n
    leave_balances.append(dict(employee_id=eid, leave_year=FY, annual_entitlement_days=entitlement,
        carried_forward_days=cf, annual_taken_days=float(taken), annual_pending_days=float(pend),
        annual_balance_days=float(entitlement + cf - taken), sick_taken_days=float(sick)))

bal = {b["employee_id"]: b for b in leave_balances}
# Danish: one sick episode and one pending request, for a readable demo history
add_req(danish, "Sick", d("2026-05-11"), 2, "Approved"); bal[DEMO["danish"]]["sick_taken_days"] += 2
add_req(danish, "Annual", d("2027-01-11"), 3, "Pending", submitted=d("2026-12-10")); bal[DEMO["danish"]]["annual_pending_days"] += 3
issues.append(("ISS-06", "leave_at_risk_of_lapse", ",".join(sorted(lapse_ids)),
               "Balances of 22+ days in mid-December; anything above 10 days lapses on 31 December unless HR approves an exception (HR-POL-01 2.3)"))

# PLANTED: short-notice annual leave (5+ days submitted < 14 days before start, HR-POL-01 2.4)
short = []
for e in rnd.sample([x for x in employees if bal[x["employee_id"]]["annual_balance_days"] >= 7
                     and x["employee_id"] not in lapse_ids and x["employee_id"] != DEMO["danish"]], 4):
    n = rnd.choice([5, 7])
    r = add_req(e, "Annual", d("2026-12-21") + dt.timedelta(days=rnd.randint(0, 3)), n, "Pending",
                submitted=AS_OF - dt.timedelta(days=rnd.randint(0, 2)))
    if r: short.append(r["request_id"]); bal[e["employee_id"]]["annual_pending_days"] += n
issues.append(("ISS-03", "short_notice_leave", ",".join(short), "Annual leave of 5+ days submitted less than 14 days before it starts (HR-POL-01 2.4)"))

# PLANTED: a manager approved their own leave (four-eyes breach)
mgr = next(e for e in employees if e["is_people_manager"] and e["manager_id"] and e["employee_id"] != DEMO["approver"])
r, start = None, d("2026-11-23")
while r is None:                      # find a free slot so this is the only problem with the request
    r = add_req(mgr, "Annual", start, 2, "Approved", approver=mgr["employee_id"])
    start -= dt.timedelta(days=7)
bal[mgr["employee_id"]]["annual_taken_days"] += 2; bal[mgr["employee_id"]]["annual_balance_days"] -= 2
issues.append(("ISS-04", "self_approved_leave", r["request_id"], f"{mgr['full_name']} ({mgr['employee_id']}) approved their own leave; no employee may approve their own leave (HR-POL-01 2.5)"))

# PLANTED: two approved annual requests that overlap
ov = next(e for e in employees if bal[e["employee_id"]]["annual_balance_days"] >= 6 and e["employee_id"] not in lapse_ids
          and e["employee_id"] != DEMO["danish"] and e is not mgr)
r1 = add_req(ov, "Annual", d("2026-12-07"), 3, "Approved", check=False)
r2 = add_req(ov, "Annual", d("2026-12-08"), 2, "Approved", check=False)
bal[ov["employee_id"]]["annual_taken_days"] += 5; bal[ov["employee_id"]]["annual_balance_days"] -= 5
issues.append(("ISS-05", "overlapping_leave", f"{r1['request_id']},{r2['request_id']}", f"Two approved annual leave requests overlap for {ov['employee_id']}"))

# PLANTED: a pending request larger than the remaining balance
low = next(b for b in leave_balances if 1 <= b["annual_balance_days"] <= 4 and b["annual_pending_days"] == 0
           and b["employee_id"] not in (DEMO["danish"], ov["employee_id"], mgr["employee_id"]))
emp_low = next(e for e in employees if e["employee_id"] == low["employee_id"])
r = add_req(emp_low, "Annual", d("2027-02-01"), 10, "Pending", submitted=d("2026-12-01"), check=False)
low["annual_pending_days"] += 10
issues.append(("ISS-07", "request_exceeds_balance", r["request_id"], f"{emp_low['employee_id']} requested 10 days with a balance of {low['annual_balance_days']:g}; requests may not exceed the available balance (HR-POL-01 2.6)"))
leave_requests.sort(key=lambda r: r["request_id"])

# COMMAND ----------
# MAGIC %md ## HR budget

# COMMAND ----------

CATS = {"Salaries & allowances": 0.70, "Training": 0.05, "Recruitment": 0.04, "Contractors": 0.11,
        "Software & licences": 0.06, "Travel": 0.04}
budget = []
headcount = {k: sum(1 for e in employees if e["dept_id"] == k) for k, *_ in DEPARTMENTS}
for dept_id, dname, cc, approved in DEPARTMENTS:
    annual = approved * rnd.uniform(390_000, 450_000)
    for q in ["Q1", "Q2", "Q3", "Q4"]:
        for cat, share in CATS.items():
            b = round(annual * share / 4, -3)
            a = round(b * rnd.uniform(0.86, 1.06), -2)
            if q == "Q4": a = None                            # quarter not closed at AS_OF
            if dept_id == "D02" and cat == "Contractors" and q in ("Q2", "Q3"): a = round(b * 1.34, -2)   # PLANTED
            if dept_id == "D06" and cat == "Recruitment" and q == "Q3": a = round(b * 0.32, -2)          # PLANTED
            if dept_id == "D08" and cat == "Training" and q in ("Q1", "Q2", "Q3"): a = 0.0               # PLANTED
            budget.append(dict(budget_id=f"BUD-{dept_id}-{q}-{''.join(w[0] for w in cat.split()).upper()}",
                               dept_id=dept_id, fiscal_year=FY, quarter=q, category=cat, budget_aed=int(b),
                               actual_aed=None if a is None else int(a)))
issues += [("ISS-08", "contractor_overspend", "D02", "IT Contractors 34% over budget in Q2 and Q3 (21% over for Q1-Q3 combined)"),
           ("ISS-09", "recruitment_underspend", "D06", "Public Health Recruitment at 32% of budget in Q3 while it has open vacancies"),
           ("ISS-10", "zero_training_spend", "D08", "Internal Audit spent nothing on Training in Q1-Q3; two quarters with no spend require a training plan (HR-POL-08 3.1)")]

departments = [dict(dept_id=k, department_name=n, cost_center=c, approved_headcount=a, head_employee_id=dept_heads[k])
               for k, n, c, a in DEPARTMENTS]
grades = [dict(grade=g, min_basic_aed=lo, mid_basic_aed=mid, max_basic_aed=hi) for g, lo, mid, hi in GRADES]
planted = [dict(issue_id=i, issue_type=t, reference=r, description=s) for i, t, r, s in issues]

TABLES = {"hr_departments": departments, "hr_grades": grades, "hr_positions": positions, "hr_employees": employees,
          "hr_compensation": compensation, "hr_leave_balances": leave_balances, "hr_leave_requests": leave_requests,
          "hr_budget": budget, "planted_issues": planted}
for k, v in TABLES.items(): print(f"{k:20s} {len(v):5d} rows")
print("Demo users:", DEMO)

# COMMAND ----------
# MAGIC %md ## Write tables (Databricks) or CSVs (local)

# COMMAND ----------

COMMENTS = {
    "hr_departments": "Departments of Northgate Health Authority with cost centre, approved headcount from the 2026 Workforce Plan, and department head.",
    "hr_grades": "Salary bands by grade: minimum, midpoint and maximum monthly basic salary in AED.",
    "hr_positions": "Workforce plan: one row per position (Filled, Open or Frozen). approved_in_plan is false for positions created above the approved headcount.",
    "hr_employees": "Current employees: department, position, grade, manager, hire date, employment type, location and status. No salary data.",
    "hr_compensation": "RESTRICTED. Individual monthly salary and allowances. Never exposed to agents; use hr_grades bands instead.",
    "hr_leave_balances": "Annual and sick leave position per employee for leave year 2026, as of 15 December 2026.",
    "hr_leave_requests": "Leave requests with type, dates, working days, status, submission date and approver.",
    "hr_budget": "HR-related budget vs actual spend in AED by department, quarter and category for FY2026. Q4 actuals are not available yet.",
    "planted_issues": "Answer key: problems planted on purpose in this generated dataset, used by the agent evaluations.",
}
PKS = {"hr_departments": "dept_id", "hr_grades": "grade", "hr_positions": "position_id", "hr_employees": "employee_id",
       "hr_compensation": "employee_id", "hr_leave_requests": "request_id", "hr_budget": "budget_id", "planted_issues": "issue_id"}

try:
    spark  # noqa: F821  (defined in Databricks)
    IN_DATABRICKS = True
except NameError:
    IN_DATABRICKS = False

if IN_DATABRICKS:
    import pandas as pd
    spark.sql(f"CREATE SCHEMA IF NOT EXISTS {CATALOG}.{SCHEMA}")
    spark.sql(f"DROP VIEW IF EXISTS {CATALOG}.{SCHEMA}.v_positions")   # from the earlier Copilot Studio test
    for name, rows in TABLES.items():
        fq = f"{CATALOG}.{SCHEMA}.{name}"
        df = spark.createDataFrame(pd.DataFrame(rows))
        df.write.mode("overwrite").option("overwriteSchema", "true").saveAsTable(fq)
        spark.sql(f"COMMENT ON TABLE {fq} IS '{COMMENTS[name]}'")
        if name in PKS:
            spark.sql(f"ALTER TABLE {fq} ALTER COLUMN {PKS[name]} SET NOT NULL")
            spark.sql(f"ALTER TABLE {fq} DROP CONSTRAINT IF EXISTS pk_{name}")
            spark.sql(f"ALTER TABLE {fq} ADD CONSTRAINT pk_{name} PRIMARY KEY ({PKS[name]})")
    print("Tables written to", f"{CATALOG}.{SCHEMA}")
else:
    import csv, os
    out = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "data")
    os.makedirs(out, exist_ok=True)
    for name, rows in TABLES.items():
        with open(os.path.join(out, f"{name}.csv"), "w", newline="") as f:
            w = csv.DictWriter(f, fieldnames=list(rows[0].keys())); w.writeheader()
            for r in rows: w.writerow({k: ("" if v is None else v) for k, v in r.items()})
    print("CSVs written to", os.path.abspath(out))
