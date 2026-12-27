"""Generate the Northgate HR policy library as PDFs in docs/policies/.

The rules here match the generated data (notice periods, carry-forward cap, vacancy review,
headcount approvals), so agents can be tested on questions that combine policy and data.
All content is fictional.
"""
import os
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle, KeepTogether
from reportlab.lib import colors
from reportlab.lib.units import cm

ORG = "Northgate Health Authority"
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "docs", "policies")
ss = getSampleStyleSheet()
H1 = ParagraphStyle("h1", parent=ss["Heading1"], fontSize=16, spaceAfter=4)
H2 = ParagraphStyle("h2", parent=ss["Heading2"], fontSize=12, spaceBefore=10, spaceAfter=4)
B = ParagraphStyle("b", parent=ss["BodyText"], fontSize=10, leading=14)
SMALL = ParagraphStyle("s", parent=B, fontSize=8.5, textColor=colors.grey)
WARN = ParagraphStyle("w", parent=B, textColor=colors.HexColor("#9b1c1c"))

def build(code, title, owner, effective, version, sections, status="Current", superseded_by=None, table=None):
    fname = f"{code} {title}{' (SUPERSEDED v' + version + ')' if status != 'Current' else ''}.pdf"
    doc = SimpleDocTemplate(os.path.join(OUT, fname), pagesize=A4, leftMargin=2.2*cm, rightMargin=2.2*cm,
                            topMargin=2*cm, bottomMargin=2*cm, title=f"{code} {title} v{version}", author=ORG)
    s = [Paragraph(ORG, B), Paragraph(f"{code}: {title}", H1),
         Paragraph(f"Policy owner: {owner} | Effective: {effective} | Version {version} | Status: <b>{status}</b> | Classification: Internal", B)]
    if superseded_by:
        s.append(Paragraph(f"SUPERSEDED: this version was replaced by {superseded_by}. Do not apply it to new requests.", WARN))
    s.append(Spacer(1, 6))
    for i, (head, clauses) in enumerate(sections, 1):
        s.append(Paragraph(f"{i}. {head}", H2))
        for j, c in enumerate(clauses, 1):
            s.append(Paragraph(f"<b>{i}.{j}</b> {c}", B)); s.append(Spacer(1, 3))
    if table:
        cap, rows = table
        t = Table(rows, hAlign="LEFT", repeatRows=1)
        t.setStyle(TableStyle([("GRID", (0, 0), (-1, -1), 0.4, colors.grey), ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#eef2f7")),
                               ("FONTSIZE", (0, 0), (-1, -1), 9)]))
        s.append(KeepTogether([Paragraph(cap, H2), t]))
    s += [Spacer(1, 12), Paragraph("Fictional policy generated for a demonstration project. It does not describe any real organisation.", SMALL)]
    doc.build(s)
    return fname

DIR = "Director of Human Resources"
P = []
P.append(build("HR-POL-01", "Leave Policy", DIR, "1 January 2026", "3.1", [
 ("Purpose and scope", ["This policy sets out leave entitlements for all permanent and fixed-term employees of the Authority.",
   "Contractors and secondees follow the leave terms in their own contracts and are not covered by this policy."]),
 ("Annual leave", ["Employees receive 30 working days of paid annual leave per leave year (1 January to 31 December), accrued at 2.5 days per completed month of service.",
   "Employees in their first six months of service may take up to 7.5 days of accrued leave.",
   "Up to 10 unused days may be carried forward into the next leave year and must be used by 31 March. Any balance above 10 days lapses on 31 December unless the Director of Human Resources approves an exception in writing before 15 December.",
   "Requests for 5 or more consecutive working days must be submitted at least 14 calendar days before the first day of leave. Shorter requests need 3 calendar days' notice.",
   "Annual leave is approved by the employee's line manager. Department heads' leave is approved by the Executive Director. No employee may approve their own leave.",
   "A request may not exceed the employee's available balance (balance minus days already pending)."]),
 ("Sick leave", ["Employees receive up to 15 days of fully paid sick leave per leave year, followed by 30 days at half pay and 45 days unpaid.",
   "A medical certificate is required for any absence of more than 2 consecutive working days.",
   "Sick leave does not accrue and cannot be carried forward."]),
 ("Family leave", ["Maternity leave is 90 calendar days: 60 days at full pay and 30 days at half pay.",
   "Paternity leave is 5 working days at full pay, to be taken within 6 months of the child's birth.",
   "Compassionate leave of 5 working days is granted on the death of a spouse, parent, child or sibling, and 3 working days for other first-degree relatives."]),
 ("Other leave", ["Study leave of up to 10 working days per year may be granted for approved exams linked to the employee's role.",
   "Hajj leave of up to 30 calendar days, of which 20 are paid, may be taken once during employment.",
   "Unpaid leave of up to 20 working days per year requires approval from the department head and Human Resources."]),
]))
P.append(build("HR-POL-01", "Leave Policy", DIR, "1 January 2024", "2.0", [
 ("Annual leave", ["Employees receive 26 working days of paid annual leave per leave year.",
   "Up to 15 unused days may be carried forward and must be used by 30 June.",
   "Requests for 5 or more consecutive working days must be submitted at least 7 calendar days in advance."]),
 ("Sick leave", ["Employees receive up to 15 days of fully paid sick leave per year.",
   "A medical certificate is required for any absence of more than 3 consecutive working days."]),
], status="Superseded", superseded_by="HR-POL-01 version 3.1, effective 1 January 2026"))
P.append(build("HR-POL-02", "Allowances and Benefits", "Head of Compensation and Benefits", "1 January 2026", "2.4", [
 ("Purpose", ["This policy defines allowances paid in addition to basic salary and how they are calculated."]),
 ("Housing and transport", ["Housing allowance is 35% of basic salary for grades G4 to G6 and 40% for grades G7 and above.",
   "Transport allowance is a fixed AED 1,500 per month for grades G4 to G6 and AED 2,500 for grades G7 and above.",
   "Employees provided with Authority housing or a company car do not receive the matching allowance."]),
 ("Education allowance", ["Employees at grade G8 and above receive up to AED 30,000 per child per academic year, for a maximum of 3 children aged 4 to 18.",
   "Claims must be submitted with the school invoice within 60 days of the start of the term."]),
 ("Medical and other benefits", ["Employees and up to 4 dependants are covered by the Authority's medical insurance from the first day of employment.",
   "One economy return air ticket to the home country per year is provided for the employee, spouse and up to 2 children.",
   "Mobile phone allowance of AED 300 per month applies only to roles listed in Annex A."]),
 ("Changes and recovery", ["Allowances change from the first day of the month after a promotion or grade change.",
   "Allowances paid in error are recovered from salary over a period agreed with the employee, not exceeding 6 months."]),
], table=("Annex B: Salary bands (monthly basic, AED)", [["Grade", "Minimum", "Midpoint", "Maximum"],
   ["G4", "9,000", "11,500", "14,000"], ["G5", "12,000", "15,000", "18,000"], ["G6", "16,000", "19,500", "23,000"],
   ["G7", "21,000", "25,500", "30,000"], ["G8", "28,000", "33,500", "39,000"], ["G9", "36,000", "43,000", "50,000"],
   ["G10", "46,000", "55,000", "64,000"]])))
P.append(build("HR-POL-03", "Code of Conduct", DIR, "1 March 2026", "4.0", [
 ("Principles", ["Employees must act with integrity, protect patient and employee confidentiality, and avoid conflicts of interest."]),
 ("Conflicts of interest", ["Employees must declare any financial or family interest in a supplier, applicant or contract within 5 working days of becoming aware of it.",
   "Employees may not take part in a recruitment, procurement or approval decision involving themselves or a relative up to the fourth degree."]),
 ("Gifts and hospitality", ["Gifts worth more than AED 200 must be declined or declared to the Ethics Office within 3 working days.",
   "Cash or cash-equivalent gifts must always be declined, whatever their value."]),
 ("Confidentiality and data", ["Patient data and individual salary data are classified as Restricted and may only be accessed for an approved business purpose.",
   "Sharing Restricted data through personal email or messaging apps is a serious breach."]),
 ("Breaches", ["Suspected breaches may be reported to the line manager, Human Resources or the confidential Ethics hotline.",
   "Disciplinary outcomes follow HR-POL-09 Grievance and Disciplinary Procedure."]),
]))
P.append(build("HR-POL-04", "Business Travel", "Head of HR Operations", "1 February 2026", "2.1", [
 ("Approval", ["All business travel must be approved in advance by the department head; travel outside the GCC also needs Executive Director approval.",
   "Travel requests must be submitted at least 10 working days before departure, except in emergencies."]),
 ("Class of travel", ["Economy class applies to flights under 6 hours. Business class applies to flights of 6 hours or more for grades G9 and above."]),
 ("Per diem and hotels", ["Daily allowance is AED 600 within the GCC and AED 900 for other international travel, covering meals and local transport.",
   "Hotel costs are reimbursed at actual cost up to AED 1,200 per night, or AED 1,800 in cities listed in Annex B."]),
 ("Claims", ["Expense claims must be submitted with receipts within 30 days of return. Claims submitted more than 60 days after return are not paid."]),
]))
P.append(build("HR-POL-05", "Recruitment and Workforce Planning", "Head of Talent Acquisition", "1 January 2026", "3.0", [
 ("Workforce plan", ["Each department's approved headcount is set in the annual Workforce Plan. Creating positions above the approved headcount requires joint approval from the Chief Financial Officer and the Director of Human Resources.",
   "A vacancy that remains open for more than 6 months (180 days) must be reviewed by the department head and Talent Acquisition, and either re-advertised with a revised plan or removed from the Workforce Plan.",
   "Frozen positions may not be advertised until the freeze is lifted by the Chief Financial Officer."]),
 ("Requisitions", ["A hiring requisition must state the position ID, grade, budget code and justification, and be approved by the department head and Finance.",
   "Positions at grade G10 also need Executive Director approval."]),
 ("Selection", ["Shortlists must include at least 3 candidates where the market allows.",
   "Interview panels have at least 3 members, including one from Human Resources and one from outside the hiring team.",
   "The target time from requisition approval to offer is 45 days."]),
 ("Offers", ["Offers above the midpoint of the salary band need approval from the Head of Compensation and Benefits.",
   "Pre-employment checks (references, qualifications and medical fitness) must be completed before the start date."]),
]))
P.append(build("HR-POL-06", "Performance Management", DIR, "1 January 2026", "2.0", [
 ("Cycle", ["The performance year runs from 1 January to 31 December. Objectives are agreed by 31 January, with a mid-year review by 31 July and a final review by 31 January of the following year.",
   "Each employee has between 4 and 6 objectives, at least one of which relates to learning and development."]),
 ("Ratings", ["Final ratings use a 5-point scale: 5 Exceptional, 4 Exceeds, 3 Meets, 2 Partially meets, 1 Does not meet.",
   "Ratings are calibrated by department; no more than 15% of a department may receive a rating of 5."]),
 ("Outcomes", ["A rating of 1, or two consecutive ratings of 2, leads to a Performance Improvement Plan of 90 days.",
   "Annual increments are applied on 1 April and depend on the final rating and the employee's position in the salary band."]),
]))
P.append(build("HR-POL-07", "Probation and Confirmation", DIR, "1 January 2026", "1.3", [
 ("Probation", ["New employees serve a probation period of 6 months, which may be extended once by up to 3 months.",
   "During probation either party may end employment with 14 calendar days' notice."]),
 ("Confirmation", ["The line manager must complete the probation review form at least 10 working days before probation ends.",
   "If no decision is recorded by the end of probation, HR contacts the department head within 5 working days; employment is not confirmed automatically."]),
]))
P.append(build("HR-POL-08", "Training and Development", "Head of Learning and Development", "1 January 2026", "2.2", [
 ("Entitlement", ["Every employee should complete at least 40 hours of training per year, including mandatory compliance courses.",
   "Each department receives an annual training budget in the HR budget under the category 'Training'. Unspent training budget does not carry forward."]),
 ("Approval", ["Courses up to AED 5,000 are approved by the line manager; above AED 5,000 by the department head; above AED 20,000 also by the Director of Human Resources.",
   "Employees who receive sponsored training above AED 20,000 and resign within 24 months repay a pro-rated share of the cost."]),
 ("Monitoring", ["Department heads review training spend quarterly. A department with no training spend for two consecutive quarters must submit a training plan to Learning and Development."]),
]))
P.append(build("HR-POL-09", "Grievance and Disciplinary Procedure", DIR, "1 March 2026", "3.0", [
 ("Grievances", ["An employee may raise a grievance in writing with their line manager, or with Human Resources if the grievance concerns the line manager.",
   "A grievance meeting is held within 10 working days and the outcome is confirmed in writing within 5 working days of the meeting.",
   "The employee may appeal to the department head within 10 working days of the outcome."]),
 ("Disciplinary actions", ["Disciplinary outcomes, in increasing order, are: verbal warning, first written warning, final written warning, and dismissal.",
   "Warnings remain on file for 12 months (verbal and first written) or 24 months (final written).",
   "Gross misconduct, including fraud and deliberate disclosure of Restricted data, may lead to dismissal without prior warnings."]),
]))
P.append(build("HR-POL-10", "Resignation and End of Service", DIR, "1 January 2026", "2.1", [
 ("Notice", ["Employees must give written notice of resignation: 30 calendar days for grades G4 to G7, 60 days for G8 and G9, and 90 days for G10.",
   "Annual leave may not be taken during the notice period without the department head's approval; the remaining balance is paid at the end of service."]),
 ("End-of-service gratuity", ["Employees with at least one year of continuous service receive a gratuity of 21 days' basic salary for each of the first five years and 30 days' basic salary for each additional year.",
   "Gratuity is calculated on the last basic salary and paid with the final settlement within 14 days of the last working day."]),
 ("Exit process", ["Human Resources holds an exit interview with every leaver and reports themes to the Executive Committee quarterly."]),
]))
P.append(build("HR-POL-11", "Working Hours and Overtime", "Head of HR Operations", "1 January 2026", "1.4", [
 ("Working hours", ["The standard working week is 40 hours, Monday to Friday, with core hours from 09:00 to 14:00.",
   "During Ramadan, working hours are reduced by 2 hours per day."]),
 ("Overtime", ["Overtime is paid only to grades G4 to G6 and must be approved in advance by the line manager.",
   "Overtime is paid at 125% of the hourly basic rate on working days and 150% on weekends and public holidays.",
   "Overtime may not exceed 2 hours per day or 30 hours per month."]),
]))
P.append(build("HR-POL-12", "HR Data Protection and Access", "Head of HR Information Systems", "1 March 2026", "1.2", [
 ("Data classes", ["Individual salary and allowance data, medical information and disciplinary records are Restricted.",
   "Organisational data such as headcount, vacancies, grades and salary bands is Internal."]),
 ("Access rules", ["Employees may view their own records. Line managers may view leave and position data for their direct and indirect reports.",
   "Department heads may view budget and workforce data for their own department only.",
   "Members of the Human Resources department may view workforce and leave data across all departments.",
   "Restricted data may only be viewed by Compensation and Benefits staff and is never shown in self-service tools, reports or AI assistants."]),
 ("Automated tools", ["Automated assistants must apply the same access rules as the person using them, and must record who asked for what and when.",
   "Any change to employee data made through an automated tool requires human approval by an authorised person who is not the requester."]),
]))
print("\n".join(sorted(P)))
