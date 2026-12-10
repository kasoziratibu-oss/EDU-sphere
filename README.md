# EduSphere — Multi-School Management System (local prototype)

EduSphere is a local-first Python + Streamlit school management application for Ugandan schools. It includes a multi-school database structure, role-based login, student records, parent links, fees and receipts, requirements tracking, academic setup, marks entry and locking, attendance, report PDFs, announcements, school audit logs, platform school/subscription administration, and SQLite backup support.

> **Development status:** This is a functional first implementation / MVP foundation, not a fully audited production school ERP. Before using real student or financial data, complete the hardening and feature checklist in `docs/ROADMAP.md`, test the app with your school workflows, and arrange an independent security review.

## 1. Requirements

- Windows 10/11
- Python 3.11 or later (Python 3.14 is supported by the current dependency set)
- Visual Studio Code (recommended)
- Internet access for the first package installation only

## 2. Open the project

1. Extract the project ZIP into a folder, for example `C:\EduSphere\school_management_system`.
2. Open Visual Studio Code.
3. Choose **File → Open Folder** and select `school_management_system`.
4. Open **Terminal → New Terminal**.

## 3. Create a virtual environment

In the VS Code terminal, run:

```powershell
py -m venv .venv
.\.venv\Scripts\python.exe -m pip install --upgrade pip
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

If PowerShell blocks activation, run this once in the same terminal window:

```powershell
Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass
.\.venv\Scripts\Activate.ps1
```

The setup script detects the installed Python version automatically, including Python 3.14. If the `py` launcher is unavailable, use `python -m venv .venv` provided `python --version` reports Python 3.11 or later. The batch launcher uses the virtual environment's Python directly, so you do not need to activate it before running the application.

## 4. Configure and start

Copy `.env.example` to `.env` if you want to customise the settings. The defaults work for local development.

Start the application:

```powershell
.\.venv\Scripts\python.exe -m streamlit run app.py
```

Streamlit will open a browser tab, usually at `http://localhost:8501`.

## 5. Native desktop migration (phase 1)

The separate Tkinter desktop entry point is `desktop_app.py`. After installing the project dependencies, run it with:

```powershell
.\setup_desktop_windows.bat
.\.venv\Scripts\python.exe .\desktop_app.py
```

The desktop environment uses `requirements-desktop.txt` and does not install Streamlit. Phase 1 includes existing-account sign-in, temporary-password changes, class and subject maintenance, and Platform Super Administrator school-profile editing. Other workflows are being migrated in later phases; use `run_windows.bat` for the existing full Streamlit application in the meantime. Do not treat the phase-1 desktop UI as a feature-complete replacement or distribute it as the final standalone release.

## 6. Build and install a Windows test copy

After running `setup_windows.bat`, run `build_windows.bat`. It builds a Windows installer at `dist\EduSphere-Setup.exe`. Copy that installer to the Windows computer where you want to test, then double-click it; it installs EduSphere for the current user, adds a Start Menu shortcut, and starts the app in a browser. The installer does not require administrator access.

The installed app stores its database, uploads, and backups in `%LOCALAPPDATA%\EduSphere`, separate from the installed program. This test installer is unsigned, so Windows may show a SmartScreen warning. It requires Windows x64; build it on Windows with the project's supported Python version.

## 7. First-time setup

1. On the sign-in screen, create the **Platform Super Administrator** account. Choose a strong password and keep it private.
2. Open **Register a school** and enter the institution details, including its registration number, P.O. Box and UNEB centre number. Upload its badge/logo if available.
3. Create the first Headteacher account. This account administers that school.
4. Sign in as Headteacher.
5. Create classes, subjects and an academic year under **Academic setup**.
6. Create staff accounts under **People & access** and assign classes/subjects.
7. Add students, configure fee items and school requirements.
8. Record a test fee payment and confirm the receipt and student balance before entering live financial data.

The first-time platform administrator is created inside the app. There is no hardcoded production password.

## 8. Roles included

- Platform Super Administrator
- Headteacher
- Deputy Headteacher
- Director of Studies
- Bursar
- Teacher
- Class Teacher
- Parent / Guardian

The Super Administrator manages the platform. The Headteacher manages one school. The Headteacher and Bursar are the only school staff roles with finance access; Teachers, Class Teachers, the Deputy Headteacher and Director of Studies do not see school finance totals. Parents can still see the fee account for their linked children. The Bursar dashboard and navigation focus on payment collection and balances rather than academic reporting. The Deputy Headteacher and Director of Studies can collect school requirements. School records are tagged by `school_id`; parent-child access is linked through `parent_students`.

## 9. Key workflows

### Student imports and account maintenance
School administrators and class staff can import a CSV with **Surname** in column 1 and **Given Names** in column 2, after selecting the destination class in the import panel. Imported records are saved immediately with generated admission numbers. Bulk edits and individual profile edits first require a class and then a stream belonging to that class; only matching records are displayed. A Headteacher can permanently delete a student; deletion also removes that student's marks, class teacher comments, fee transactions, attendance, parent links, requirement receipts and passport photo.

Attach or replace each learner's JPEG/PNG passport photo from **Students → Edit student information**. Saved photos are included in that learner's generated report-card PDFs.

The Platform Super Administrator can edit registered-school details and replace its badge under **Schools & Billing**. The Headteacher can update staff or parent accounts and reset their passwords under **Staff & Parents**. A reset password must be changed the next time that user signs in.

### Uganda curriculum subject planning
**Academics → Classes & streams** lets school academic leaders add, edit and delete classes. A class with streams, students or other linked records cannot be deleted. **Academics → Subjects & teachers** includes a stage-based subject planning reference for primary, lower secondary and upper secondary; school academic leaders can edit subjects or permanently delete them after confirming that all linked assignments, marks, marksheets, correction requests, student subject selections and class-teacher comments will be removed. **Academics → Student subjects** lets school academic leaders assign each active student the class subjects they take, including lower-secondary compulsory/elective groupings and upper-secondary principal, General Paper and subsidiary groupings. Marks entry and reports use those assignments; existing students without explicit assignments retain the legacy behavior until configured. Changing a student's class clears their previous subject selections. Verify current subject and assessment requirements with NCDC/UNEB before use.

### Student requirements
Create classes and term settings first. In **Student requirements**, the Headteacher, Deputy Headteacher and Director of Studies can define and collect class-specific items such as brooms, toilet paper, ruled paper rims and duplicating paper rims. When recording a receipt, select the academic year, term, class and stream; the stream filters the student list. A Headteacher can edit or permanently delete saved requirements. Deleting a requirement also removes its receipt records. The parent portal displays each child's status.

### Fees
The Headteacher defines fee items for a class, term and student category, then issues class charges. Saved fee items can be edited or deleted; those changes affect future charge issuance and do not rewrite charges already posted to student accounts. The Bursar opens **Fees** directly on the payment collection workflow, selects a class, stream and student, then records cash, mobile money, bank, cheque or other payments. Account lookup follows the same class/stream/student filter. Each payment produces a unique receipt reference and a school-branded PDF. Reversals preserve the original transaction and write an audit event.

### Marks
The Headteacher/DOS configures BOT, Midterm and EOT weights. The weights must total 100%. Teachers and Class Teachers can save draft mark sheets and submit them. Submitted and confirmed sheets remain read-only for teachers; Headteacher, Deputy Headteacher and DOS can edit them, and a confirmed sheet remains confirmed after a leadership change. Class Teachers can review confirmed assessment scores for their assigned class/subject and save individual performance comments. Those comments appear on the learner's report card. Teacher dashboards show assigned-subject performance, draft sheets, submitted sheets awaiting review and staff notices, without school finance figures. Marks show an automatic grade and descriptor based on the class level: PLE D1–F9 for Primary 4–7, UCE achievement levels A–E for Lower Secondary, and UACE individual-paper D1–F9 for Upper Secondary. Headteachers, Deputy Headteachers and Directors of Studies can edit each school's grade thresholds and descriptors under **Academics → Grading scales**. Other class levels use the configurable General A–E scale. The current marksheet model does not capture UACE paper pairs, so it does not calculate final UACE subject grades or university points.

### Project assessment, AOI, schemes and attendance
Project assessment and AOI provide class marksheets with one student per row and score columns labelled with their sub-competency or AOI and maximum. Teachers enter scores, review the class entries and confirm before saving; the server also rejects scores outside the configured maximum. Project score entries appear as notifications on school leadership dashboards and in Project Assessment. AOI entry is limited to subjects assigned to the teacher for the selected class.

The six bundled Senior 1–6 curriculum workbooks are loaded into the curriculum database at startup. Teachers can generate a scheme from the curriculum topics, edit the preview, save a draft or submit it for approval, and export the edited scheme to PDF. Attendance shows the class register when the assigned teacher and subject are selected; tick **Present** for each learner and leave it unchecked for absent, then save the register.

Successful record additions, edits, deletions and academic/finance actions display **“Changes have been saved.”** next to the relevant action. Academic, fee, report and family-portal tabs retain the selected tab after a save instead of returning to the first tab.

A midterm progress report uses confirmed Midterm scores and can be generated without BOT or EOT marks. Individual reports and class-wide bulk PDFs are available; bulk reports contain a separate portrait page for every selected student. Reports and receipts include the school badge and profile details. Lower-secondary reports show EOT achievement and an average-score class position; verify school ranking rules before using it as an official position. Upper-secondary reports show individual-paper grades. UACE points are not calculated because the marksheet does not capture paper pairs. An end-of-term final mark for non-secondary reports is calculated only when all weighted components are available; missing marks are not silently converted to zero.

### Parents
Create a Parent account under People & access, then link it to the child. Parents can see linked children's fee balances, payment history, requirements and attendance. They can download reports from the Reports navigation.

### Platform billing
The Super Administrator can create subscription plans, assign subscriptions to schools, activate/suspend a school and record platform subscription payments. Platform billing is separate from each school's parental fee collection.

## 10. Database

- Default database: `school.db` in the project root.
- ORM: SQLAlchemy 2.x.
- `DATABASE_URL` can be supplied as an environment variable or, on Streamlit, as an app secret. The environment variable takes precedence.
- Initial table creation, including configurable grading scales, class teacher comments and student subject selections, is performed by `init_db()` on app startup. Startup also adds the P.O. Box and UNEB centre-number columns to existing school databases.
- An Alembic baseline is included for future schema migration workflows.

SQLite is suitable for single-computer development/testing. For simultaneous use by many staff over a network, migrate to PostgreSQL and deploy behind an appropriate application server. Do not expose a local SQLite file over a shared network drive.

### Streamlit Community Cloud

Do not use the default SQLite database for a deployed school system. The app checkout is not durable storage, and a SQLite file created there may be unavailable or lost when the app restarts. Use a managed PostgreSQL database for hosted deployments:

1. Create a PostgreSQL database with a provider such as Neon or Supabase.
2. In Streamlit Community Cloud, open the app's **Settings → Secrets** and add the provider's connection URL:

   ```toml
   DATABASE_URL = "postgresql+psycopg://USER:PASSWORD@HOST:5432/DATABASE?sslmode=require"
   ```

   Replace the placeholders with the provider's values. Keep the URL in Streamlit Secrets; do not commit it to `.env`, source code, or GitHub. URL-encode special characters in the username or password.
3. Reboot the app. The PostgreSQL user must be allowed to create and alter tables.

The SQLite backup button only supports SQLite databases. For PostgreSQL, use the database provider's backup and restore features. Uploaded logos, student photos, and generated local backups also use the app filesystem; use durable object storage before relying on them in a hosted deployment.

## 11. Run automated tests

```powershell
python -m pytest -q
```

The included tests cover password hashing, grading frameworks and custom scales, teacher mark-sheet locking with academic-leader overrides, school-profile authorization and upgrades, student subject assignments, assigned Class Teacher comments, fee balance arithmetic, fee/requirement maintenance, student bulk updates and permanent deletion, CSV imports, student photos and multi-page report PDFs.

## 12. Backups

The app uses SQLite's online backup API for a consistent database snapshot. The helper is in `school_app/backup.py`. Backups are stored under `backups/`. For now, copy important backups to a separate secure drive. Test restoration on a separate copy before relying on a backup.

## 13. Important limitations before production use

- The current build is a local prototype. Streamlit's built-in session handling and SQLite are not a substitute for a production identity and deployment architecture.
- User roles are currently single-role accounts. Multi-role staff accounts, granular permission policies and a separate homeroom-class assignment model need a further implementation pass.
- Full-profile student CSV import (the current CSV workflow imports names), parent invitations, SMS/email sending, timetables, discipline case management and comprehensive school calendars are not yet implemented.
- Report-card layouts are an implementation based on the supplied examples; schools should verify official report wording, grading and ranking rules before using the PDFs as certified records.
- Subscription records and payments are implemented, but formal platform invoices, automated renewals, payment-gateway reconciliation and automated expiry enforcement require further work.
- A full production rollout needs stronger session-expiry handling, CSRF/abuse controls, HTTPS hosting, centralised logging, tested restore procedures, role-permission reviews, privacy notices and a security review.

See `docs/ROADMAP.md` for the next recommended work.
