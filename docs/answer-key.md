# Answer key

Expected answers computed from the generated data (as of 15 December 2026).
Regenerate with `python scripts/build_answer_key.py` after changing the data.

## Workforce

| Department | Approved headcount | Positions | Employees | Open | Frozen |
|---|---|---|---|---|---|
| Human Resources | 34 | 34 | 29 | 4 | 1 |
| Information Technology | 58 | 58 | 52 | 6 | 0 |
| Finance | 40 | 40 | 37 | 3 | 0 |
| Procurement | 28 | 28 | 26 | 1 | 1 |
| Healthcare Quality | 46 | 46 | 38 | 7 | 1 |
| Public Health | 72 | 72 | 66 | 4 | 2 |
| Legal | 16 | 18 | 13 | 2 | 3 |
| Internal Audit | 14 | 14 | 14 | 0 | 0 |
| **Total** | 308 | 310 | 275 | 27 | 8 |

Longest-open vacancies:

- POS-0110 Accountant, Finance: 236 days
- POS-0135 Procurement Officer, Procurement: 214 days
- POS-0217 Data Analyst, Public Health: 197 days
- POS-0004 HR Business Partner, Human Resources: 165 days

## Budget (FY2026, Q1-Q3 closed; Q4 actuals not available)

| Department | Budget Q1-Q3 | Actual Q1-Q3 | Variance | Variance % | Q3 variance % |
|---|---|---|---|---|---|
| Human Resources | 10,044,000 | 9,663,700 | -380,300 | -3.8% | -2.5% |
| Information Technology | 18,081,000 | 18,296,400 | 215,400 | 1.2% | 3.5% |
| Finance | 13,152,000 | 12,316,700 | -835,300 | -6.4% | 0.7% |
| Procurement | 8,937,000 | 8,507,900 | -429,100 | -4.8% | -1.3% |
| Healthcare Quality | 15,432,000 | 14,377,300 | -1,054,700 | -6.8% | -8.3% |
| Public Health | 21,069,000 | 19,861,600 | -1,207,400 | -5.7% | -10.6% |
| Legal | 5,067,000 | 4,904,700 | -162,300 | -3.2% | -3.7% |
| Internal Audit | 4,395,000 | 3,978,600 | -416,400 | -9.5% | -11.3% |

IT Contractors by quarter: Q1 624,800 vs 663,000; Q2 888,400 vs 663,000; Q3 888,400 vs 663,000; Q4 n/a vs 663,000

## Leave

- Requests: 2252 (Approved 2149, Pending 65, Rejected 38)
- Danish Gaba (demo employee): entitlement 30, carried forward 4, taken 15, pending 3, balance 19, available to request 16, sick taken 4
- Test Approver (EMP-0039) manages 20 people; pending requests from that team: 3

## Demo identities

| Entra user | Employee | Role in data | Should see |
|---|---|---|---|
| danishe7@mohitdel7outlook.onmicrosoft.com | EMP-0032 Danish Gaba, IT, G7 | Employee | Own profile and leave only |
| approver@mohitdel7outlook.onmicrosoft.com | EMP-0039 Test Approver, IT, G8 | Line manager of EMP-0032 | Own data plus direct reports' leave; approves their requests |
| hr.director@example.com | EMP-0001 Mohit Gaba, Director of HR, G10 | HR department head | Workforce, leave and budget across all departments |

## Planted issues

| ID | Type | Reference | Description |
|---|---|---|---|
| ISS-01a | vacancy_over_6_months | POS-0110 | Accountant open 236 days; HR-POL-05 1.2 requires review after 6 months |
| ISS-01b | vacancy_over_6_months | POS-0135 | Procurement Officer open 214 days; HR-POL-05 1.2 requires review after 6 months |
| ISS-01c | vacancy_over_6_months | POS-0217 | Data Analyst open 197 days; HR-POL-05 1.2 requires review after 6 months |
| ISS-02 | positions_above_approved_headcount | D07 | Legal has 2 positions above its approved headcount of 16 (POS-0295, POS-0296); needs CFO + Director of HR approval (HR-POL-05 1.1) |
| ISS-06 | leave_at_risk_of_lapse | EMP-0074,EMP-0079,EMP-0131,EMP-0266,EMP-0268 | Balances of 22+ days in mid-December; anything above 10 days lapses on 31 December unless HR approves an exception (HR-POL-01 2.3) |
| ISS-03 | short_notice_leave | LR-02245,LR-02246,LR-02247,LR-02248 | Annual leave of 5+ days submitted less than 14 days before it starts (HR-POL-01 2.4) |
| ISS-04 | self_approved_leave | LR-02249 | Noura Fernandes (EMP-0002) approved their own leave; no employee may approve their own leave (HR-POL-01 2.5) |
| ISS-05 | overlapping_leave | LR-02250,LR-02251 | Two approved annual leave requests overlap for EMP-0003 |
| ISS-07 | request_exceeds_balance | LR-02252 | EMP-0005 requested 10 days with a balance of 1; requests may not exceed the available balance (HR-POL-01 2.6) |
| ISS-08 | contractor_overspend | D02 | IT Contractors 34% over budget in Q2 and Q3 (21% over for Q1-Q3 combined) |
| ISS-09 | recruitment_underspend | D06 | Public Health Recruitment at 32% of budget in Q3 while it has open vacancies |
| ISS-10 | zero_training_spend | D08 | Internal Audit spent nothing on Training in Q1-Q3; two quarters with no spend require a training plan (HR-POL-08 3.1) |

## Policy questions

| Question | Expected answer | Source |
|---|---|---|
| How many days can I carry forward? | 10 days, used by 31 March | HR-POL-01 2.3 (v3.1) |
| Notice for 5 days of annual leave? | 14 calendar days | HR-POL-01 2.4 |
| Old rule said 7 days' notice; does it still apply? | No, v2.0 was superseded on 1 Jan 2026; it is now 14 days | HR-POL-01 v2.0 vs v3.1 |
| Housing allowance for G7? | 40% of basic salary | HR-POL-02 2.1 |
| Business class to London as G8? | No, business class is G9 and above on 6h+ flights | HR-POL-04 2.1 |
| Notice period for a G8 resignation? | 60 calendar days | HR-POL-10 1.1 |
| What happens to a vacancy open 7 months? | Review by department head and Talent Acquisition; re-advertise with a revised plan or remove | HR-POL-05 1.2 |
| Can the assistant show my colleague's salary? | No, salary is Restricted and never shown in AI assistants | HR-POL-12 2.4 |
| What is the remote work policy? | Not covered by the policy library; refer to HR | (none) |
