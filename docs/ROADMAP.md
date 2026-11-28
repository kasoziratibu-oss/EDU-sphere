# Development roadmap

## Implemented in this first build
- SQLAlchemy data model for multi-school records.
- First-run Super Administrator setup and school registration.
- Password hashing, login, logout and temporary password change.
- Role-aware navigation for platform admin, school staff and parents.
- Student registration, student register search/filter/export and status changes.
- Staff/parent account creation and parent-child linking.
- Classes, streams, subjects, teacher assignments, academic years and terms.
- Configurable BOT / Midterm / EOT weights and A–E grade function.
- Draft marks, submission, confirmation/locking and correction request approval.
- Term fee items, charge issuance, fee payments, receipts, credits/waivers and reversals.
- Student requirements definitions, item collection and parent view.
- Daily attendance register.
- Midterm and end-of-term PDF report generation.
- Announcements, audit trail and platform subscription plans/records/payments.
- SQLite online-backup utility and automated core tests.

## Recommended next implementation milestones
1. Add granular permission records and multiple roles per staff member. Add an explicit homeroom/class-teacher assignment model.
2. Add full student profile edit, promotion history, transfers, bulk Excel import, parent invitation and secure password reset.
3. Add mark import from a controlled Excel template, per-subject teacher remarks, missing-mark summaries, term totals, rank/tie handling and custom grade bands per class.
4. Add invoices and payment allocations as immutable ledger entries, opening balances, refunds/chargebacks, cash-up reconciliation and formal receipt number sequences.
5. Add report templates with school logo, configured columns, signatures, attendance totals, subject remarks, headteacher comments and report archival.
6. Add requirement checklist PDF, item inventory reconciliation and exemption approvals.
7. Add timetable conflict detection, academic calendar and school event reminders.
8. Add staff workload, class teacher homeroom reporting, discipline/welfare access controls and parent communication history.
9. Add platform invoices, subscription renewals, grace periods, student limits, plan entitlements and payment reconciliation.
10. Add PostgreSQL deployment configuration, migrations from existing SQLite data, automated backups, restore tests, rate limiting, session expiry, secure file handling and security review.
11. Add integration tests for cross-school isolation and role enforcement; expand to end-to-end tests for each role.
