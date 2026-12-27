# Data dictionary

All tables live in Databricks at `workspace.hr` and are created by `notebooks/01_generate_hr_data.py`.
The data is fictional, generated from a fixed seed, and dated **15 December 2026**.

| Table | Rows | Grain | Classification |
|---|---|---|---|
| `hr_departments` | 8 | One row per department | Internal |
| `hr_grades` | 7 | One row per grade (salary band) | Internal |
| `hr_positions` | 310 | One row per position in the workforce plan | Internal |
| `hr_employees` | 275 | One row per current employee | Internal |
| `hr_compensation` | 275 | One row per employee | **Restricted** (never exposed to agents) |
| `hr_leave_balances` | 275 | One row per employee for leave year 2026 | Internal (own / team / HR only) |
| `hr_leave_requests` | 2,252 | One row per leave request | Internal (own / team / HR only) |
| `hr_budget` | 192 | Department x quarter x category | Internal (own department / HR only) |
| `planted_issues` | 12 | One row per planted problem | Test answer key |

## Key columns

**hr_departments**: `dept_id` (PK), `department_name`, `cost_center`, `approved_headcount` (2026 Workforce Plan), `head_employee_id` → hr_employees.

**hr_grades**: `grade` (PK, G4-G10), `min_basic_aed`, `mid_basic_aed`, `max_basic_aed` (monthly basic salary band).

**hr_positions**: `position_id` (PK), `dept_id`, `job_title`, `grade`, `status` (Filled / Open / Frozen), `employee_id` (when filled), `opened_date` and `hire_target_quarter` (when open), `approved_in_plan` (false = created above approved headcount).

**hr_employees**: `employee_id` (PK), `full_name`, `email` (matches the Entra sign-in for demo users), `dept_id`, `position_id`, `job_title`, `grade`, `manager_id` → hr_employees (null for department heads, who report to the Executive Director `EXEC-001`), `hire_date`, `employment_type` (Permanent / Fixed-term), `location`, `employment_status` (Active / Notice period), `is_hr_team`, `is_people_manager`.

**hr_compensation** (Restricted): `employee_id` (PK), `basic_salary_aed`, `housing_allowance_aed`, `transport_allowance_aed`, `effective_date`.

**hr_leave_balances**: `employee_id`, `leave_year`, `annual_entitlement_days`, `carried_forward_days`, `annual_taken_days`, `annual_pending_days`, `annual_balance_days` (= entitlement + carried forward - taken), `sick_taken_days`. Available to request = balance - pending.

**hr_leave_requests**: `request_id` (PK), `employee_id`, `leave_type` (Annual / Sick / Study / Compassionate / Unpaid / Paternity), `start_date`, `end_date`, `working_days`, `status` (Approved / Pending / Rejected), `submitted_on`, `approver_id`, `decided_on`.

**hr_budget**: `budget_id` (PK), `dept_id`, `fiscal_year`, `quarter` (Q1-Q4), `category` (Salaries & allowances, Training, Recruitment, Contractors, Software & licences, Travel), `budget_aed`, `actual_aed` (null for Q4, not closed yet).

## Consistency rules (checked by `scripts/check_data.py`)

- `annual_taken_days` equals the sum of approved annual requests; `annual_pending_days` equals the sum of pending requests.
- No negative balances; no overlapping requests except the planted one.
- Every problem found by the checks is listed in `planted_issues`, and nothing else.

## Policy library

`docs/policies/` holds 12 current policies (HR-POL-01 to HR-POL-12) and one superseded version (HR-POL-01 v2.0), used to test that the agent cites the current version. Rules in the policies match the data: 14-day notice for 5+ days of leave, 10-day carry-forward cap, 6-month vacancy review, headcount approvals, and the HR data access rules the agent must follow (HR-POL-12).
