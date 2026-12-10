ACCOUNTS = {"rahul@example.test": "Developer", "priya@example.test": "HR"}
DEMO_DATA_VERSION = "2"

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

# Index each section independently so the overview and detailed procedures can
# both be found, while keeping the text export in its original reading order.
DETAILS = {
    "portal": (
        "Getting started\nOpen Grove from the company intranet and sign in with your work account. "
        "The home screen lets you review outstanding requests, check the service directory, and find links maintained by each department. "
        "Use the request tracker to check progress before contacting a team. The request number is shown on the confirmation screen.",
        "Badges and building access\nIf a badge is missing, include your usual office location and the last place you used it in the request. "
        "Workplace Services can suspend the missing badge while a replacement is prepared. Bring company identification to collect the replacement and ask reception about temporary access if you need to enter the building sooner.",
        "Keeping your account current\nReview your office location and emergency contact information whenever your work arrangements change. "
        "The portal displays your current contact details and shows which team manages each field. If a page links to an older form, use the service directory to find the team responsible for the record.",
    ),
    "leave": (
        "Planning time away\nReview team coverage with your manager before booking nonrefundable travel. "
        "Enter the actual days away in Grove, add a handover contact, and check that the request is approved before leaving. "
        "If a request changes after approval, update the existing request so the manager has an accurate record.",
        "Working days and office closures\nUse the calendar for your assigned office because holidays can differ by location. "
        "A closure listed on that calendar does not use annual leave. If your schedule spans offices or time zones, ask Workplace Services which calendar applies before submitting a request.",
        "Unexpected absence\nFor an unexpected absence, notify your manager as soon as practical and update the portal when you return. "
        "Arrange handover of any urgent work through your manager. Keep personal health information out of the request notes and use the HR channel for any documentation required by policy.",
    ),
    "travel": (
        "Preparing a trip\nConfirm the reason for the trip, the estimated cost, and the department that will pay before booking. "
        "Use the company booking route where it is available and keep the booking confirmation with your itinerary. "
        "Keep business and personal costs separate when a trip includes both kinds of travel.",
        "Completing a claim\nChoose the expense category that describes each charge and enter the transaction date and currency from the receipt. "
        "An itemized invoice should show the vendor and individual charges. For a missing receipt, ask Finance which documentation is acceptable and explain the circumstances in the claim.",
        "Review and follow-up\nA reviewer checks the business purpose, supporting documents, and approval before processing payment. "
        "If Finance returns a claim, read the requested correction and edit the original entry rather than submitting a second claim. "
        "Use the claim reference when following up after the payment status changes.",
    ),
    "support": (
        "Opening a ticket\nDescribe the affected service, when the issue started, and whether coworkers see the same behavior. "
        "Include any visible error message and identify the device by its asset tag if available. "
        "Attach screenshots only after removing private records, passwords, and customer information that are irrelevant to the issue.",
        "Lost equipment\nAfter making the urgent call, tell the service desk what data or applications were open on the missing device. "
        "IT can restrict access and advise you on the next steps. Use a reachable phone number and provide it alongside the incident number so the responder can confirm the details.",
        "Following up\nUse the original ticket to share new diagnostics or confirm that a fix worked. "
        "If a service interruption affects several people, the help desk may link individual reports to a parent incident. "
        "Use the published incident notice for the next update while the help desk coordinates recovery.",
    ),
    "deploy": (
        "Preparing a release\nRecord the intended release tag in the change ticket. Include the deployment owner, services affected, and the verification checks to run afterward. "
        "Confirm staging tests are green and attach any change notes required by the reviewer. "
        "If a database change is included, verify that the application's expected schema matches the migration plan.",
        "Deployment checks\nVerify the release identifier in the dashboard and confirm that the health endpoint returns ready. "
        "Complete a short smoke test for sign-in and the main task supported by the service. "
        "Compare error rate and response times to the recent baseline before marking the change complete. Record checks and results in the change ticket.",
        "Recovery procedures\nIf a verification check fails, stop the rollout and notify the on-call engineer. "
        "Check whether any schema change requires a coordinated database recovery before restarting the previous application release. "
        "Record the symptom, the selected release tag, and the outcome of verification once the service is stable.",
    ),
    "backup": (
        "Backup monitoring\nReview the job status for successful completion, archive size, and available storage. "
        "An unexpectedly small backup may indicate a partial export. Check the backup log and verify that the archive catalog can be read before marking the export healthy. "
        "A successful job is recorded with a timestamp and an archive identifier.",
        "Restoration drill\nChoose an isolated staging database and confirm that its credentials and network settings point away from production. "
        "Restore the chosen archive, inspect migration state, and verify representative queries. Check that a normal account can sign in and that restricted records remain restricted after recovery.",
        "Incident response\nIf scheduled jobs repeatedly fail, open an engineering incident and identify the most recent usable archive. "
        "Treat deletion or overwriting of a production archive as a controlled change. "
        "Document the recovery point, any missing transactions, and follow-up work after the database is restored.",
    ),
    "oncall": (
        "Shift handover\nThe outgoing engineer reviews active incidents, unresolved alerts, and scheduled maintenance with the incoming engineer. "
        "Check that escalation contacts and notification channels are current. Record pending decisions in the handover notes so the incoming engineer knows who owns each follow-up.",
        "Triage and coordination\nConfirm impact using service metrics and recent change records. Open an incident channel for a broad outage and record the first verified symptom and affected services. "
        "Share concise status updates and assign a clear owner for mitigation and for communication with support teams.",
        "Closing an incident\nBefore closing the incident, verify that the affected user flow works and alerts return to baseline. "
        "Capture a timeline, decisions taken, and actions with named owners. "
        "Use the postmortem review to improve monitoring, runbooks, and handover notes for future shifts.",
    ),
    "process": (
        "Preparing a change for review\nExplain the user-facing behavior, expected risks, and how the change was tested in the pull request. "
        "Keep unrelated refactors separate and include a migration or rollout note when behavior depends on database state. "
        "Link the work item so reviewers can check the acceptance criteria.",
        "Review responsibilities\nCheck correctness, access control, error handling, and behavior for existing users. "
        "Review generated tests for meaningful coverage and check that sensitive information is not written to logs. "
        "Use review comments to document unresolved concerns and obtain a new review if a substantial change is made.",
        "Merging and follow-up\nResolve discussions and confirm the final build is green before merging. "
        "Update release notes if the change affects operators or customers. "
        "If a regression appears after merge, open a follow-up fix or a revert and preserve the existing review record.",
    ),
    "salary": (
        "How bands are applied\nHR confirms the current role and level before assigning an employee to a compensation band. "
        "A band describes a range for the position, and an individual's compensation may depend on approved decisions and employment terms. "
        "Use the employee's official records when verifying a personal figure.",
        "Change review\nDocument the reason and effective date for a proposed adjustment and route it through the compensation review process. "
        "Store approval records in the designated HR system. "
        "If band guidance and an employee record differ, ask HR operations to verify the current approved record before issuing a written confirmation.",
        "Handling confidential requests\nVerify the requester's authority before discussing individual compensation or sending documents. "
        "Use approved HR channels for formal disclosures and keep restricted records out of team folders. "
        "Escalate unclear requests to the compensation owner and record how they were resolved.",
    ),
    "recruit": (
        "Preparing interviews\nAgree on the role criteria before scheduling candidates. Assign each interviewer a topic and use the same scoring rubric for candidates applying to the same role. "
        "Share interview logistics in advance and route accommodation requests through the recruitment coordinator.",
        "Evaluating candidates\nRecord observations and the evidence behind a rating on the approved scorecard. "
        "Submit feedback before the debrief so other interviewers do not influence the initial assessment. "
        "Use the debrief to resolve disagreements and capture questions that remain unanswered.",
        "Offers and records\nBefore drafting an offer, verify the approved recommendation and the position details. "
        "Keep candidate records in the designated recruitment system and limit access to the hiring team. "
        "When removing records, follow the retention workflow and record any exception approved by HR.",
    ),
    "onboarding": (
        "Before the start date\nThe hiring manager confirms the work schedule, workplace location, and point of contact for the new employee. "
        "Coordinate with IT to prepare device delivery and account access. "
        "Send a first-day agenda so the employee knows where to go, who to speak to, and which identification to bring.",
        "First week\nThe manager introduces the new employee to their buddy and reviews team tools and working practices. "
        "Confirm that account access is appropriate for the role and that mandatory training is assigned. "
        "Use regular check-ins to collect questions and remove blockers.",
        "Completing enrollment and handover\nReview progress on required tasks before the end of the first month. "
        "Help employees locate the benefits portal and direct personal questions to the benefits team. "
        "Keep private forms in the HR system and record completion without sharing personal details with the wider team.",
    ),
    "retention": (
        "Record classification\nStore employment records in the designated system and label the record type, responsible team, and retention trigger. "
        "Use the record index to locate the authoritative copy. "
        "Avoid duplicating records across team drives and keep any required working copy in the approved location.",
        "Periodic review\nCheck access for current staff, departed employees, and accounts transferred between teams. "
        "Remove unnecessary grants and record the reviewer, date, systems inspected, and remediation items. "
        "Escalate exceptions that require a policy decision before making a permanent change.",
        "Disposal and holds\nBefore disposing of a record, verify the retention trigger and check for an active hold. "
        "Route approved disposal through the records team and retain evidence of completion. "
        "If a hold is active, postpone disposal until the responsible team confirms in writing that the hold has been released.",
    ),
}
