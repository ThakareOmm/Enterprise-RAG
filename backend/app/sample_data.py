ACCOUNTS = {"rahul@example.test": "Developer", "priya@example.test": "HR"}

DOCUMENTS = [
    ("portal", "Employee portal.txt", ["Employee"],
     "The employee portal is called Grove. The Grove employee portal is available at the company intranet. "
     "Submit a badge replacement request through Workplace Services in Grove."),
    ("leave", "Leave and holidays.txt", ["Employee"],
     "Employees receive 18 days of annual leave per calendar year. The leave balance is visible in Grove. "
     "Submit annual leave requests to your line manager at least five working days in advance. "
     "The office holiday calendar is published each January by Workplace Services."),
    ("travel", "Travel and expenses.txt", ["Employee"],
     "Submit business travel receipts within 30 calendar days after the trip. Travel reimbursement requires "
     "an itemized receipt and manager approval. Finance publishes the reimbursement status in Grove."),
    ("support", "IT service desk.txt", ["Employee"],
     "Contact the IT service desk using the Help Desk section of Grove. Report a lost company laptop immediately "
     "by calling the IT service desk. The service desk handles password resets and device replacement."),
    ("deploy", "Deployment runbook.txt", ["Developer"],
     "Deploy application changes on Tuesday or Thursday from 14:00 to 16:00 IST. A production deployment must "
     "have approval from a second developer. To roll back a deployment, redeploy the last healthy release tag."),
    ("backup", "Database backup guide.txt", ["Developer"],
     "PostgreSQL database backups are encrypted and retained for 30 days. The backup job runs daily at 02:00 IST. "
     "Developers verify database restoration in staging on the first Monday of each month."),
    ("oncall", "On-call handbook.txt", ["Developer"],
     "The engineering on-call rotation changes each Monday at 09:00 IST. Escalate a priority-one incident to "
     "the incident commander within 15 minutes. Store the postmortem in the engineering runbooks."),
    ("process", "Code review policy.txt", ["Developer"],
     "Every pull request requires one approving code review before merge. The main branch requires a passing "
     "continuous integration build. Apply the security-review label to any change to authentication."),
    ("salary", "Salary structure.txt", ["HR"],
     "The salary structure for employees uses three bands called CEDAR-27. Salary Band A ranges from INR 600,000 "
     "to INR 800,000 per year. Salary Band B ranges from INR 800,001 to INR 1,200,000 per year. Salary Band C "
     "starts at INR 1,200,001 per year. HR reviews the salary structure each April."),
    ("recruit", "Recruitment playbook.txt", ["HR"],
     "Recruitment requires two structured interviews per candidate. HR retains interview scorecards for 12 months. "
     "The hiring manager approves the hiring recommendation before HR issues an offer letter."),
    ("onboarding", "Onboarding checklist.txt", ["HR"],
     "HR sends the new employee onboarding checklist five business days before the start date. Benefits enrollment "
     "closes 30 days after joining. A buddy is assigned during the first week of onboarding."),
    ("retention", "Personnel records.txt", ["HR"],
     "Personnel records are retained for seven years after the employee leaves. Review access to personnel records "
     "quarterly. HR processes personnel record requests through the HR operations queue."),
]
