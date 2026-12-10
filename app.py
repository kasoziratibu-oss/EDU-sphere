from datetime import date, datetime, timedelta
from decimal import Decimal
from pathlib import Path
import re
import json
import pandas as pd
import plotly.express as px
import streamlit as st
from sqlalchemy import select, func, desc

from school_app.config import APP_NAME, CURRENCY, ROLES, STAFF_ROLES, ROOT_DIR, UPLOAD_DIR, BACKUP_DIR
from school_app.database import init_db, get_session, engine
from school_app.models import (
    School, User, Student, ClassRoom, Stream, Subject, AcademicYear, Term,
    TeachingAssignment, StudentSubject, ParentStudent, AssessmentWeight, MarkSheet, Mark,
    ClassTeacherComment, MarkCorrectionRequest, FeeStructure, FeeCharge, FeeCredit, FeePayment,
    Requirement, RequirementSubmission, Attendance, Announcement, AuditLog,
    SubscriptionPlan, Subscription, PlatformPayment,
    StudentProject, ProjectCompetencyScore, ProjectEvidence,
    CurriculumTopic, SchemeOfWork, SchemeRow, SchemeVersion, SchemeApproval,
    AOIAssessment,
)
from school_app.security import hash_password, can_access_school
from school_app.services.auth import (
    has_super_admin, authenticate, create_super_admin, register_school,
    create_user, update_school_user, reset_school_user_password, change_password,
    update_school_profile,
)
from school_app.services.school_logos import save_school_logo, school_logo_path
from school_app.services.students import (
    list_students, create_student, import_students_by_name, link_parent,
    parse_student_names_csv, update_student, update_students, delete_student,
)
from school_app.services.student_photos import save_student_photo, student_photo_path
from school_app.curriculum import UGANDA_SUBJECT_GUIDE
from school_app.services.finance import (
    set_fee_line, update_fee_line, delete_fee_line, issue_class_charges,
    student_balance, record_payment, record_credit, reverse_payment,
)
from school_app.services.academics import (
    ASSESSMENTS, GRADE_FRAMEWORKS, grade, get_grading_scale,
    resolve_grading_framework, save_grading_scale, save_weights, get_weights, save_marksheet,
    submit_marksheet, confirm_marksheet, request_mark_correction,
    review_correction, final_subject_mark, save_class_teacher_comments,
    set_student_subjects,
)
from school_app.services.operations import (
    add_class, update_class, delete_class, add_stream, add_subject,
    update_subject, delete_subject, add_academic_year, set_active_term,
    assign_teacher, create_requirement, update_requirement, delete_requirement,
    record_requirement, save_attendance, save_attendance_register, create_announcement,
)
from school_app.reporting import (
    receipt_pdf, report_card_pdf, report_cards_pdf, dataframe_excel_bytes,
    project_progress_card_pdf, project_marksheet_pdf,
    scheme_work_excel, scheme_work_docx, scheme_work_pdf,
)
from school_app.services.projects import (
    PROJECT_SUBCOMPETENCIES, COMPETENCY_NAMES, COMPETENCY_MAXIMA,
    active_competencies, _indicator_labels, get_or_create_project,
    save_project_scores, save_project_score_matrix, project_totals, save_project_evidence,
)
from school_app.services.schemes import (
    generate_scheme, import_curriculum_workbook, load_school_scheme_banks,
    save_scheme_of_work,
)
from school_app.services.aoi import (
    save_aoi_assessment, save_aoi_assessment_matrix, upload_aoi_evidence,
)
from school_app.backup import create_sqlite_backup

st.set_page_config(page_title=APP_NAME, page_icon="🎓", layout="wide", initial_sidebar_state="expanded")
init_db()
session = get_session()

# ------------------------------- visual system -------------------------------
st.markdown("""
<style>
.stApp { background: #f6f7fb; }
[data-testid="stSidebar"] { background: #fff; }
.st-key-sidebar-navigation button {
    justify-content: flex-start;
    text-align: left;
    min-height: 40px;
    border-radius: 9px;
    font-weight: 500;
}
.st-key-sidebar-navigation button[kind="tertiary"]:hover {
    background: #f1f3f9;
    color: #30364a;
}
.st-key-sidebar-navigation button[kind="primary"] {
    background: #4f46e5;
    border-color: #4f46e5;
    color: #fff;
}
.st-key-sidebar-navigation button[kind="primary"]:hover {
    background: #4338ca;
    border-color: #4338ca;
    color: #fff;
}
.hero {
    padding: 22px 26px;
    border: 1px solid #e8eaf1;
    border-radius: 16px;
    color: #202536;
    background: #fff;
    box-shadow: 0 3px 12px rgba(28, 36, 58, .04);
    margin-bottom: 18px;
}
.hero h1 { color: #202536 !important; margin: 0; font-size: 27px; }
.hero p { color: #6f7688; margin: 6px 0 0; }
.metric-card {
    background: #fff;
    border: 1px solid #e8eaf1;
    border-radius: 14px;
    padding: 17px 18px;
    min-height: 116px;
    box-shadow: 0 3px 12px rgba(28, 36, 58, .035);
}
.metric-label { color: #6f7688; font-size: 12px; font-weight: 700; letter-spacing: .04em; text-transform: uppercase; }
.metric-value { color: #202536; font-size: 25px; font-weight: 750; margin-top: 8px; }
.metric-foot { color: #858b9a; font-size: 12px; margin-top: 3px; }
.section-head { display: flex; align-items: center; gap: 10px; margin: 22px 0 10px; color: #30364a; font-size: 17px; font-weight: 700; }
.pill { display: inline-block; padding: 4px 10px; border-radius: 99px; background: #eef0ff; color: #4f46e5; font-size: 11px; font-weight: 700; }
div[data-testid="stForm"] { background: #fff; border: 1px solid #e8eaf1; border-radius: 14px; padding: 16px 18px; }
.login-wrap { max-width: 680px; margin: 28px auto; background: #fff; padding: 28px; border-radius: 18px; border: 1px solid #e8eaf1; box-shadow: 0 12px 40px rgba(28, 36, 58, .08); }
.small-muted { color: #737b8d; font-size: 12px; }
</style>
""", unsafe_allow_html=True)


def money(value):
    return f"UGX {float(value or 0):,.0f}"


def hero(title, subtitle, icon="🎓"):
    st.markdown(f'<div class="hero"><h1>{icon} &nbsp;{title}</h1><p>{subtitle}</p></div>', unsafe_allow_html=True)


def metric(label, value, foot="", icon=""):
    st.markdown(f'''<div class="metric-card"><div class="metric-label">{icon} {label}</div>
    <div class="metric-value">{value}</div><div class="metric-foot">{foot}</div></div>''', unsafe_allow_html=True)


def section(label):
    st.markdown(f'<div class="section-head">{label}</div>', unsafe_allow_html=True)


def school_user():
    u = st.session_state.get("user")
    if not u or not u.get("school_id"):
        return None
    return session.get(School, u["school_id"])


def school_rows(model, school_id, order_by=None):
    q = select(model).where(model.school_id == school_id)
    if order_by is not None:
        q = q.order_by(order_by)
    return list(session.scalars(q).all())


def options(items, label_fn=lambda x: x.name):
    return {label_fn(x): x.id for x in items}


def set_active_page(page_name):
    st.session_state["active_page"] = page_name


def class_options(school_id):
    return options(school_rows(ClassRoom, school_id, ClassRoom.name))


def year_term_options(school_id):
    years = school_rows(AcademicYear, school_id, AcademicYear.name)
    terms = school_rows(Term, school_id, Term.number)
    year_map = options(years, lambda x: x.name)
    term_map = options(terms, lambda x: f"{x.name} ({next((y.name for y in years if y.id == x.year_id), 'Year')})")
    return year_map, term_map


def selected_class_id(school_id, label="Class"):
    cm = class_options(school_id)
    if not cm:
        st.warning("Create at least one class in Academics before continuing.")
        return None
    chosen = st.selectbox(label, list(cm.keys()), key=f"{label}_{school_id}")
    return cm[chosen]


def select_class_stream_students(classes, streams, students, key_prefix, active_only=False):
    if not classes:
        st.info("Create at least one class before selecting a student.")
        return None, []
    class_map = {classroom.name: classroom for classroom in classes}
    class_label = st.selectbox("Class", list(class_map), key=f"{key_prefix}_class")
    classroom = class_map[class_label]
    stream_map = {"All streams": None, "Unassigned / no stream": -1}
    stream_map.update({
        stream.name: stream.id for stream in streams if stream.class_id == classroom.id
    })
    stream_label = st.selectbox("Stream", list(stream_map), key=f"{key_prefix}_stream")
    selected_stream = stream_map[stream_label]
    matching = [
        student for student in students
        if student.class_id == classroom.id
        and (not active_only or student.status == "Active")
        and (
            selected_stream is None
            or (selected_stream == -1 and student.stream_id is None)
            or student.stream_id == selected_stream
        )
    ]
    return classroom, matching


def audit_event(user, action, entity, entity_id=None, details=None):
    session.add(AuditLog(school_id=user.get("school_id"), user_id=user["id"], action=action,
                         entity=entity, entity_id=str(entity_id) if entity_id else None, details=details))
    session.commit()


def changes_saved(details=None):
    message = "Changes have been saved."
    if details:
        message = f"{message} {details}"
    st.success(message)


def login_screen():
    st.markdown('<div class="login-wrap">', unsafe_allow_html=True)
    st.markdown(f"# 🎓 {APP_NAME}")
    st.caption("A connected workspace for school leadership, teachers, bursars and families.")
    if not has_super_admin(session):
        with st.expander("First-time platform setup — create the Super Administrator", expanded=True):
            with st.form("first_super_admin"):
                full_name = st.text_input("Full name")
                username = st.text_input("Username")
                email = st.text_input("Email (optional)")
                password = st.text_input("Password", type="password")
                confirm = st.text_input("Confirm password", type="password")
                submitted = st.form_submit_button("Create platform administrator", type="primary")
            if submitted:
                try:
                    if password != confirm: raise ValueError("Passwords do not match.")
                    create_super_admin(session, full_name, username, email, password)
                    changes_saved("Platform administrator was created. Sign in below.")
                except Exception as exc: st.error(str(exc))
    tab_login, tab_register = st.tabs(
        ["Sign in", "Register a school"],
        key="login_tabs",
        on_change="rerun",
    )
    with tab_login:
        with st.form("login_form"):
            username = st.text_input("Username", key="login_username")
            password = st.text_input("Password", type="password", key="login_password")
            submit = st.form_submit_button("Sign in securely", type="primary", width="stretch")
        if submit:
            user = authenticate(session, username, password)
            if user:
                st.session_state.user = user
                st.rerun()
            else:
                st.error("Sign-in failed. Check your username, password and school account status.")
    with tab_register:
        st.write("Register your institution and create its first Headteacher account.")
        with st.form("school_register_form"):
            c1, c2 = st.columns(2)
            with c1:
                school_name = st.text_input("Official school name *")
                reg_no = st.text_input("School registration number")
                po_box = st.text_input("P.O. Box")
                school_type = st.selectbox("School type", ["Private", "Government", "Community", "Other"])
                levels = st.multiselect("Education levels", ["Nursery", "Primary", "Lower Secondary", "Upper Secondary"], default=["Primary", "Lower Secondary"])
                district = st.text_input("District")
            with c2:
                uneb_center_number = st.text_input("UNEB centre number")
                phone = st.text_input("School telephone")
                email = st.text_input("Official email")
                address = st.text_input("Physical address")
                region = st.selectbox("Region", ["Central", "Eastern", "Northern", "Western", "Other"])
                logo = st.file_uploader("School logo (optional)", type=["png", "jpg", "jpeg"])
            st.markdown("**First Headteacher / School Administrator**")
            a, b = st.columns(2)
            with a:
                head_name = st.text_input("Headteacher full name *")
                head_username = st.text_input("Headteacher username *")
            with b:
                head_email = st.text_input("Headteacher email")
                head_phone = st.text_input("Headteacher phone")
            p1, p2 = st.columns(2)
            with p1: head_password = st.text_input("Create password *", type="password")
            with p2: head_confirm = st.text_input("Confirm password *", type="password")
            register = st.form_submit_button("Register school", type="primary", width="stretch")
        if register:
            saved_logo = None
            try:
                if not school_name.strip() or not head_name.strip() or not head_username.strip():
                    raise ValueError("Complete all required fields marked with *.")
                if head_password != head_confirm: raise ValueError("Passwords do not match.")
                logo_path = None
                if logo:
                    logo_path, saved_logo = save_school_logo(logo.getvalue())
                school, head = register_school(session,
                    {"name": school_name.strip(), "registration_number": reg_no or None,
                     "po_box": po_box or None, "uneb_center_number": uneb_center_number or None,
                     "school_type": school_type, "education_levels": ", ".join(levels),
                     "district": district or None, "region": region, "phone": phone or None,
                     "email": email or None, "address": address or None, "logo_path": logo_path},
                    {"full_name": head_name, "username": head_username, "email": head_email,
                     "phone": head_phone, "password": head_password})
                changes_saved(f"{school.name} was registered. Sign in using username: {head.username}")
            except Exception as exc:
                if saved_logo and saved_logo.exists():
                    saved_logo.unlink()
                st.error(str(exc))
    st.markdown('<p class="small-muted">Local-first • UGX accounting • Role-based access • Multi-school ready</p></div>', unsafe_allow_html=True)


def render_dashboard(user, school):
    role = user["role"]
    if role == "Platform Super Administrator":
        render_platform_dashboard(user)
        return

    sid = school.id
    hero(
        f"Welcome, {user['full_name'].split()[0]}",
        f"{school.name}  •  {role}  •  {date.today().strftime('%A, %d %B %Y')}",
        "🏫",
    )

    if role in {"Teacher", "Class Teacher"}:
        assignments = [
            item for item in school_rows(TeachingAssignment, sid)
            if item.teacher_id == user["id"]
        ]
        pairs = {(item.class_id, item.subject_id) for item in assignments}
        class_ids = {class_id for class_id, _ in pairs}
        active_students = list(session.scalars(select(Student).where(
            Student.school_id == sid,
            Student.class_id.in_(class_ids) if class_ids else Student.id == -1,
            Student.status == "Active",
        )).all())
        sheets = [
            sheet for sheet in school_rows(MarkSheet, sid)
            if (sheet.class_id, sheet.subject_id) in pairs
        ]
        draft_count = sum(sheet.status == "Draft" for sheet in sheets)
        submitted_count = sum(sheet.status == "Submitted" for sheet in sheets)
        mark_rows = session.execute(
            select(MarkSheet.class_id, MarkSheet.subject_id, Mark.score)
            .join(Mark, Mark.sheet_id == MarkSheet.id)
            .where(
                MarkSheet.school_id == sid,
                MarkSheet.status == "Confirmed",
                Mark.score.is_not(None),
            )
        ).all()
        averages = {}
        for class_id, subject_id, score in mark_rows:
            if (class_id, subject_id) in pairs:
                averages.setdefault((class_id, subject_id), []).append(float(score))
        class_map = {item.id: item.name for item in school_rows(ClassRoom, sid)}
        subject_map = {item.id: item.name for item in school_rows(Subject, sid)}
        today_absent = 0
        if class_ids:
            today_absent = session.scalar(
                select(func.count(Attendance.id))
                .join(Student, Attendance.student_id == Student.id)
                .where(
                    Attendance.school_id == sid,
                    Attendance.attendance_date == date.today(),
                    Attendance.status == "Absent",
                    Student.class_id.in_(class_ids),
                )
            ) or 0

        with st.container(horizontal=True):
            st.metric("Assigned class/subjects", len(pairs), border=True)
            st.metric("Active students", len(active_students), border=True)
            st.metric("Draft mark sheets", draft_count, border=True)
            st.metric("Submitted for review", submitted_count, border=True)
        if draft_count:
            st.warning(f"{draft_count} mark sheet(s) still need to be submitted.")
        if submitted_count:
            st.info(f"{submitted_count} submitted mark sheet(s) are awaiting academic review.")
        st.caption(f"Absent today in your assigned classes: {today_absent}")

        section("Subject performance")
        if averages:
            rows = [{
                "Class": class_map.get(class_id, "Unknown class"),
                "Subject": subject_map.get(subject_id, "Unknown subject"),
                "Confirmed average / 100": round(sum(scores) / len(scores), 1),
                "Confirmed marks": len(scores),
            } for (class_id, subject_id), scores in sorted(averages.items())]
            st.dataframe(pd.DataFrame(rows), hide_index=True)
        else:
            st.info("Confirmed subject results will appear here after academic review.")

        section("Administration notices")
        notices = session.scalars(select(Announcement).where(
            Announcement.school_id == sid,
            Announcement.active.is_(True),
            Announcement.audience.in_(["All", "Teachers"]),
        ).order_by(desc(Announcement.created_at)).limit(5)).all()
        if notices:
            for notice in notices:
                with st.container(border=True):
                    st.markdown(f"**{notice.title}**")
                    st.write(notice.body)
                    st.caption(notice.created_at.strftime("%d %b %Y, %H:%M"))
        else:
            st.info("No current notices for staff.")
        return

    if role == "Bursar":
        charges = float(session.scalar(select(func.coalesce(func.sum(FeeCharge.amount), 0)).where(
            FeeCharge.school_id == sid
        )) or 0)
        paid = float(session.scalar(select(func.coalesce(func.sum(FeePayment.amount), 0)).where(
            FeePayment.school_id == sid,
            FeePayment.is_reversed.is_(False),
        )) or 0)
        active_students = session.scalar(select(func.count(Student.id)).where(
            Student.school_id == sid, Student.status == "Active"
        )) or 0
        today_payments = float(session.scalar(select(func.coalesce(func.sum(FeePayment.amount), 0)).where(
            FeePayment.school_id == sid,
            FeePayment.is_reversed.is_(False),
            func.date(FeePayment.created_at) == date.today().isoformat(),
        )) or 0)
        with st.container(horizontal=True):
            st.metric("Fees collected", money(paid), border=True)
            st.metric("Outstanding charges", money(max(charges - paid, 0)), border=True)
            st.metric("Collected today", money(today_payments), border=True)
            st.metric("Active students", active_students, border=True)
        section("Recent payments")
        payments = session.scalars(select(FeePayment).where(
            FeePayment.school_id == sid,
            FeePayment.is_reversed.is_(False),
        ).order_by(desc(FeePayment.created_at)).limit(12)).all()
        if payments:
            st.dataframe(pd.DataFrame([{
                "Receipt": payment.receipt_no,
                "Student": session.get(Student, payment.student_id).full_name,
                "Date": payment.created_at.strftime("%d %b %Y"),
                "Method": payment.method,
                "Amount": money(payment.amount),
            } for payment in payments]), hide_index=True)
        else:
            st.info("No payments have been recorded.")
        section("School notices")
        notices = session.scalars(select(Announcement).where(
            Announcement.school_id == sid,
            Announcement.active.is_(True),
            Announcement.audience.in_(["All", "Teachers"]),
        ).order_by(desc(Announcement.created_at)).limit(4)).all()
        for notice in notices:
            with st.container(border=True):
                st.markdown(f"**{notice.title}**")
                st.write(notice.body)
        return

    students = session.scalar(select(func.count(Student.id)).where(
        Student.school_id == sid, Student.status == "Active"
    )) or 0
    staff = session.scalar(select(func.count(User.id)).where(
        User.school_id == sid,
        User.role.in_(list(STAFF_ROLES)),
        User.is_active.is_(True),
    )) or 0
    parents = session.scalar(select(func.count(User.id)).where(
        User.school_id == sid, User.role == "Parent", User.is_active.is_(True)
    )) or 0
    awaiting = session.scalar(select(func.count(MarkSheet.id)).where(
        MarkSheet.school_id == sid, MarkSheet.status == "Submitted"
    )) or 0
    pending_req = session.scalar(select(func.count(RequirementSubmission.id)).where(
        RequirementSubmission.school_id == sid,
        RequirementSubmission.status != "Received",
    )) or 0
    today_absent = session.scalar(select(func.count(Attendance.id)).where(
        Attendance.school_id == sid,
        Attendance.attendance_date == date.today(),
        Attendance.status == "Absent",
    )) or 0

    if role == "Headteacher":
        charges = float(session.scalar(select(func.coalesce(func.sum(FeeCharge.amount), 0)).where(
            FeeCharge.school_id == sid
        )) or 0)
        paid = float(session.scalar(select(func.coalesce(func.sum(FeePayment.amount), 0)).where(
            FeePayment.school_id == sid,
            FeePayment.is_reversed.is_(False),
        )) or 0)
        c1, c2, c3, c4 = st.columns(4)
        with c1: metric("Active students", f"{students:,}", "Current enrolment", "👨‍🎓")
        with c2: metric("Active staff", f"{staff:,}", "Teaching and administration", "🧑‍🏫")
        with c3: metric("Parent accounts", f"{parents:,}", "Linked family access", "👪")
        with c4: metric("Fees collected", money(paid), f"Charges recorded: {money(charges)}", "💳")
        left, right = st.columns([1.35, 1])
        with left:
            section("Fee collection overview")
            df = pd.DataFrame({
                "Category": ["Collected", "Outstanding"],
                "Amount (UGX)": [paid, max(charges - paid, 0)],
            })
            fig = px.bar(
                df, x="Category", y="Amount (UGX)", color="Category", text_auto=".2s",
                color_discrete_sequence=["#1d759e", "#e5a34c"],
            )
            fig.update_layout(
                height=280, margin=dict(l=5, r=5, t=15, b=5), showlegend=False,
                plot_bgcolor="rgba(0,0,0,0)", paper_bgcolor="rgba(0,0,0,0)",
            )
            st.plotly_chart(fig, width="stretch")
    else:
        with st.container(horizontal=True):
            st.metric("Active students", students, border=True)
            st.metric("Active staff", staff, border=True)
            st.metric("Submitted marks", awaiting, border=True)
            st.metric("Incomplete requirements", pending_req, border=True)
        st.caption(f"Absent today: {today_absent}")

    if role == "Headteacher":
        with right:
            section("Quick school pulse")
            st.markdown(f"<div class='metric-card'><div class='metric-label'>Mark sheets awaiting review</div><div class='metric-value'>{awaiting}</div><div class='metric-foot'>Submitted for academic review</div></div>", unsafe_allow_html=True)
            st.write("")
            st.markdown(f"<div class='metric-card'><div class='metric-label'>Requirement records incomplete</div><div class='metric-value'>{pending_req}</div><div class='metric-foot'>Pending or partially received submissions</div></div>", unsafe_allow_html=True)
            st.write("")
            st.markdown(f"<div class='metric-card'><div class='metric-label'>Absent today</div><div class='metric-value'>{today_absent}</div><div class='metric-foot'>Attendance recorded for today</div></div>", unsafe_allow_html=True)

    if role in {"Headteacher", "Deputy Headteacher", "Director of Studies"}:
        recent_project_scores = list(session.scalars(select(AuditLog).where(
            AuditLog.school_id == sid,
            AuditLog.action == "PROJECT_SCORE_MATRIX_SAVED",
        ).order_by(desc(AuditLog.created_at)).limit(5)).all())
        if recent_project_scores:
            section("Project assessment notifications")
            for entry in recent_project_scores:
                assessor = session.get(User, entry.user_id) if entry.user_id else None
                with st.container(border=True):
                    st.write(entry.details or "Project competency scores were entered.")
                    st.caption(
                        f"Entered by {assessor.full_name if assessor else 'staff'} · "
                        f"{entry.created_at.strftime('%d %b %Y, %H:%M')}"
                    )

    section("Latest school announcements")
    notices = session.scalars(select(Announcement).where(
        Announcement.school_id == sid,
        Announcement.active.is_(True),
    ).order_by(desc(Announcement.created_at)).limit(4)).all()
    if notices:
        for notice in notices:
            with st.container(border=True):
                st.markdown(f"**{notice.title}**  <span class='pill'>{notice.audience}</span>", unsafe_allow_html=True)
                st.write(notice.body)
                st.caption(notice.created_at.strftime("%d %b %Y, %H:%M"))
    else:
        st.info("No announcements have been published yet.")


def render_platform_dashboard(user):
    schools = list(session.scalars(select(School).order_by(School.name)).all())
    active = sum(1 for s in schools if s.status == "Active")
    students = session.scalar(select(func.count(Student.id))) or 0
    staff = session.scalar(select(func.count(User.id)).where(User.role.in_(list(STAFF_ROLES)))) or 0
    parents = session.scalar(select(func.count(User.id)).where(User.role == "Parent")) or 0
    revenue = float(session.scalar(select(func.coalesce(func.sum(PlatformPayment.amount),0))) or 0)
    hero("Platform command centre", "Global oversight across every registered school", "🌐")
    cols=st.columns(5)
    for col, label, val in zip(cols,["Schools","Active schools","Students","Staff accounts","Platform revenue"],[len(schools),active,students,staff,money(revenue)]):
        with col: metric(label, f"{val:,}" if isinstance(val,int) else val, "Platform-wide", "✦")
    section("🏫 School network")
    if schools:
        df=pd.DataFrame([{"School":s.name,"District":s.district or "—","Status":s.status,"Type":s.school_type,"Registered":s.created_at.strftime('%d %b %Y')} for s in schools])
        st.dataframe(df,width="stretch",hide_index=True)
    else: st.info("No schools have registered yet. Use Schools & Billing to add the first institution.")


def render_students(user, school):
    sid=school.id; role=user["role"]
    hero("Student records", "A single, searchable student register with academic and family context", "👨‍🎓")
    classes=school_rows(ClassRoom,sid,ClassRoom.name)
    if role=="Class Teacher":
        assigned_class_ids={
            assignment.class_id for assignment in school_rows(TeachingAssignment,sid)
            if assignment.teacher_id==user["id"]
        }
        classes=[classroom for classroom in classes if classroom.id in assigned_class_ids]
    cm=options(classes)
    streams=school_rows(Stream,sid,Stream.name)
    can_edit = role in {"Headteacher","Deputy Headteacher","Class Teacher"}
    if can_edit:
        with st.expander("＋ Register a new student", expanded=False):
            single_tab, import_tab = st.tabs(
                ["Add one student", "Import names from CSV"],
                key=f"student_entry_tabs_{sid}_{user['id']}",
                on_change="rerun",
            )
            with single_tab:
                class_label=st.selectbox(
                    "Class",
                    ["Unassigned"]+list(cm.keys()),
                    key="new_student_class",
                )
                stream_opts={
                    stream.name:stream.id for stream in streams
                    if class_label!="Unassigned" and stream.class_id==cm.get(class_label)
                }
                stream_label=st.selectbox(
                    "Stream",["None"]+list(stream_opts),
                    key=f"new_student_stream_{cm.get(class_label, 'unassigned')}",
                )
                with st.form("new_student"):
                    c1,c2,c3=st.columns(3)
                    with c1: adm=st.text_input("Admission number *"); name=st.text_input("Full name *")
                    with c2: gender=st.selectbox("Gender",["Female","Male","Other"]); dob=st.date_input("Date of birth",value=date(2000,1,1))
                    with c3: boarding=st.selectbox("Student category",["Day","Boarding"])
                    c4,c5=st.columns(2)
                    with c4: prev=st.text_input("Previous school"); address=st.text_input("Home address")
                    with c5: emergency=st.text_input("Emergency contact"); adm_date=st.date_input("Admission date",value=date.today())
                    save=st.form_submit_button("Save student record",type="primary")
                if save:
                    try:
                        if not adm.strip() or not name.strip(): raise ValueError("Admission number and student name are required.")
                        create_student(session,sid,{"admission_no":adm.strip(),"full_name":name.strip(),"gender":gender,
                            "date_of_birth":dob,"admission_date":adm_date,"class_id":cm.get(class_label),
                            "stream_id":stream_opts.get(stream_label),"boarding_status":boarding,
                            "previous_school":prev or None,"address":address or None,"emergency_contact":emergency or None},user["id"])
                        changes_saved("Student record was added.")
                    except Exception as exc: st.error(str(exc))
            with import_tab:
                st.caption("CSV columns: surname first, given names second. Every imported student is assigned to the class selected here.")
                if not cm:
                    st.info("Create a class before importing students.")
                else:
                    st.download_button(
                        "Download CSV template",
                        "Surname,Given Names\nDoe,Jane\n",
                        "student_import_template.csv",
                        "text/csv",
                    )
                    with st.form("student_name_import_form"):
                        import_class=st.selectbox("Class for these students",list(cm))
                        upload=st.file_uploader(
                            "Student names CSV",
                            type=["csv"],
                            max_upload_size=10,
                            key="student_names_csv",
                        )
                        import_names=st.form_submit_button("Import students",type="primary")
                    if import_names:
                        try:
                            if upload is None:
                                raise ValueError("Choose a CSV file to import.")
                            names=parse_student_names_csv(upload.getvalue())
                            imported=import_students_by_name(
                                session,sid,names,cm[import_class],user["id"]
                            )
                            st.session_state["last_imported_student_ids"]=[s.id for s in imported]
                            st.session_state["student_search"]=""
                            st.session_state["student_class_filter"]="All"
                            st.session_state["student_status_filter"]="Active"
                            changes_saved(f"Imported {len(imported)} students into {import_class}.")
                        except Exception as exc:
                            st.error(str(exc))
    c1,c2,c3=st.columns([1.4,1,1])
    with c1: search=st.text_input("Search name or admission number",key="student_search")
    with c2:
        filt=st.selectbox("Filter class",["All"]+[x.name for x in classes],key="student_class_filter")
    with c3: status=st.selectbox("Student status",["Active","Inactive","Graduated","Transferred","All"],key="student_status_filter")
    class_id=next((x.id for x in classes if x.name==filt),None)
    records=list_students(session,sid,class_id,status,search)
    if role=="Class Teacher":
        allowed_class_ids=set(cm.values())
        records=[student for student in records if student.class_id in allowed_class_ids]
    data=[]
    for s in records:
        cl=session.get(ClassRoom,s.class_id) if s.class_id else None
        stream=session.get(Stream,s.stream_id) if s.stream_id else None
        data.append({"Admission No.":s.admission_no,"Student":s.full_name,"Gender":s.gender or "—","Class":cl.name if cl else "—","Stream":stream.name if stream else "—","Category":s.boarding_status,"Status":s.status})
    section(f"📚 Student register · {len(records)} records")
    st.dataframe(pd.DataFrame(data),width="stretch",hide_index=True)
    if data:
        st.download_button("⬇ Download student register (Excel)",dataframe_excel_bytes(pd.DataFrame(data),"Students"),"student_register.xlsx","application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
    if can_edit:
        with st.expander("Bulk edit visible student records"):
            st.caption("Choose a class and one of its streams first. Only the matching records are displayed and editable.")
            if not cm:
                st.info("Create a class before editing student records.")
            else:
                bulk_classes={"Unassigned":None}
                bulk_classes.update(cm)
                bulk_class_label=st.selectbox(
                    "Class to edit",
                    ["Choose a class"]+list(bulk_classes),
                    key="bulk_student_class",
                )
                if bulk_class_label!="Choose a class":
                    bulk_class_id=bulk_classes[bulk_class_label]
                    class_streams=[stream for stream in streams if stream.class_id==bulk_class_id]
                    stream_labels={"No stream":None}
                    stream_labels.update({stream.name:stream.id for stream in class_streams})
                    bulk_stream_label=st.selectbox(
                        "Stream to edit",["Choose a stream"]+list(stream_labels),
                        key=f"bulk_student_stream_{bulk_class_id}",
                    )
                    bulk_status=st.selectbox(
                        "Student status to include",
                        ["Active","Inactive","Graduated","Transferred","All"],
                        key=f"bulk_student_status_{bulk_class_id}",
                    )
                    if bulk_stream_label!="Choose a stream":
                        bulk_records=list_students(session,sid,bulk_class_id,bulk_status,"")
                        bulk_records=[
                            student for student in bulk_records
                            if student.class_id==bulk_class_id
                            and student.stream_id==stream_labels[bulk_stream_label]
                        ]
                        if not bulk_records:
                            st.info("No student records match the selected class and stream.")
                        else:
                            current_stream_label=bulk_stream_label
                            bulk_rows=[]
                            for student in bulk_records:
                                bulk_rows.append({
                                    "Admission No.":student.admission_no,
                                    "Full name":student.full_name,
                                    "Gender":student.gender or "Not set",
                                    "Date of birth":student.date_of_birth,
                                    "Admission date":student.admission_date,
                                    "Class":bulk_class_label,
                                    "Stream":current_stream_label,
                                    "Category":student.boarding_status,
                                    "Status":student.status,
                                    "Previous school":student.previous_school or "",
                                    "Address":student.address or "",
                                    "Emergency contact":student.emergency_contact or "",
                                })
                            edited_students=st.data_editor(
                                pd.DataFrame(bulk_rows),
                                hide_index=True,
                                num_rows="fixed",
                                key=f"bulk_student_edit_{sid}_{bulk_class_id}_{stream_labels[bulk_stream_label]}_{hash(tuple(student.id for student in bulk_records))}",
                                disabled=["Admission No.","Class"],
                                column_config={
                                    "Gender":st.column_config.SelectboxColumn("Gender",options=["Not set","Female","Male","Other"]),
                                    "Date of birth":st.column_config.DateColumn("Date of birth",format="YYYY-MM-DD"),
                                    "Admission date":st.column_config.DateColumn("Admission date",format="YYYY-MM-DD"),
                                    "Stream":st.column_config.SelectboxColumn("Stream",options=list(stream_labels),required=True),
                                    "Category":st.column_config.SelectboxColumn("Category",options=["Day","Boarding"],required=True),
                                    "Status":st.column_config.SelectboxColumn("Status",options=["Active","Inactive","Graduated","Transferred"],required=True),
                                },
                            )
                            if st.button("Save matching student changes",key="save_bulk_students"):
                                try:
                                    updates=[]
                                    for student_index,row in edited_students.iterrows():
                                        birth_date=row["Date of birth"]
                                        admission_date=row["Admission date"]
                                        if pd.isna(birth_date):
                                            birth_date=None
                                        elif isinstance(birth_date,pd.Timestamp):
                                            birth_date=birth_date.date()
                                        if pd.isna(admission_date):
                                            admission_date=bulk_records[student_index].admission_date or date.today()
                                        elif isinstance(admission_date,pd.Timestamp):
                                            admission_date=admission_date.date()
                                        updates.append((bulk_records[student_index].id,{
                                            "admission_no":row["Admission No."],
                                            "full_name":row["Full name"],
                                            "gender":None if row["Gender"]=="Not set" else row["Gender"],
                                            "date_of_birth":birth_date,
                                            "admission_date":admission_date,
                                            "class_id":bulk_class_id,
                                            "stream_id":stream_labels[row["Stream"]],
                                            "boarding_status":row["Category"],
                                            "status":row["Status"],
                                            "previous_school":row["Previous school"] or None,
                                            "address":row["Address"] or None,
                                            "emergency_contact":row["Emergency contact"] or None,
                                        }))
                                    update_students(session,sid,updates,user["id"])
                                    changes_saved(f"{len(updates)} student record(s) were updated.")
                                except Exception as exc:
                                    st.error(str(exc))
        with st.expander("Edit student information"):
            st.caption("Select a class and stream before choosing a student; the lookup will show only matching records.")
            if cm:
                lookup_classes={"Unassigned":None}
                lookup_classes.update(cm)
                edit_lookup_class=st.selectbox(
                    "Class to search",
                    ["Choose a class"]+list(lookup_classes),
                    key="edit_lookup_class",
                )
                if edit_lookup_class!="Choose a class":
                    edit_lookup_class_id=lookup_classes[edit_lookup_class]
                    lookup_streams=[stream for stream in streams if stream.class_id==edit_lookup_class_id]
                    lookup_stream_labels={"No stream":None}
                    lookup_stream_labels.update({stream.name:stream.id for stream in lookup_streams})
                    edit_lookup_stream=st.selectbox(
                        "Stream to search",list(lookup_stream_labels),
                        key=f"edit_lookup_stream_{edit_lookup_class_id}",
                    )
                    matching_students=list_students(session,sid,edit_lookup_class_id,"All","")
                    matching_students=[
                        student for student in matching_students
                        if student.class_id==edit_lookup_class_id
                        and student.stream_id==lookup_stream_labels[edit_lookup_stream]
                    ]
                    if matching_students:
                        student_labels={
                            f"{student.admission_no} — {student.full_name}":student.id
                            for student in matching_students
                        }
                        chosen=st.selectbox(
                            "Student record",list(student_labels),key="edit_student_choice"
                        )
                        target=session.get(Student,student_labels[chosen])
                        edit_class_labels=["Unassigned"]+list(cm)
                        current_class=next(
                            (label for label,classroom_id in cm.items() if classroom_id==target.class_id),
                            "Unassigned",
                        )
                        edit_class=st.selectbox(
                            "New class",edit_class_labels,
                            index=edit_class_labels.index(current_class),
                            key=f"edit_student_class_{target.id}",
                        )
                        new_class_id=cm.get(edit_class)
                        destination_streams=(
                            [stream for stream in streams if stream.class_id==new_class_id]
                            if new_class_id else []
                        )
                        destination_stream_labels={"No stream":None}
                        destination_stream_labels.update({
                            stream.name:stream.id for stream in destination_streams
                        })
                        current_stream=next(
                            (
                                label for label,stream_id in destination_stream_labels.items()
                                if stream_id==target.stream_id
                            ),
                            "No stream",
                        )
                        edit_stream=st.selectbox(
                            "New stream",list(destination_stream_labels),
                            index=list(destination_stream_labels).index(current_stream),
                            key=f"edit_student_stream_{target.id}_{new_class_id}",
                        )
                        with st.form(f"edit_student_{target.id}"):
                            admission_no=st.text_input("Admission number *",value=target.admission_no)
                            full_name=st.text_input("Full name *",value=target.full_name)
                            gender_options=["Female","Male","Other"]
                            gender_value=st.selectbox("Gender",gender_options,index=gender_options.index(target.gender) if target.gender in gender_options else 0)
                            c1,c2=st.columns(2)
                            with c1:
                                birth_date=st.date_input("Date of birth",value=target.date_of_birth or date(2000,1,1))
                                boarding_status=st.selectbox("Student category",["Day","Boarding"],index=0 if target.boarding_status=="Day" else 1)
                                previous_school=st.text_input("Previous school",value=target.previous_school or "")
                            with c2:
                                admission_date=st.date_input("Admission date",value=target.admission_date or date.today())
                                address=st.text_input("Home address",value=target.address or "")
                                emergency_contact=st.text_input("Emergency contact",value=target.emergency_contact or "")
                            save_student=st.form_submit_button("Save student information")
                        if save_student:
                            try:
                                update_student(session,sid,target.id,{
                                    "admission_no":admission_no,"full_name":full_name,"gender":gender_value,"date_of_birth":birth_date,
                                    "admission_date":admission_date,"class_id":new_class_id,
                                    "stream_id":destination_stream_labels[edit_stream],"boarding_status":boarding_status,
                                    "previous_school":previous_school or None,"address":address or None,
                                    "emergency_contact":emergency_contact or None,
                                },user["id"])
                                changes_saved("Student information was updated.")
                            except Exception as exc:
                                st.error(str(exc))
                        st.markdown("**Passport photo**")
                        try:
                            existing_photo=student_photo_path(target)
                            if existing_photo:
                                st.image(existing_photo,width=180,alt=f"Passport photo for {target.full_name}")
                        except (ValueError,FileNotFoundError) as exc:
                            st.error(str(exc))
                        photo_upload=st.file_uploader(
                            "Upload or replace passport photo",
                            type=["jpg","jpeg","png"],
                            max_upload_size=10,
                            key=f"passport_photo_{target.id}",
                        )
                        if st.button(
                            "Save passport photo",
                            key=f"save_passport_photo_{target.id}",
                            disabled=photo_upload is None,
                        ):
                            try:
                                save_student_photo(session,sid,target.id,photo_upload.getvalue(),user["id"])
                                changes_saved("Passport photo was saved.")
                            except Exception as exc:
                                st.error(str(exc))
                    else:
                        st.info("No student records match the selected class and stream.")
            else:
                st.info("Create a class before editing student records.")
        if role=="Headteacher" and records:
            with st.expander("Permanently delete a student"):
                st.warning("This permanently removes the student, marks, class teacher comments, correction requests, parent links, requirement submissions, attendance, charges, credits and payments.")
                delete_map={f"{student.admission_no} — {student.full_name}":student.id for student in records}
                with st.form("permanent_student_delete"):
                    selected_student=st.selectbox("Student record to delete",list(delete_map))
                    confirm_delete=st.checkbox("I understand this deletion cannot be undone.")
                    delete_button=st.form_submit_button("Permanently delete student",disabled=not confirm_delete)
                if delete_button:
                    try:
                        result=delete_student(session,sid,delete_map[selected_student],user["id"])
                        if result["photo_cleanup_error"]:
                            st.warning(
                                "The student record was deleted, but the passport photo file could not be removed: "
                                f"{result['photo_cleanup_error']}"
                            )
                        changes_saved(f"Student permanently deleted with {result['dependent_records']} related records.")
                    except Exception as exc:
                        st.error(str(exc))
    # Parent account linking
    if role == "Headteacher" and records:
        with st.expander("Link a parent account to a student"):
            parents=school_rows(User,sid,User.full_name); parents=[p for p in parents if p.role=="Parent"]
            if not parents: st.info("Create a Parent account in Staff & Parents first.")
            else:
                smap={f"{s.admission_no} — {s.full_name}":s.id for s in records}
                pmap={f"{p.full_name} ({p.username})":p.id for p in parents}
                with st.form("link_parent_form"):
                    pp=st.selectbox("Parent account",list(pmap)); ch=st.selectbox("Child",list(smap)); rel=st.selectbox("Relationship",["Mother","Father","Guardian","Other"])
                    go=st.form_submit_button("Link parent and child")
                if go:
                    try:
                        link_parent(session,sid,pmap[pp],smap[ch],rel)
                        changes_saved("Parent was linked to the student.")
                    except Exception as exc: st.error(str(exc))


def render_staff(user, school):
    sid=school.id
    hero("People & access", "Create school accounts and connect parents to their children", "🧑‍🏫")
    if user["role"]=="Headteacher":
        with st.expander("＋ Create a staff or parent account",expanded=True):
            with st.form("new_user_form"):
                c1,c2=st.columns(2)
                with c1: full=st.text_input("Full name *"); uname=st.text_input("Username *"); email=st.text_input("Email")
                with c2: phone=st.text_input("Phone"); role=st.selectbox("Role",sorted(STAFF_ROLES)+["Parent"]); temp_pw=st.text_input("Temporary password *",type="password")
                st.caption("The user will be asked to change the temporary password after signing in.")
                create=st.form_submit_button("Create account",type="primary")
            if create:
                try:
                    create_user(session,sid,{"full_name":full,"username":uname,"email":email,"phone":phone,"role":role,"password":temp_pw},user["id"])
                    changes_saved(f"Account created for {full}. Username: {uname}")
                except Exception as exc: st.error(str(exc))
        parents=[p for p in school_rows(User,sid,User.full_name) if p.role=="Parent"]
        students=school_rows(Student,sid,Student.full_name)
        if parents and students:
            with st.expander("Link parent account to child"):
                pmap={f"{p.full_name} ({p.username})":p.id for p in parents}; smap={f"{s.admission_no} — {s.full_name}":s.id for s in students}
                with st.form("parent_link_staff"):
                    p=st.selectbox("Parent",list(pmap)); child=st.selectbox("Student",list(smap)); relationship=st.selectbox("Relationship",["Mother","Father","Guardian","Other"]); ok=st.form_submit_button("Link")
                if ok:
                    try:
                        link_parent(session,sid,pmap[p],smap[child],relationship)
                        changes_saved("Parent-child link was saved.")
                    except Exception as exc: st.error(str(exc))
    staff=school_rows(User,sid,User.full_name)
    table=pd.DataFrame([{"Name":u.full_name,"Username":u.username,"Email":u.email or "—","Role":u.role,"Phone":u.phone or "—","Status":"Active" if u.is_active else "Inactive"} for u in staff])
    section("👥 School accounts")
    st.dataframe(table,width="stretch",hide_index=True)
    if user["role"]=="Headteacher" and staff:
        with st.expander("Edit an account's contact information"):
            user_map={f"{account.full_name} — {account.username}":account.id for account in staff}
            selected=st.selectbox("Account to edit",list(user_map),key="edit_school_user_choice")
            target=session.get(User,user_map[selected])
            with st.form(f"edit_school_user_{target.id}"):
                full_name=st.text_input("Full name *",value=target.full_name)
                username=st.text_input("Username *",value=target.username)
                email=st.text_input("Email",value=target.email or "")
                phone=st.text_input("Phone",value=target.phone or "")
                save=st.form_submit_button("Save account information")
            if save:
                try:
                    update_school_user(session,sid,target.id,{
                        "full_name":full_name,"username":username,"email":email,"phone":phone,
                    },user["id"])
                    changes_saved("Account information was updated.")
                except Exception as exc:
                    st.error(str(exc))
        with st.expander("Reset an account password"):
            user_map={f"{account.full_name} — {account.username}":account.id for account in staff}
            with st.form("reset_school_user_password"):
                selected=st.selectbox("Account",list(user_map),key="password_reset_user")
                temporary_password=st.text_input("Temporary password (8+ characters)",type="password")
                confirm_password=st.text_input("Confirm temporary password",type="password")
                reset=st.form_submit_button("Reset password")
            if reset:
                try:
                    if temporary_password!=confirm_password:
                        raise ValueError("Passwords do not match.")
                    reset_school_user_password(session,sid,user_map[selected],temporary_password,user["id"])
                    changes_saved("Password reset; the user must change it at their next sign-in.")
                except Exception as exc:
                    st.error(str(exc))
        with st.expander("Activate or deactivate an account"):
            umap={f"{u.full_name} — {u.username}":u.id for u in staff}
            with st.form("user_status"):
                choice=st.selectbox("Account",list(umap)); action=st.selectbox("Action",["Deactivate","Activate"]); ok=st.form_submit_button("Apply")
            if ok:
                target=session.get(User,umap[choice]); target.is_active=(action=="Activate"); audit_event(user,"USER_STATUS_CHANGED","User",target.id,action); changes_saved("Account status was updated.")


def render_academics(user, school):
    sid=school.id; role=user["role"]
    hero("Academic setup", "Configure the school year, class structure, subjects, teaching assignments and assessment weights", "📚")
    t1,t2,t3,t4,t5,t6=st.tabs(
        [
            "Classes & streams","Subjects & teachers","Academic calendar",
            "Assessment weights","Grading scales","Student subjects",
        ],
        key=f"academics_tabs_{sid}_{user['id']}",
        on_change="rerun",
    )
    with t1:
        if role in {"Headteacher","Deputy Headteacher","Director of Studies"}:
            with st.form("add_class_form"):
                a,b=st.columns(2)
                with a: cname=st.text_input("Class name",placeholder="e.g. S.4 / P.7",key=f"add_class_name_{sid}")
                with b: level=st.selectbox("Education level",["Nursery","Primary","Lower Secondary","Upper Secondary","Other"],key=f"add_class_level_{sid}")
                ok=st.form_submit_button("Add class",key=f"add_class_submit_{sid}")
            if ok:
                try:
                    add_class(session,sid,cname,level)
                    changes_saved("Class was added.")
                except Exception as exc: st.error(str(exc))
            classes=school_rows(ClassRoom,sid,ClassRoom.name)
            if classes:
                class_map=options(classes)
                with st.expander("Edit or delete a class"):
                    selected_class_label=st.selectbox(
                        "Class to manage",list(class_map),key=f"class_to_manage_{sid}",
                    )
                    selected_class=session.get(ClassRoom,class_map[selected_class_label])
                    with st.form(f"edit_class_form_{selected_class.id}"):
                        updated_class_name=st.text_input(
                            "Class name",value=selected_class.name,
                        )
                        updated_class_level=st.text_input(
                            "Education level",value=selected_class.level or "",
                        )
                        save_class=st.form_submit_button("Save class changes")
                    if save_class:
                        try:
                            update_class(
                                session,sid,selected_class.id,updated_class_name,
                                updated_class_level,user["id"],
                            )
                            changes_saved("Class details were updated.")
                        except Exception as exc: st.error(str(exc))
                    st.warning(
                        "A class can only be deleted when it has no streams, students, "
                        "marksheets, fee structures, requirements or other linked records."
                    )
                    with st.form(f"delete_class_form_{selected_class.id}"):
                        confirm_class_delete=st.checkbox(
                            f"I confirm deleting {selected_class.name}.",
                            key=f"confirm_class_delete_{selected_class.id}",
                        )
                        delete_class_submit=st.form_submit_button(
                            "Delete class",
                            disabled=not confirm_class_delete,
                        )
                    if delete_class_submit:
                        try:
                            deleted_class_name=delete_class(
                                session,sid,selected_class.id,user["id"],
                            )
                            changes_saved(f"Class {deleted_class_name} was deleted.")
                        except Exception as exc: st.error(str(exc))
            if classes:
                cm=options(classes)
                with st.form("add_stream_form"):
                    cc=st.selectbox("Class for new stream",list(cm)); sn=st.text_input("Stream name",placeholder="e.g. East / A / Blue")
                    add=st.form_submit_button("Add stream")
                if add:
                    try:
                        add_stream(session,sid,cm[cc],sn)
                        changes_saved("Stream was added.")
                    except Exception as exc: st.error(str(exc))
        classes=school_rows(ClassRoom,sid,ClassRoom.name); streams=school_rows(Stream,sid,Stream.name)
        st.dataframe(pd.DataFrame([{"Class":c.name,"Level":c.level or "—","Streams":", ".join(x.name for x in streams if x.class_id==c.id)} for c in classes]),width="stretch",hide_index=True)
    with t2:
        stage=st.selectbox("Uganda curriculum stage",list(UGANDA_SUBJECT_GUIDE),key="curriculum_stage")
        stage_guide=UGANDA_SUBJECT_GUIDE[stage]
        st.caption(f"{stage_guide['focus']} Planning reference based on the provided curriculum notes; confirm current requirements with NCDC/UNEB.")
        if stage_guide.get("examples"):
            st.caption("Combination examples: " + "; ".join(stage_guide["examples"]))
        suggestions=[]
        for group_name, subject_names in stage_guide["groups"].items():
            with st.expander(group_name):
                st.write(", ".join(subject_names))
            suggestions.extend(subject_names)
        if role in {"Headteacher","Deputy Headteacher","Director of Studies"}:
            with st.form("subject_form"):
                a,b=st.columns(2)
                with a:
                    suggested=st.selectbox("Suggested subject",["Custom subject"]+suggestions)
                    sname=st.text_input(
                        "Subject name",
                        disabled=suggested!="Custom subject",
                        key=f"add_subject_name_{sid}",
                    )
                    if suggested!="Custom subject":
                        sname=suggested
                with b: scode=st.text_input("Subject code",placeholder="e.g. PHY",key=f"add_subject_code_{sid}")
                ok=st.form_submit_button("Add subject",key=f"add_subject_submit_{sid}")
            if ok:
                try:
                    add_subject(session,sid,sname,scode)
                    changes_saved("Subject was added.")
                except Exception as exc: st.error(str(exc))
        subjects=school_rows(Subject,sid,Subject.name)
        if role in {"Headteacher","Deputy Headteacher","Director of Studies"} and subjects:
            subject_map={f"{subject.name} ({subject.code})":subject.id for subject in subjects}
            with st.expander("Edit or delete a subject"):
                selected_subject_label=st.selectbox(
                    "Subject to manage",list(subject_map),key=f"subject_to_manage_{sid}",
                )
                selected_subject=session.get(Subject,subject_map[selected_subject_label])
                with st.form(f"edit_subject_form_{selected_subject.id}"):
                    updated_subject_name=st.text_input(
                        "Subject name",value=selected_subject.name,
                        key=f"edit_subject_name_{sid}",
                    )
                    updated_subject_code=st.text_input(
                        "Subject code",value=selected_subject.code,
                        key=f"edit_subject_code_{sid}",
                    )
                    save_subject=st.form_submit_button(
                        "Save subject changes",key=f"edit_subject_submit_{sid}",
                    )
                if save_subject:
                    try:
                        update_subject(
                            session,sid,selected_subject.id,updated_subject_name,
                            updated_subject_code,user["id"],
                        )
                        changes_saved("Subject details were updated.")
                    except Exception as exc: st.error(str(exc))
                st.warning(
                    "Deleting a subject permanently removes its teaching assignments, "
                    "student subject selections, marks, marksheets, correction requests "
                    "and class teacher comments."
                )
                with st.form(f"delete_subject_form_{selected_subject.id}"):
                    confirm_subject_delete=st.checkbox(
                        f"I understand all records linked to {selected_subject.name} will be deleted.",
                        key=f"confirm_subject_delete_{selected_subject.id}",
                    )
                    delete_subject_submit=st.form_submit_button(
                        "Delete subject and all related records",
                        disabled=not confirm_subject_delete,
                    )
                if delete_subject_submit:
                    try:
                        subject_name_to_delete=selected_subject.name
                        removed=delete_subject(
                            session,sid,selected_subject.id,user["id"],
                        )
                        removed_count=sum(removed.values())
                        changes_saved(
                            f"Subject {subject_name_to_delete} and {removed_count} related records were permanently deleted."
                        )
                    except Exception as exc: st.error(str(exc))
        subjects=school_rows(Subject,sid,Subject.name)
        st.dataframe(pd.DataFrame([{"Code":s.code,"Subject":s.name,"Active":s.active} for s in subjects]),width="stretch",hide_index=True)
        teachers=[u for u in school_rows(User,sid,User.full_name) if u.role in {"Teacher","Class Teacher","Director of Studies","Deputy Headteacher","Headteacher"} and u.is_active]
        classes=school_rows(ClassRoom,sid,ClassRoom.name)
        if role in {"Headteacher","Deputy Headteacher","Director of Studies"} and teachers and classes and subjects:
            with st.expander("Assign teacher to a class and subject"):
                with st.form("teaching_assignment"):
                    c=st.selectbox("Class",[x.name for x in classes]); s=st.selectbox("Subject",[x.name for x in subjects]); t=st.selectbox("Teacher",[x.full_name for x in teachers]); ok=st.form_submit_button("Assign teacher")
                if ok:
                    try:
                        assign_teacher(session,sid,next(x.id for x in classes if x.name==c),next(x.id for x in subjects if x.name==s),next(x.id for x in teachers if x.full_name==t))
                        changes_saved("Teaching assignment was saved.")
                    except Exception as exc: st.error(str(exc))
        assigns=school_rows(TeachingAssignment,sid)
        if assigns:
            rows=[]
            for a in assigns:
                rows.append({"Class":session.get(ClassRoom,a.class_id).name,"Subject":session.get(Subject,a.subject_id).name,"Teacher":session.get(User,a.teacher_id).full_name})
            st.dataframe(pd.DataFrame(rows),width="stretch",hide_index=True)
    with t6:
        if role not in {"Headteacher","Deputy Headteacher","Director of Studies"}:
            st.info("Only school academic leaders can assign subjects to students.")
        else:
            classes=school_rows(ClassRoom,sid,ClassRoom.name)
            subjects=[subject for subject in school_rows(Subject,sid,Subject.name) if subject.active]
            if not classes or not subjects:
                st.info("Create classes and active subjects before assigning student subjects.")
            else:
                class_map={classroom.name:classroom for classroom in classes}
                selected_class_label=st.selectbox(
                    "Class for subject assignment",list(class_map),
                    key=f"subject_assignment_class_{sid}",
                )
                selected_class=class_map[selected_class_label]
                class_name_upper=selected_class.name.upper()
                class_number_match=re.search(r"\bS\.?\s*([1-6])\b",class_name_upper)
                class_number=int(class_number_match.group(1)) if class_number_match else None
                level=(selected_class.level or "").casefold()
                lower_level="lower" in level or ("upper" not in level and class_number is not None and class_number <= 4)
                upper_level="upper" in level or (not level and class_number is not None and class_number >= 5)
                if lower_level:
                    stage_options=["Lower Secondary S1-S2","Lower Secondary S3-S4"]
                    default_stage=1 if class_number is not None and class_number >= 3 else 0
                    stage=st.selectbox(
                        "Lower-secondary stage",stage_options,index=default_stage,
                        key=f"subject_assignment_stage_{sid}_{selected_class.id}",
                    )
                elif upper_level:
                    stage="Upper Secondary S5-S6"
                    st.caption("Upper-secondary assignments are grouped as principal subjects, General Paper and subsidiary subjects.")
                else:
                    stage=None
                    st.caption("Assign the subjects used by this class. Confirm curriculum requirements with NCDC/UNEB.")

                students=[student for student in school_rows(Student,sid,Student.full_name)
                          if student.class_id==selected_class.id and student.status=="Active"]
                if not students:
                    st.info("No active students are enrolled in this class.")
                else:
                    student_map={
                        f"{student.admission_no} — {student.full_name}":student
                        for student in students
                    }
                    student_label=st.selectbox(
                        "Student",list(student_map),
                        key=f"subject_assignment_student_{sid}_{selected_class.id}",
                    )
                    student=student_map[student_label]
                    saved_assignments=list(session.scalars(select(StudentSubject).where(
                        StudentSubject.school_id==sid,
                        StudentSubject.student_id==student.id,
                    )).all())
                    saved_by_category={}
                    for assignment in saved_assignments:
                        assigned_subject=session.get(Subject,assignment.subject_id)
                        if assigned_subject:
                            saved_by_category.setdefault(assignment.category,set()).add(assigned_subject.name)

                    available_names={subject.name for subject in subjects}
                    subject_by_name={subject.name:subject for subject in subjects}
                    group_specs=[]
                    used_names=set()
                    if stage in {"Lower Secondary S1-S2","Lower Secondary S3-S4"}:
                        curriculum_groups=UGANDA_SUBJECT_GUIDE[stage]["groups"]
                        compulsory=[name for name in curriculum_groups["Compulsory (as supplied)"] if name in available_names]
                        electives=[name for name in curriculum_groups["Elective choices"] if name in available_names]
                        group_specs=[
                            ("Compulsory subjects","Compulsory",compulsory),
                            ("Elective / optional subjects","Elective",electives),
                        ]
                        used_names.update(compulsory)
                        used_names.update(electives)
                    elif stage=="Upper Secondary S5-S6":
                        curriculum_groups=UGANDA_SUBJECT_GUIDE[stage]["groups"]
                        principal_names=[
                            name for group_name,names in curriculum_groups.items()
                            if group_name!="Common and subsidiary subjects"
                            for name in names if name in available_names
                        ]
                        common_names=[
                            name for name in curriculum_groups["Common and subsidiary subjects"]
                            if name in available_names
                        ]
                        general_paper=[name for name in common_names if "general paper" in name.casefold()]
                        subsidiary=[name for name in common_names if name not in general_paper]
                        group_specs=[
                            ("Principal subjects","Principal",principal_names),
                            ("General Paper","General Paper",general_paper),
                            ("Subsidiary subjects","Subsidiary",subsidiary),
                        ]
                        used_names.update(principal_names)
                        used_names.update(common_names)
                    else:
                        group_specs=[("Class subjects","Other",sorted(available_names))]
                        used_names.update(available_names)
                    other_names=sorted(available_names-used_names)
                    if other_names and stage is not None:
                        group_specs.append(("Other available subjects","Other",other_names))

                    with st.form(f"student_subject_form_{sid}_{selected_class.id}_{student.id}"):
                        selections={}
                        for index,(label,category,names) in enumerate(group_specs):
                            if not names:
                                continue
                            default_names=(
                                names if not saved_assignments and category=="Compulsory"
                                else sorted(saved_by_category.get(category,set()).intersection(names))
                            )
                            selections[(category,label)]=st.multiselect(
                                label,names,default=default_names,
                                key=f"student_subjects_{sid}_{student.id}_{index}",
                            )
                        if lower_level:
                            st.caption("Choose the compulsory subjects and the student's elective subjects. This is a planning aid; verify current subject rules with NCDC.")
                        save_subjects=st.form_submit_button("Save student subject assignments",type="primary")
                    if save_subjects:
                        try:
                            assigned={
                                subject_by_name[name].id:category
                                for (category,_),names in selections.items()
                                for name in names
                            }
                            set_student_subjects(
                                session,sid,student.id,assigned,user["id"],role,
                            )
                            changes_saved(f"Subject assignments were saved for {student.full_name}.")
                        except Exception as exc:
                            st.error(str(exc))
                    if saved_assignments:
                        saved_names=[
                            session.get(Subject,assignment.subject_id).name
                            for assignment in saved_assignments
                            if session.get(Subject,assignment.subject_id)
                        ]
                        st.caption("Currently assigned: " + ", ".join(sorted(saved_names)))
                    else:
                        st.caption("No explicit subject selection exists yet; legacy marks and reports remain available until assignments are saved.")
    with t3:
        if role in {"Headteacher","Deputy Headteacher","Director of Studies"}:
            with st.form("academic_year_form"):
                yname=st.text_input("Academic year",value=str(date.today().year)); a,b=st.columns(2)
                with a: ystart=st.date_input("Start date",value=date.today())
                with b: yend=st.date_input("End date",value=date.today()+timedelta(days=300))
                active=st.checkbox("Set as active academic year",value=True)
                ok=st.form_submit_button("Create academic year and default terms")
            if ok:
                try:
                    if yend<=ystart: raise ValueError("End date must be after start date.")
                    add_academic_year(session,sid,yname,ystart,yend,active)
                    changes_saved("Academic year and Terms 1–3 were created.")
                except Exception as exc: st.error(str(exc))
        years=school_rows(AcademicYear,sid,AcademicYear.name); terms=school_rows(Term,sid,Term.number)
        st.dataframe(pd.DataFrame([{"Academic year":y.name,"Start":y.start_date,"End":y.end_date,"Active":y.is_active} for y in years]),width="stretch",hide_index=True)
        if terms and role in {"Headteacher","Deputy Headteacher","Director of Studies"}:
            tmap={f"{next((y.name for y in years if y.id==t.year_id),'')} — {t.name}":t.id for t in terms}
            with st.form("active_term_form"):
                selected=st.selectbox("Set current term",list(tmap)); ok=st.form_submit_button("Set active term")
            if ok:
                set_active_term(session,sid,tmap[selected])
                changes_saved("Current term was updated.")
    with t4:
        classes=school_rows(ClassRoom,sid,ClassRoom.name); years=school_rows(AcademicYear,sid,AcademicYear.name); terms=school_rows(Term,sid,Term.number)
        if classes and years and terms and role in {"Headteacher","Deputy Headteacher","Director of Studies"}:
            with st.form("weights_form"):
                c=st.selectbox("Class",[x.name for x in classes])
                t=st.selectbox("Academic term",[x.name+" / "+next((a.name for a in years if a.id==x.year_id),"") for x in terms])
                chosen_term=next(x for x in terms if x.name+" / "+next((a.name for a in years if a.id==x.year_id),"")==t)
                chosen_year_id=chosen_term.year_id
                existing=get_weights(session,sid,chosen_year_id,chosen_term.id,next(x.id for x in classes if x.name==c))
                a,b,d=st.columns(3)
                with a: bot=st.number_input("BOT weight (%)",0.0,100.0,float(existing.bot_weight),step=1.0)
                with b: mid=st.number_input("Midterm weight (%)",0.0,100.0,float(existing.mid_weight),step=1.0)
                with d: eot=st.number_input("EOT weight (%)",0.0,100.0,float(existing.eot_weight),step=1.0)
                st.caption(f"Total weight: {bot+mid+eot:.1f}% — must equal 100%.")
                ok=st.form_submit_button("Save assessment weightings")
            if ok:
                try:
                    save_weights(session,sid,chosen_year_id,chosen_term.id,next(x.id for x in classes if x.name==c),bot,mid,eot)
                    changes_saved("Assessment weights were saved.")
                except Exception as exc: st.error(str(exc))
        else: st.info("Create classes, academic years and terms first.")
    with t5:
        framework=st.selectbox("Grading framework",GRADE_FRAMEWORKS,key="grading_framework")
        if framework=="UACE":
            st.caption("UACE marks use the supplied individual-paper D1–F9 percentage scale. Final subject grades and points require paper-pair calculations, which this marksheet model does not collect.")
        elif framework=="PLE":
            st.caption("PLE uses the supplied D1–F9 benchmarks for Primary 4–7.")
        elif framework=="UCE":
            st.caption("UCE uses the supplied competence-based A–E achievement levels.")
        if role in {"Headteacher","Deputy Headteacher","Director of Studies"}:
            current_scale=get_grading_scale(session,sid,framework)
            scale_df=pd.DataFrame([{
                "Grade":band["grade"],
                "Minimum mark (%)":band["min_score"],
                "Descriptor":band["descriptor"],
            } for band in current_scale])
            edited_scale=st.data_editor(
                scale_df,
                hide_index=True,
                num_rows="dynamic",
                key=f"grading_scale_editor_{sid}_{framework}",
                column_config={
                    "Grade":st.column_config.TextColumn("Grade",required=True,max_chars=20),
                    "Minimum mark (%)":st.column_config.NumberColumn("Minimum mark (%)",min_value=0,max_value=100,step=1,required=True),
                    "Descriptor":st.column_config.TextColumn("Descriptor",required=True,max_chars=180),
                },
            )
            st.caption("Thresholds are inclusive; each mark receives the grade with the highest minimum threshold it meets. Keep a 0% band so every mark has a grade.")
            if st.button("Save grading scale",key=f"save_grading_scale_{sid}_{framework}",type="primary"):
                try:
                    save_grading_scale(
                        session,sid,framework,
                        [{"grade":row["Grade"],"min_score":row["Minimum mark (%)"],"descriptor":row["Descriptor"]}
                         for _,row in edited_scale.iterrows()],
                        user["id"],
                    )
                    changes_saved(f"{framework} grading scale was saved.")
                except Exception as exc:
                    st.error(str(exc))
        else:
            st.dataframe(pd.DataFrame(get_grading_scale(session,sid,framework)),hide_index=True)


def render_fees(user, school):
    sid=school.id; role=user["role"]
    hero("Fees & accounts", "Termly tuition collection, student balances, receipts and bursar accountability", "💳")
    can_config=role=="Headteacher"; can_collect=role in {"Headteacher","Bursar"}
    years=school_rows(AcademicYear,sid,AcademicYear.name); terms=school_rows(Term,sid,Term.number); classes=school_rows(ClassRoom,sid,ClassRoom.name); streams=school_rows(Stream,sid,Stream.name); students=school_rows(Student,sid,Student.full_name)
    active_students_all=[student for student in students if student.status=="Active"]
    if not years or not terms or not classes:
        st.warning("Before configuring fees, create an academic year, terms and classes in Academics.")
        return
    if role=="Bursar":
        t3,t4,t1,t2=st.tabs(
            [
                "Collect payment","Balances & history","Fee structure","Issue charges",
            ],
            key=f"fees_tabs_{sid}_{user['id']}",
            on_change="rerun",
        )
    else:
        t1,t2,t3,t4=st.tabs(
            [
                "Fee structure","Issue charges","Collect payment","Balances & history",
            ],
            key=f"fees_tabs_{sid}_{user['id']}",
            on_change="rerun",
        )
    with t1:
        if can_config:
            with st.form("fee_line_form"):
                a,b,c=st.columns(3)
                with a: y=st.selectbox("Academic year",[v.name for v in years],key="fee_y"); term_label=st.selectbox("Term",[f"{v.name} — {next((z.name for z in years if z.id==v.year_id),'')}" for v in terms],key="fee_t")
                with b: cl=st.selectbox("Class",[v.name for v in classes],key="fee_c"); boarding=st.selectbox("Student category",["All","Day","Boarding"])
                with c: item=st.text_input("Fee item",placeholder="Tuition fees"); amount=st.number_input("Amount (UGX)",min_value=0.0,step=10000.0)
                add=st.form_submit_button("Add fee item",type="primary")
            if add:
                try:
                    selected_term=next(v for v in terms if f"{v.name} — {next((z.name for z in years if z.id==v.year_id),'')}"==term_label)
                    selected_year_id=next(v.id for v in years if v.name==y)
                    if selected_term.year_id != selected_year_id: raise ValueError("The selected term does not belong to the selected academic year.")
                    set_fee_line(session,sid,selected_year_id,selected_term.id,next(v.id for v in classes if v.name==cl),boarding,item,amount)
                    changes_saved("Fee item was added.")
                except Exception as exc: st.error(str(exc))
        lines=school_rows(FeeStructure,sid)
        st.dataframe(pd.DataFrame([{"Academic year":next((x.name for x in years if x.id==l.year_id),""),"Term":next((x.name for x in terms if x.id==l.term_id),""),"Class":next((x.name for x in classes if x.id==l.class_id),""),"Category":l.boarding_status,"Item":l.item_name,"Amount":money(l.amount)} for l in lines]),width="stretch",hide_index=True)
        if can_config and lines:
            with st.expander("Edit or delete a saved fee item"):
                st.caption("Changes apply to future charge issuance. Charges already issued to student accounts are unchanged.")
                line_labels={
                    f"#{line.id} · {line.item_name} · {next((year.name for year in years if year.id==line.year_id),'')} · {next((classroom.name for classroom in classes if classroom.id==line.class_id),'')}":line.id
                    for line in lines
                }
                selected_line_label=st.selectbox("Saved fee item",list(line_labels),key="fee_item_to_manage")
                target_line=next(line for line in lines if line.id==line_labels[selected_line_label])
                year_labels={year.id:year.name for year in years}
                term_labels={
                    term.id:f"{term.name} — {next((year.name for year in years if year.id==term.year_id),'')}"
                    for term in terms
                }
                class_labels={classroom.id:classroom.name for classroom in classes}
                with st.form(f"edit_fee_item_{target_line.id}"):
                    a,b=st.columns(2)
                    with a:
                        edit_year_label=st.selectbox("Academic year",list(year_labels.values()),index=list(year_labels).index(target_line.year_id))
                        edit_term_label=st.selectbox("Term",list(term_labels.values()),index=list(term_labels).index(target_line.term_id))
                        edit_class_label=st.selectbox("Class",list(class_labels.values()),index=list(class_labels).index(target_line.class_id))
                    with b:
                        edit_category=st.selectbox("Student category",["All","Day","Boarding"],index=["All","Day","Boarding"].index(target_line.boarding_status))
                        edit_item_name=st.text_input("Fee item",value=target_line.item_name)
                        edit_amount=st.number_input("Amount (UGX)",min_value=0.0,value=float(target_line.amount),step=10000.0)
                    save_fee_item=st.form_submit_button("Save fee item changes")
                if save_fee_item:
                    try:
                        chosen_year_id=next(year_id for year_id,label in year_labels.items() if label==edit_year_label)
                        chosen_term_id=next(term_id for term_id,label in term_labels.items() if label==edit_term_label)
                        chosen_class_id=next(class_id for class_id,label in class_labels.items() if label==edit_class_label)
                        update_fee_line(
                            session,sid,target_line.id,chosen_year_id,chosen_term_id,
                            chosen_class_id,edit_category,edit_item_name,edit_amount,user["id"],
                        )
                        changes_saved("Fee item was updated.")
                    except Exception as exc:
                        st.error(str(exc))
                with st.form(f"delete_fee_item_{target_line.id}"):
                    confirm_fee_delete=st.checkbox("I understand this permanently deletes the saved fee item.")
                    delete_fee_button=st.form_submit_button("Delete saved fee item",disabled=not confirm_fee_delete)
                if delete_fee_button:
                    try:
                        delete_fee_line(session,sid,target_line.id,user["id"])
                        changes_saved("Fee item was deleted. Existing student charges were retained.")
                    except Exception as exc:
                        st.error(str(exc))
    with t2:
        if not can_config: st.info("Only the Headteacher can set up and issue the official class fee charges.")
        else:
            with st.form("issue_fees_form"):
                y=st.selectbox("Academic year",[v.name for v in years],key="issue_y")
                tm=st.selectbox("Term",[f"{v.name} — {next((z.name for z in years if z.id==v.year_id),'')}" for v in terms],key="issue_tm")
                cl=st.selectbox("Class",[v.name for v in classes],key="issue_cl")
                ok=st.form_submit_button("Issue charges to active students",type="primary")
            if ok:
                try:
                    selected_term=next(v for v in terms if f"{v.name} — {next((z.name for z in years if z.id==v.year_id),'')}"==tm)
                    selected_year_id=next(v.id for v in years if v.name==y)
                    if selected_term.year_id != selected_year_id: raise ValueError("The selected term does not belong to the selected academic year.")
                    n=issue_class_charges(session,sid,selected_year_id,selected_term.id,next(v.id for v in classes if v.name==cl),user["id"])
                    changes_saved(f"Created {n} student fee charge lines. Existing charges were not duplicated.")
                except Exception as exc: st.error(str(exc))
    with t3:
        if can_collect:
            _, collection_students=select_class_stream_students(
                classes,streams,active_students_all,"fee_collect",active_only=True,
            )
            if collection_students:
                student_map={
                    f"{student.admission_no} — {student.full_name}":student
                    for student in collection_students
                }
                student_label=st.selectbox(
                    "Student",list(student_map),key="fee_collect_student",
                )
                with st.form("payment_form"):
                    a,b=st.columns(2)
                    with a:
                        year_label=st.selectbox("Academic year",[y.name for y in years],key="pay_year")
                    with b:
                        term_label=st.selectbox("Term",[f"{v.name} — {next((z.name for z in years if z.id==v.year_id),'')}" for v in terms],key="pay_term")
                    amount=st.number_input("Amount received (UGX)",min_value=0.0,step=5000.0)
                    method=st.selectbox("Payment method",["Cash","Mobile Money","Bank Deposit","Bank Transfer","Cheque","Other"])
                    reference=st.text_input("Transaction reference (optional)")
                    ok=st.form_submit_button("Record payment and generate receipt",type="primary")
                if ok:
                    try:
                        selected_term=next(v for v in terms if f"{v.name} — {next((z.name for z in years if z.id==v.year_id),'')}"==term_label)
                        selected_year_id=next(v.id for v in years if v.name==year_label)
                        if selected_term.year_id != selected_year_id: raise ValueError("The selected term does not belong to the selected academic year.")
                        student=student_map[student_label]
                        payment=record_payment(session,sid,student.id,selected_year_id,selected_term.id,amount,method,reference,user["id"])
                        bal=student_balance(session,sid,payment.student_id,payment.year_id,payment.term_id)["balance"]
                        pdf=receipt_pdf(school,student,payment,bal, next((v.name for v in years if v.id==payment.year_id), None), next((v.name for v in terms if v.id==payment.term_id), None))
                        st.session_state.last_receipt=(payment.receipt_no,pdf)
                        changes_saved(f"Payment recorded. Receipt {payment.receipt_no}. Remaining term balance: {money(bal)}")
                    except Exception as exc: st.error(str(exc))
            else:
                st.info("No active students match this class and stream.")
        else: st.info("Your account has view-only access to this financial module.")
        if st.session_state.get("last_receipt"):
            receipt_no,pdf=st.session_state.last_receipt
            st.download_button("⬇ Download latest receipt (PDF)",pdf,f"receipt_{receipt_no}.pdf","application/pdf")
    with t4:
        _, account_students=select_class_stream_students(
            classes,streams,active_students_all,"fee_balance",active_only=True,
        )
        if account_students:
            student_map={
                f"{student.admission_no} — {student.full_name}":student
                for student in account_students
            }
            chosen=st.selectbox("View student account",list(student_map),key="fee_balance_student")
            student=student_map[chosen]
            year_filter=st.selectbox("Balance academic year",["All years"]+[y.name for y in years],key="fee_bal_year")
            year_id=next((y.id for y in years if y.name==year_filter),None)
            bal=student_balance(session,sid,student.id,year_id)
            a,b,c,d=st.columns(4)
            with a: metric("Charges",money(bal["charges"]))
            with b: metric("Credits / waivers",money(bal["credits"]))
            with c: metric("Payments",money(bal["payments"]))
            with d: metric("Outstanding",money(bal["balance"]))
            payments=list(session.scalars(select(FeePayment).where(FeePayment.school_id==sid,FeePayment.student_id==student.id).order_by(desc(FeePayment.created_at))).all())
            st.dataframe(pd.DataFrame([{"Receipt":p.receipt_no,"Date":p.created_at.strftime('%d %b %Y'),"Term":next((t.name for t in terms if t.id==p.term_id),""),"Amount":money(p.amount),"Method":p.method,"Status":"Reversed" if p.is_reversed else "Valid"} for p in payments]),width="stretch",hide_index=True)
            charges=list(session.scalars(select(FeeCharge).where(FeeCharge.school_id==sid,FeeCharge.student_id==student.id).order_by(FeeCharge.created_at)).all())
            if charges:
                with st.expander("Charge details"): st.dataframe(pd.DataFrame([{"Description":x.description,"Amount":money(x.amount),"Term":next((t.name for t in terms if t.id==x.term_id),"")} for x in charges]),width="stretch",hide_index=True)
        else:
            st.info("No active students match this class and stream.")
        if can_config and active_students_all:
            with st.expander("Add approved discount / fee waiver"):
                smap={f"{s.admission_no} — {s.full_name}":s.id for s in active_students_all}
                with st.form("credit_form"):
                    stname=st.selectbox("Student",list(smap)); yy=st.selectbox("Academic year",[y.name for y in years],key="credit_y")
                    tt=st.selectbox("Term",[f"{v.name} — {next((z.name for z in years if z.id==v.year_id),'')}" for v in terms],key="credit_t")
                    credit_amount=st.number_input("Discount / waiver amount",min_value=0.0,step=5000.0); reason=st.text_input("Reason")
                    ok=st.form_submit_button("Approve credit")
                if ok:
                    try:
                        tid=next(v.id for v in terms if f"{v.name} — {next((z.name for z in years if z.id==v.year_id),'')}"==tt)
                        record_credit(session,sid,smap[stname],next(y.id for y in years if y.name==yy),tid,credit_amount,reason,user["id"])
                        changes_saved("Credit was recorded.")
                    except Exception as exc: st.error(str(exc))
        if can_config:
            with st.expander("Reverse an erroneous payment"):
                paylist=list(session.scalars(select(FeePayment).where(FeePayment.school_id==sid,FeePayment.is_reversed.is_(False)).order_by(desc(FeePayment.created_at)).limit(100)).all())
                if paylist:
                    pmap={f"{p.receipt_no} — {money(p.amount)}":p.id for p in paylist}
                    with st.form("reverse_payment_form"):
                        selected=st.selectbox("Payment",list(pmap)); why=st.text_input("Reversal reason"); ok=st.form_submit_button("Reverse payment")
                    if ok:
                        try:
                            reverse_payment(session,sid,pmap[selected],user["id"],why)
                            changes_saved("Payment was reversed with an audit trail.")
                        except Exception as exc: st.error(str(exc))


def render_requirements(user, school):
    sid=school.id; role=user["role"]
    hero("Student requirements", "Track school items received from each learner — separately from tuition fees", "📦")
    years=school_rows(AcademicYear,sid,AcademicYear.name); terms=school_rows(Term,sid,Term.number); classes=school_rows(ClassRoom,sid,ClassRoom.name)
    can_edit=role in {"Headteacher","Deputy Headteacher","Director of Studies"}
    if not years or not terms or not classes: st.info("Set up classes, academic years and terms first."); return
    if can_edit:
        with st.expander("＋ Define a class requirement"):
            with st.form("new_requirement"):
                y=st.selectbox("Academic year",[v.name for v in years]); t=st.selectbox("Term",[f"{v.name} — {next((z.name for z in years if z.id==v.year_id),'')}" for v in terms]); cl=st.selectbox("Class",[v.name for v in classes])
                c1,c2,c3=st.columns(3)
                with c1: name=st.text_input("Item",placeholder="Broom / Toilet paper / Ruled paper rim")
                with c2: qty=st.number_input("Required quantity",min_value=.1,value=1.0,step=.5)
                with c3: unit=st.selectbox("Unit",["Item","Roll","Rim","Ream","Pair","Bottle","Packet","Other"])
                compulsory=st.checkbox("Compulsory requirement",value=True); deadline=st.date_input("Submission deadline",value=date.today())
                ok=st.form_submit_button("Save requirement")
            if ok:
                try:
                    selected_term=next(v for v in terms if f"{v.name} — {next((z.name for z in years if z.id==v.year_id),'')}"==t)
                    selected_year_id=next(v.id for v in years if v.name==y)
                    if selected_term.year_id != selected_year_id: raise ValueError("The selected term does not belong to the selected academic year.")
                    create_requirement(session,sid,selected_year_id,selected_term.id,next(v.id for v in classes if v.name==cl),name,qty,unit,compulsory,deadline)
                    changes_saved("Requirement was added.")
                except Exception as exc: st.error(str(exc))
    reqs=school_rows(Requirement,sid); req_ids={r.id:r for r in reqs}
    if reqs and role=="Headteacher":
        with st.expander("Edit or delete a saved requirement"):
            requirement_labels={
                f"#{req.id} · {req.name} · {next((cl.name for cl in classes if cl.id==req.class_id),'')} · {next((term.name for term in terms if term.id==req.term_id),'')}":req.id
                for req in reqs
            }
            selected_req_label=st.selectbox("Saved requirement",list(requirement_labels),key="requirement_to_manage")
            target_req=req_ids[requirement_labels[selected_req_label]]
            year_labels={year.id:year.name for year in years}
            term_labels={
                term.id:f"{term.name} — {next((year.name for year in years if year.id==term.year_id),'')}"
                for term in terms
            }
            class_labels={classroom.id:classroom.name for classroom in classes}
            unit_options=["Item","Roll","Rim","Ream","Pair","Bottle","Packet","Other"]
            with st.form(f"edit_requirement_{target_req.id}"):
                a,b=st.columns(2)
                with a:
                    edit_year_label=st.selectbox("Academic year",list(year_labels.values()),index=list(year_labels).index(target_req.year_id))
                    edit_term_label=st.selectbox("Term",list(term_labels.values()),index=list(term_labels).index(target_req.term_id))
                    edit_class_label=st.selectbox("Class",list(class_labels.values()),index=list(class_labels).index(target_req.class_id))
                with b:
                    edit_req_name=st.text_input("Item",value=target_req.name)
                    edit_req_quantity=st.number_input("Required quantity",min_value=.1,value=float(target_req.quantity),step=.5)
                    edit_req_unit=st.selectbox("Unit",unit_options,index=unit_options.index(target_req.unit) if target_req.unit in unit_options else 0)
                edit_req_compulsory=st.checkbox("Compulsory requirement",value=target_req.compulsory)
                has_deadline=st.checkbox("Set a submission deadline",value=target_req.deadline is not None)
                edit_req_deadline=st.date_input(
                    "Submission deadline",
                    value=target_req.deadline or date.today(),
                    disabled=not has_deadline,
                )
                save_req=st.form_submit_button("Save requirement changes")
            if save_req:
                try:
                    chosen_year_id=next(year_id for year_id,label in year_labels.items() if label==edit_year_label)
                    chosen_term_id=next(term_id for term_id,label in term_labels.items() if label==edit_term_label)
                    chosen_class_id=next(class_id for class_id,label in class_labels.items() if label==edit_class_label)
                    update_requirement(
                        session,sid,target_req.id,chosen_year_id,chosen_term_id,chosen_class_id,
                        edit_req_name,edit_req_quantity,edit_req_unit,edit_req_compulsory,
                        edit_req_deadline if has_deadline else None,user["id"],
                    )
                    changes_saved("Requirement was updated.")
                except Exception as exc:
                    st.error(str(exc))
            st.caption("Deleting a requirement also deletes its received-item records.")
            with st.form(f"delete_requirement_{target_req.id}"):
                confirm_req_delete=st.checkbox("I understand this permanently deletes the requirement and its receipt history.")
                delete_req_button=st.form_submit_button("Delete saved requirement",disabled=not confirm_req_delete)
            if delete_req_button:
                try:
                    delete_requirement(session,sid,target_req.id,user["id"])
                    changes_saved("Requirement and associated receipt records were deleted.")
                except Exception as exc:
                    st.error(str(exc))
    if can_edit:
        with st.expander("Record items received from a student",expanded=True):
            collection_year_label=st.selectbox("Academic year",[year.name for year in years],key="collect_req_year")
            collection_year_id=next(year.id for year in years if year.name==collection_year_label)
            collection_terms=[term for term in terms if term.year_id==collection_year_id]
            collection_classes=classes
            if collection_terms:
                collection_term_labels={
                    f"{term.name} — {next((year.name for year in years if year.id==term.year_id),'')}":term.id
                    for term in collection_terms
                }
                collection_term_label=st.selectbox("Term",list(collection_term_labels),key="collect_req_term")
                collection_term_id=collection_term_labels[collection_term_label]
                collection_class_label=st.selectbox("Class",[classroom.name for classroom in collection_classes],key="collect_req_class")
                collection_class_id=next(classroom.id for classroom in collection_classes if classroom.name==collection_class_label)
                class_streams=[stream for stream in school_rows(Stream,sid,Stream.name) if stream.class_id==collection_class_id]
                stream_choice_map={"All streams":None,"Unassigned / no stream":-1}
                stream_choice_map.update({stream.name:stream.id for stream in class_streams})
                selected_stream_label=st.selectbox("Stream",list(stream_choice_map),key="collect_req_stream")
                selected_stream_id=stream_choice_map[selected_stream_label]
                matching_reqs=[
                    req for req in reqs
                    if req.year_id==collection_year_id
                    and req.term_id==collection_term_id
                    and req.class_id==collection_class_id
                ]
                if matching_reqs:
                    requirement_choice_map={
                        f"#{req.id} · {req.name} · {req.quantity:g} {req.unit}":req
                        for req in matching_reqs
                    }
                    selected_requirement_label=st.selectbox(
                        "Requirement",list(requirement_choice_map),key="collect_req_item"
                    )
                    req=requirement_choice_map[selected_requirement_label]
                    sts=[
                        student for student in school_rows(Student,sid,Student.full_name)
                        if student.class_id==collection_class_id and student.status=="Active"
                        and (
                            selected_stream_id is None
                            or (selected_stream_id==-1 and student.stream_id is None)
                            or student.stream_id==selected_stream_id
                        )
                    ]
                    if sts:
                        with st.form("record_requirement_form"):
                            student_label=st.selectbox("Student",[f"{student.admission_no} — {student.full_name}" for student in sts])
                            quantity=st.number_input(f"Quantity received (required: {req.quantity:g} {req.unit})",min_value=0.0,max_value=1000.0,step=.5)
                            remarks=st.text_input("Remarks")
                            ok=st.form_submit_button("Save receipt of item")
                        if ok:
                            try:
                                st_obj=next(student for student in sts if f"{student.admission_no} — {student.full_name}"==student_label)
                                record_requirement(session,sid,req.id,st_obj.id,quantity,user["id"],remarks)
                                changes_saved("Requirement record was updated.")
                            except Exception as exc:
                                st.error(str(exc))
                    else:
                        st.info("No active students match this class and stream.")
                else:
                    st.info("No requirement is configured for the selected academic year, term and class.")
            else:
                st.info("The selected academic year has no terms.")
    submissions=school_rows(RequirementSubmission,sid)
    rows=[]
    for r in reqs:
        for s in session.scalars(select(Student).where(Student.school_id==sid,Student.class_id==r.class_id,Student.status=="Active")).all():
            sub=next((x for x in submissions if x.requirement_id==r.id and x.student_id==s.id),None)
            q=sub.quantity_received if sub else 0
            status=sub.status if sub else "Pending"
            rows.append({"Student":s.full_name,"Admission No.":s.admission_no,"Class":next((c.name for c in classes if c.id==s.class_id),""),"Requirement":r.name,"Expected":f"{r.quantity:g} {r.unit}","Received":q,"Status":status})
    section("📋 Requirements register")
    if rows:
        df=pd.DataFrame(rows); st.dataframe(df,width="stretch",hide_index=True)
        st.download_button("⬇ Export requirements register",dataframe_excel_bytes(df,"Requirements"),"requirements_register.xlsx")
    else: st.info("No requirements have been configured yet.")


def render_marks(user, school):
    sid=school.id; role=user["role"]
    hero("Examinations & marks", "Capture marks out of 100, submit mark sheets and protect confirmed results", "📝")
    classes=school_rows(ClassRoom,sid,ClassRoom.name); subjects=school_rows(Subject,sid,Subject.name); years=school_rows(AcademicYear,sid,AcademicYear.name); terms=school_rows(Term,sid,Term.number)
    if not all([classes,subjects,years,terms]): st.info("Create classes, subjects, academic years and terms in Academics first."); return
    assignments=school_rows(TeachingAssignment,sid)
    if role in {"Teacher","Class Teacher"}:
        assignments=[a for a in assignments if a.teacher_id==user["id"]]
        class_ids={a.class_id for a in assignments}; subject_ids={a.subject_id for a in assignments}
        classes=[c for c in classes if c.id in class_ids]; subjects=[s for s in subjects if s.id in subject_ids]
        if not assignments: st.warning("No class/subject teaching assignments are linked to your account."); return
    with st.container(border=True):
        c1,c2,c3=st.columns(3)
        with c1:
            cl=st.selectbox("Class",[x.name for x in classes],key="marks_class")
            selected_class_for_filter=next(x for x in classes if x.name==cl)
            class_student_ids=set(session.scalars(select(Student.id).where(
                Student.school_id==sid,
                Student.class_id==selected_class_for_filter.id,
                Student.status=="Active",
            )).all())
            class_subject_rows=list(session.execute(select(
                StudentSubject.student_id,StudentSubject.subject_id,
            ).where(
                StudentSubject.school_id==sid,
                StudentSubject.student_id.in_(class_student_ids) if class_student_ids else StudentSubject.student_id==-1,
            )).all())
            class_subjects_configured=bool(class_subject_rows)
            assigned_subject_ids={subject_id for _,subject_id in class_subject_rows}
            selectable_subjects=[
                subject for subject in subjects
                if not class_subjects_configured or subject.id in assigned_subject_ids
            ]
            if not selectable_subjects:
                st.warning("No subjects have been assigned to students in this class.")
                return
            y=st.selectbox("Academic year",[x.name for x in years],key="marks_year")
        with c2:
            sub=st.selectbox(
                "Subject",[x.name for x in selectable_subjects],
                key=f"marks_subject_{selected_class_for_filter.id}",
            )
            t=st.selectbox("Term",[f"{x.name} — {next((z.name for z in years if z.id==x.year_id),'')}" for x in terms],key="marks_term")
        with c3: assessment=st.selectbox("Assessment",ASSESSMENTS,key="marks_assessment"); st.caption("All marks are entered out of 100.")
    class_id=selected_class_for_filter.id; subject_id=next(x.id for x in selectable_subjects if x.name==sub); year_id=next(x.id for x in years if x.name==y); term=next(x for x in terms if f"{x.name} — {next((z.name for z in years if z.id==x.year_id),'')}"==t)
    selected_class=next(classroom for classroom in classes if classroom.id==class_id)
    grading_framework=resolve_grading_framework(selected_class)
    grading_scale=get_grading_scale(session,sid,grading_framework)
    st.caption(f"Grading framework for {selected_class.name}: **{grading_framework}**")
    if role in {"Teacher","Class Teacher"} and not any(a.class_id==class_id and a.subject_id==subject_id for a in assignments):
        st.error("You are not assigned to this class and subject."); return
    sheet=session.scalar(select(MarkSheet).where(MarkSheet.school_id==sid,MarkSheet.year_id==year_id,MarkSheet.term_id==term.id,MarkSheet.class_id==class_id,MarkSheet.subject_id==subject_id,MarkSheet.assessment==assessment))
    students=list(session.scalars(select(Student).where(Student.school_id==sid,Student.class_id==class_id,Student.status=="Active").order_by(Student.full_name)).all())
    if class_subjects_configured:
        eligible_student_ids={
            student_id for student_id,assigned_subject_id in class_subject_rows
            if assigned_subject_id==subject_id
        }
        students=[student for student in students if student.id in eligible_student_ids]
    if not students:
        st.info("No active students are assigned to this subject.")
        return
    existing_marks={m.student_id:m for m in session.scalars(select(Mark).where(Mark.sheet_id==sheet.id)).all()} if sheet else {}
    locked_for_teacher=(
        role in {"Teacher","Class Teacher"}
        and sheet is not None
        and sheet.status in {"Submitted","Confirmed"}
    )
    if locked_for_teacher:
        if sheet.status=="Confirmed":
            st.info(f"This mark sheet is confirmed and locked for teachers. Confirmed {sheet.confirmed_at.strftime('%d %b %Y') if sheet.confirmed_at else ''}.")
        else:
            st.info("This mark sheet has been submitted and is locked for teachers while awaiting academic review.")
        display=pd.DataFrame([{
            "Admission No.":s.admission_no,
            "Student":s.full_name,
            "Mark / 100":existing_marks.get(s.id).score if existing_marks.get(s.id) else None,
            "Grade":grade(existing_marks.get(s.id).score if existing_marks.get(s.id) else None,grading_scale)[0],
            "Grade descriptor":grade(existing_marks.get(s.id).score if existing_marks.get(s.id) else None,grading_scale)[1],
        } for s in students])
        st.dataframe(display,width="stretch",hide_index=True)
        if sheet.status=="Confirmed":
            with st.expander("Request correction to a confirmed mark"):
                eligible_students=[
                    student for student in students
                    if student.id in existing_marks and existing_marks[student.id].score is not None
                ]
                if role in {"Teacher","Class Teacher","Director of Studies","Deputy Headteacher"} and eligible_students:
                    with st.form("mark_correction_form"):
                        student_label=st.selectbox("Student",[f"{s.admission_no} — {s.full_name}" for s in eligible_students]); new_score=st.number_input("Proposed corrected mark",0.0,100.0,step=.5); reason=st.text_area("Reason for correction")
                        ok=st.form_submit_button("Submit correction request")
                    if ok:
                        try:
                            st_obj=next(s for s in eligible_students if f"{s.admission_no} — {s.full_name}"==student_label)
                            request_mark_correction(session,sid,existing_marks[st_obj.id].id,user["id"],new_score,reason)
                            changes_saved("Correction request was submitted for Headteacher review.")
                        except Exception as exc: st.error(str(exc))
                elif role in {"Teacher","Class Teacher","Director of Studies","Deputy Headteacher"}:
                    st.info("There are no entered marks in this sheet that can be corrected.")
    else:
        data=[]
        for s in students:
            mk=existing_marks.get(s.id)
            saved_score=mk.score if mk else None
            data.append({
                "Admission No.":s.admission_no,
                "Student":s.full_name,
                "Mark / 100":saved_score,
                "Grade":grade(saved_score,grading_scale)[0],
                "Grade descriptor":grade(saved_score,grading_scale)[1],
                "Remarks":mk.remarks if mk else "",
            })
        st.caption(f"Mark sheet status: **{sheet.status if sheet else 'Not created'}**. Blank marks remain missing; they are never treated as zero.")
        edited=st.data_editor(pd.DataFrame(data),width="stretch",hide_index=True,
            disabled=["Admission No.","Student","Grade","Grade descriptor"],num_rows="fixed",key=f"marks_editor_{class_id}_{subject_id}_{assessment}_{year_id}_{term.id}",
            column_config={
                "Mark / 100":st.column_config.NumberColumn("Mark / 100",min_value=0,max_value=100,step=.5,format="%.1f"),
                "Grade":st.column_config.TextColumn("Grade"),
                "Grade descriptor":st.column_config.TextColumn("Grade descriptor"),
                "Remarks":st.column_config.TextColumn("Remarks",max_chars=250),
            })
        preview=[]
        for _,row in edited.iterrows():
            score_value=row.get("Mark / 100")
            score_value=None if pd.isna(score_value) else float(score_value)
            grade_label,grade_descriptor=grade(score_value,grading_scale)
            preview.append({
                "Student":row["Student"],
                "Mark / 100":score_value,
                "Grade":grade_label,
                "Grade descriptor":grade_descriptor,
            })
        st.caption("Live grade preview for the entered marks")
        st.dataframe(pd.DataFrame(preview),width="stretch",hide_index=True)
        is_submitted_or_confirmed=bool(
            sheet and sheet.status in {"Submitted","Confirmed"}
        )
        is_leadership=role in {"Headteacher","Deputy Headteacher","Director of Studies"}
        b1,b2,b3=st.columns(3)
        with b1:
            save=st.button(
                "Save leadership changes"
                if is_leadership and is_submitted_or_confirmed
                else "Save draft",
                type="primary",
                width="stretch",
            )
        with b2:
            submit=(
                False
                if is_submitted_or_confirmed
                else st.button("Submit mark sheet",width="stretch")
            )
        with b3:
            st.caption(
                "Leadership edits preserve this sheet's review status; it remains locked for teachers."
                if is_submitted_or_confirmed
                else "Submission locks teacher editing until reviewed."
            )
        if save or submit:
            try:
                scores={}
                for i,row in edited.iterrows():
                    value=row.get("Mark / 100")
                    scores[students[i].id]=None if pd.isna(value) else float(value)
                saved=save_marksheet(session,sid,year_id,term.id,class_id,subject_id,assessment,user["id"],scores,role)
                for i,row in edited.iterrows():
                    mark=session.scalar(select(Mark).where(Mark.sheet_id==saved.id,Mark.student_id==students[i].id))
                    if mark: mark.remarks=str(row.get("Remarks") or "") or None
                session.commit()
                if submit: submit_marksheet(session,sid,saved.id,user["id"])
                changes_saved(
                    "Mark sheet was submitted for academic review."
                    if submit else "Mark sheet was saved."
                )
            except Exception as exc: st.error(str(exc))
    if role=="Class Teacher" and any(
        assignment.class_id==class_id and assignment.subject_id==subject_id
        for assignment in assignments
    ):
        with st.expander("Class teacher performance comments"):
            st.caption("Review confirmed subject scores and save a comment for each student in your assigned class and subject.")
            comment_rows=[]
            existing_comments={
                comment.student_id:comment.comment
                for comment in session.scalars(select(ClassTeacherComment).where(
                    ClassTeacherComment.school_id==sid,
                    ClassTeacherComment.year_id==year_id,
                    ClassTeacherComment.term_id==term.id,
                    ClassTeacherComment.class_id==class_id,
                    ClassTeacherComment.subject_id==subject_id,
                )).all()
            }
            for student in students:
                assessment_scores={}
                for assessment_name in ASSESSMENTS:
                    confirmed_sheet=session.scalar(select(MarkSheet).where(
                        MarkSheet.school_id==sid,
                        MarkSheet.year_id==year_id,
                        MarkSheet.term_id==term.id,
                        MarkSheet.class_id==class_id,
                        MarkSheet.subject_id==subject_id,
                        MarkSheet.assessment==assessment_name,
                        MarkSheet.status=="Confirmed",
                    ))
                    confirmed_mark=session.scalar(select(Mark).where(
                        Mark.sheet_id==confirmed_sheet.id,
                        Mark.student_id==student.id,
                    )) if confirmed_sheet else None
                    assessment_scores[assessment_name]=confirmed_mark.score if confirmed_mark else None
                final_score,_=final_subject_mark(
                    session,sid,student.id,year_id,term.id,class_id,subject_id
                )
                final_grade,final_descriptor=grade(final_score,grading_scale)
                comment_rows.append({
                    "Admission No.":student.admission_no,
                    "Student":student.full_name,
                    "BOT":assessment_scores["BOT"],
                    "Midterm":assessment_scores["Midterm"],
                    "EOT":assessment_scores["EOT"],
                    "Final / 100":final_score,
                    "Grade":final_grade,
                    "Grade descriptor":final_descriptor,
                    "Performance comment":existing_comments.get(student.id,""),
                })
            comment_editor=st.data_editor(
                pd.DataFrame(comment_rows),
                hide_index=True,
                num_rows="fixed",
                key=f"class_teacher_comments_{class_id}_{subject_id}_{year_id}_{term.id}",
                disabled=[
                    "Admission No.","Student","BOT","Midterm","EOT",
                    "Final / 100","Grade","Grade descriptor",
                ],
                column_config={
                    "Performance comment":st.column_config.TextColumn(
                        "Performance comment",max_chars=1000
                    ),
                },
            )
            if st.button("Save class teacher comments",key="save_class_teacher_comments"):
                try:
                    updates={
                        students[index].id:row["Performance comment"]
                        for index,row in comment_editor.iterrows()
                    }
                    save_class_teacher_comments(
                        session,sid,year_id,term.id,class_id,subject_id,user["id"],updates
                    )
                    changes_saved("Class teacher performance comments were saved.")
                except Exception as exc:
                    st.error(str(exc))
    # Review area for academic leaders
    if role in {"Headteacher","Deputy Headteacher","Director of Studies"}:
        submitted=list(session.scalars(select(MarkSheet).where(MarkSheet.school_id==sid,MarkSheet.status=="Submitted").order_by(desc(MarkSheet.submitted_at))).all())
        pending=list(session.scalars(select(MarkCorrectionRequest).where(MarkCorrectionRequest.school_id==sid,MarkCorrectionRequest.status=="Pending")).all())
        with st.expander(f"Review submitted mark sheets ({len(submitted)})"):
            for sh in submitted:
                cln=session.get(ClassRoom,sh.class_id).name; sbn=session.get(Subject,sh.subject_id).name; yr=session.get(AcademicYear,sh.year_id).name; tr=session.get(Term,sh.term_id).name
                a,b=st.columns([3,1]); a.write(f"**{cln} · {sbn} · {sh.assessment}** — {tr}, {yr}")
                if b.button("Confirm",key=f"confirm_sheet_{sh.id}"):
                    try:
                        confirm_marksheet(session,sid,sh.id,user["id"],role)
                        changes_saved("Mark sheet was confirmed and locked for teachers.")
                    except Exception as exc: st.error(str(exc))
        with st.expander(f"Mark correction requests ({len(pending)})"):
            for req in pending:
                mk=session.get(Mark,req.mark_id); stu=session.get(Student,mk.student_id); old=mk.score
                st.write(f"**{stu.full_name}**: {old} → {req.requested_score} · {req.reason}")
                a,b=st.columns(2)
                if a.button("Approve correction",key=f"approve_{req.id}"):
                    review_correction(session,sid,req.id,user["id"],True)
                    changes_saved("Mark correction was approved.")
                if b.button("Reject",key=f"reject_{req.id}"):
                    review_correction(session,sid,req.id,user["id"],False)
                    changes_saved("Mark correction was rejected.")


def render_project_assessment(user, school):
    sid = school.id
    role = user["role"]
    hero("S.3 / S.4 project assessment", "Enter competency scores for the whole class, review them, then save", "🧩")
    if role in {"Headteacher", "Deputy Headteacher", "Director of Studies"}:
        notifications = list(session.scalars(
            select(AuditLog).where(
                AuditLog.school_id == sid,
                AuditLog.action == "PROJECT_SCORE_MATRIX_SAVED",
            ).order_by(desc(AuditLog.created_at)).limit(10)
        ).all())
        if notifications:
            st.subheader("Project score notifications")
            st.dataframe(pd.DataFrame([{
                "Date": item.created_at.strftime("%d %b %Y %H:%M"),
                "Entered by": session.get(User, item.user_id).full_name if item.user_id and session.get(User, item.user_id) else "—",
                "Scores entered": item.details or "",
            } for item in notifications]), hide_index=True, width="stretch")

    classes = school_rows(ClassRoom, sid, ClassRoom.name)
    project_classes = [
        classroom for classroom in classes
        if re.search(r"\bS\.?\s*[34]\b", classroom.name, re.IGNORECASE)
    ]
    if role in {"Teacher", "Class Teacher"}:
        assignments = school_rows(TeachingAssignment, sid)
        assigned_class_ids = {
            assignment.class_id for assignment in assignments
            if assignment.teacher_id == user["id"]
        }
        project_classes = [classroom for classroom in project_classes if classroom.id in assigned_class_ids]
    if not project_classes:
        st.info("No S.3 or S.4 classes are configured or assigned to this account.")
        return

    streams = school_rows(Stream, sid, Stream.name)
    years = school_rows(AcademicYear, sid, AcademicYear.name)
    terms = school_rows(Term, sid, Term.number)
    subjects = school_rows(Subject, sid, Subject.name)
    if not years or not terms:
        st.info("Create an academic year and terms before assessing projects.")
        return

    c1, c2, c3, c4 = st.columns(4)
    with c1:
        selected_class = st.selectbox(
            "Class",
            project_classes,
            format_func=lambda classroom: classroom.name,
            key="project_class",
        )
    class_streams = [stream for stream in streams if stream.class_id == selected_class.id]
    with c2:
        stream_options = {"All streams": None}
        stream_options.update({stream.name: stream.id for stream in class_streams})
        selected_stream_label = st.selectbox("Stream", list(stream_options), key="project_stream")
        selected_stream_id = stream_options[selected_stream_label]
    with c3:
        selected_year = st.selectbox(
            "Academic year",
            years,
            format_func=lambda year: year.name,
            key="project_year",
        )
    year_terms = [term for term in terms if term.year_id == selected_year.id]
    if not year_terms:
        st.info("The selected academic year has no terms.")
        return
    with c4:
        selected_term = st.selectbox(
            "Term",
            year_terms,
            format_func=lambda term: term.name,
            key="project_term",
        )

    students = list(session.scalars(
        select(Student).where(
            Student.school_id == sid,
            Student.class_id == selected_class.id,
            Student.status == "Active",
        ).order_by(Student.full_name)
    ).all())
    if selected_stream_id is not None:
        students = [student for student in students if student.stream_id == selected_stream_id]
    if not students:
        st.info("No active students match the selected class and stream.")
        return

    active_codes = active_competencies(selected_class.name, selected_term.name)
    if active_codes:
        st.caption(
            "Active for this class and term: "
            + ", ".join(f"{code}. {COMPETENCY_NAMES[code]}" for code in sorted(active_codes))
        )
    else:
        st.caption("Choose any competency stage for this class and term.")

    competencies = sorted(active_codes) if active_codes else ["1", "2", "3", "4"]
    competency_code = st.selectbox(
        "Competency level to assess",
        competencies,
        format_func=lambda code: f"Competency {code}: {COMPETENCY_NAMES[code]} (/ {COMPETENCY_MAXIMA[code]})",
        key=f"project_competency_{selected_class.id}_{selected_term.id}",
    )
    competency_entries = [
        (code, name, maximum)
        for competency, code, name, maximum in PROJECT_SUBCOMPETENCIES
        if competency == competency_code
    ]

    existing_projects = {
        project.student_id: project for project in session.scalars(select(StudentProject).where(
            StudentProject.school_id == sid,
            StudentProject.student_id.in_([student.id for student in students]),
            StudentProject.cohort_year == selected_year.name,
        )).all()
    }
    project_ids = [project.id for project in existing_projects.values()]
    existing_score_rows = {}
    if project_ids:
        existing_score_rows = {
            (row.project_id, row.sub_competency_code): row
            for row in session.scalars(select(ProjectCompetencyScore).where(
                ProjectCompetencyScore.project_id.in_(project_ids),
                ProjectCompetencyScore.competency_code == competency_code,
            )).all()
        }

    score_columns = {
        f"{code} {name} (max {maximum})": (code, maximum)
        for code, name, maximum in competency_entries
    }
    matrix_rows = []
    for student in students:
        project = existing_projects.get(student.id)
        row = {"Student": student.full_name, "Admission No.": student.admission_no}
        project_scores = [
            existing_score_rows.get((project.id, code))
            for code, _, _ in competency_entries
        ] if project else []
        row["N/A"] = bool(project_scores) and all(
            score is not None and score.is_na for score in project_scores
        )
        for column, (code, _) in score_columns.items():
            saved = existing_score_rows.get((project.id, code)) if project else None
            row[column] = float(saved.score_obtained) if saved and saved.score_obtained is not None else None
        matrix_rows.append(row)
    matrix_df = pd.DataFrame(matrix_rows, columns=["Student", "Admission No.", "N/A", *score_columns])
    matrix_key = (
        f"{selected_class.id}_{selected_stream_id or 'all'}_{selected_year.id}_"
        f"{selected_term.id}_{competency_code}"
    )
    review_state_key = f"project_matrix_review_{matrix_key}"
    project_column_config = {
        "N/A": st.column_config.CheckboxColumn(
            "Competency not assessed",
            default=False,
        )
    }
    project_column_config.update({
        column: st.column_config.NumberColumn(
            column,
            min_value=0,
            max_value=maximum,
            step=1,
            required=False,
        )
        for column, (_, maximum) in score_columns.items()
    })
    edited_scores = st.data_editor(
        matrix_df,
        hide_index=True,
        num_rows="fixed",
        width="stretch",
        disabled=["Student", "Admission No."],
        column_config=project_column_config,
        key=f"project_matrix_editor_{matrix_key}",
    )
    current_matrix_signature = edited_scores.to_json(orient="split", date_format="iso")
    review = st.session_state.get(review_state_key)
    if review and review["signature"] != current_matrix_signature:
        st.session_state.pop(review_state_key, None)
        review = None
    review_clicked = st.button(
        "Review scores",
        type="primary",
        key=f"review_project_matrix_{matrix_key}",
    )
    if review_clicked:
        reviewed = {}
        na_student_ids = []
        preview_rows = []
        validation_error = None
        for index, student in enumerate(students):
            scores = {}
            is_na = edited_scores.iloc[index]["N/A"]
            if not pd.isna(is_na) and is_na:
                na_student_ids.append(student.id)
            preview_row = {"Student": student.full_name, "Competency not assessed": bool(is_na)}
            for column, (code, maximum) in score_columns.items():
                value = edited_scores.iloc[index][column]
                if pd.isna(value):
                    preview_row[column] = ""
                    continue
                try:
                    value = float(value)
                except (TypeError, ValueError):
                    validation_error = f"{student.full_name}: {code} score must be numeric."
                    break
                if value < 0 or value > maximum:
                    validation_error = f"{student.full_name}: {code} score must be between 0 and {maximum}."
                    break
                scores[code] = value
                preview_row[column] = value
            if is_na and scores:
                validation_error = f"{student.full_name}: clear the scores before marking this competency not assessed."
            if validation_error:
                break
            if scores:
                reviewed[student.id] = scores
            preview_rows.append(preview_row)
        if validation_error:
            st.error(validation_error)
        elif not reviewed and not na_student_ids:
            st.error("Enter at least one score before reviewing.")
        else:
            st.session_state[review_state_key] = {
                "scores": reviewed,
                "na_student_ids": na_student_ids,
                "rows": preview_rows,
                "signature": current_matrix_signature,
            }

    review = st.session_state.get(review_state_key)
    if review:
        st.subheader("Review before saving")
        st.dataframe(pd.DataFrame(review["rows"]), hide_index=True, width="stretch")
        if st.button("Save reviewed scores", type="primary", key=f"save_project_matrix_{matrix_key}"):
            try:
                count = save_project_score_matrix(
                    session,
                    sid,
                    selected_class.id,
                    [student.id for student in students],
                    selected_year.name,
                    selected_term.name,
                    user["id"],
                    competency_code,
                    review["scores"],
                    review["na_student_ids"],
                )
                st.session_state.pop(review_state_key, None)
                changes_saved(f"Scores for {count} student(s) were saved; school leadership was notified.")
                st.rerun()
            except Exception as exc:
                session.rollback()
                st.error(str(exc))

    student_options = {
        f"{student.admission_no} — {student.full_name}": student
        for student in students
    }
    selected_student_label = st.selectbox(
        "Student details and evidence",
        list(student_options),
        key="project_student_details",
    )
    selected_student = student_options[selected_student_label]
    project = existing_projects.get(selected_student.id)

    with st.container(border=True):
        project_theme = st.text_input(
            "Project theme",
            value=project.project_theme if project else "",
            key=f"project_theme_{selected_student.id}",
        )
        project_title = st.text_input(
            "Project title",
            value=project.project_title if project else "",
            key=f"project_title_{selected_student.id}",
        )
        weight = st.number_input(
            "School report weighting (%)",
            min_value=0.0,
            max_value=100.0,
            value=float(project.report_weight_percent if project else 100),
            step=1.0,
            key=f"project_weight_{selected_student.id}",
        )
        if st.button("Save project details", key=f"save_project_details_{selected_student.id}"):
            try:
                get_or_create_project(
                    session,
                    sid,
                    selected_student.id,
                    selected_year.name,
                    user["id"],
                    project_theme,
                    project_title,
                    weight,
                )
                changes_saved("Project details were saved.")
                st.rerun()
            except Exception as exc:
                st.error(str(exc))

    project = session.scalar(select(StudentProject).where(
        StudentProject.school_id == sid,
        StudentProject.student_id == selected_student.id,
        StudentProject.cohort_year == selected_year.name,
    ))
    if project:
        totals = project_totals(session, project.id)
        c1, c2, c3, c4 = st.columns(4)
        with c1:
            metric("Raw project mark", f"{totals['raw_total']:g} / 128")
        with c2:
            metric("Raw percentage", f"{totals['raw_percentage']:.1f}%")
        with c3:
            metric("Report weighting", f"{totals['report_weight_percent']:g}%")
        with c4:
            metric("Weighted mark", f"{totals['weighted_percentage']:.1f}")

        if "4" in active_codes:
            with st.expander("Project dissemination evidence", expanded=True):
                evidence_rows = list(session.scalars(select(ProjectEvidence).where(
                    ProjectEvidence.project_id == project.id
                ).order_by(ProjectEvidence.created_at)).all())
                if evidence_rows:
                    evidence_df = pd.DataFrame([{
                        "Caption": evidence.caption or "—",
                        "File": Path(evidence.file_path).name,
                        "Uploaded": evidence.created_at.strftime("%d %b %Y"),
                    } for evidence in evidence_rows])
                    st.dataframe(evidence_df, hide_index=True, width="stretch")
                evidence_file = st.file_uploader(
                    "Attach a dissemination project picture",
                    type=["jpg", "jpeg", "png"],
                    key=f"project_evidence_{project.id}",
                )
                evidence_caption = st.text_input(
                    "Picture caption",
                    key=f"project_evidence_caption_{project.id}",
                )
                if st.button("Upload project picture", key=f"upload_project_evidence_{project.id}") and evidence_file:
                    try:
                        save_project_evidence(
                            session,
                            sid,
                            project.id,
                            evidence_file.getvalue(),
                            evidence_file.name,
                            evidence_caption,
                            user["id"],
                        )
                        changes_saved("Project dissemination evidence was uploaded.")
                        st.rerun()
                    except Exception as exc:
                        st.error(str(exc))

        st.subheader("Exports")
        b1, b2, b3 = st.columns(3)
        competency_rows = {}
        rows = session.scalars(select(ProjectCompetencyScore).where(
            ProjectCompetencyScore.project_id == project.id
        )).all()
        for competency_code in ["1", "2", "3", "4"]:
            entries = [row for row in rows if row.competency_code == competency_code]
            if entries:
                competency_rows[competency_code] = {
                    "total": sum(float(row.score_obtained or 0) for row in entries),
                    "maximum": COMPETENCY_MAXIMA[competency_code],
                    "is_na": all(row.is_na for row in entries),
                }
        with b1:
            if st.button("Download progress card (PDF)", key=f"project_card_pdf_{project.id}"):
                pdf = project_progress_card_pdf(
                    school, selected_student, project, totals, competency_rows
                )
                st.download_button(
                    "Save progress card",
                    pdf,
                    f"project_progress_card_{selected_student.admission_no}.pdf",
                    "application/pdf",
                    key=f"project_card_download_{project.id}",
                )
        with b2:
            marksheet_row = {
                "Student": selected_student.full_name,
                "C1": "N/A" if competency_rows.get("1", {}).get("is_na") else f"{competency_rows.get('1', {}).get('total', 0):g}",
                "C2": "N/A" if competency_rows.get("2", {}).get("is_na") else f"{competency_rows.get('2', {}).get('total', 0):g}",
                "C3": "N/A" if competency_rows.get("3", {}).get("is_na") else f"{competency_rows.get('3', {}).get('total', 0):g}",
                "C4": "N/A" if competency_rows.get("4", {}).get("is_na") else f"{competency_rows.get('4', {}).get('total', 0):g}",
                "Total": f"{totals['raw_total']:g}",
                "Weighted %": f"{totals['weighted_percentage']:.1f}",
            }
            excel_df = pd.DataFrame([marksheet_row])
            excel_bytes = dataframe_excel_bytes(excel_df, "Project Marks")
            st.download_button(
                "Download current student Excel",
                excel_bytes,
                f"project_marks_{selected_student.admission_no}.xlsx",
                "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                key=f"project_excel_{project.id}",
            )
        with b3:
            if st.button("Download class PDF", key=f"project_class_pdf_{selected_class.id}_{selected_term.id}"):
                class_rows = []
                for student in students:
                    student_project = session.scalar(select(StudentProject).where(
                        StudentProject.school_id == sid,
                        StudentProject.student_id == student.id,
                        StudentProject.cohort_year == selected_year.name,
                    ))
                    if not student_project:
                        continue
                    student_totals = project_totals(session, student_project.id)
                    student_score_rows = session.scalars(select(ProjectCompetencyScore).where(
                        ProjectCompetencyScore.project_id == student_project.id
                    )).all()
                    values = {}
                    for code in ["1", "2", "3", "4"]:
                        code_rows = [row for row in student_score_rows if row.competency_code == code]
                        if code_rows and all(row.is_na for row in code_rows):
                            values[code] = "N/A"
                        else:
                            values[code] = f"{sum(float(row.score_obtained or 0) for row in code_rows):g}"
                    class_rows.append({
                        "Student": student.full_name,
                        "C1": values["1"],
                        "C2": values["2"],
                        "C3": values["3"],
                        "C4": values["4"],
                        "Total": f"{student_totals['raw_total']:g}",
                        "Weighted %": f"{student_totals['weighted_percentage']:.1f}",
                    })
                pdf = project_marksheet_pdf(
                    school,
                    selected_class.name,
                    selected_term.name,
                    selected_year.name,
                    class_rows,
                )
                st.download_button(
                    "Save class marksheet",
                    pdf,
                    f"{selected_class.name}_project_marks_{selected_term.name}_{selected_year.name}.pdf",
                    "application/pdf",
                    key=f"project_class_pdf_download_{selected_class.id}_{selected_term.id}",
                )


def render_scheme_of_work(user, school):
    sid = school.id
    role = user["role"]
    hero("Scheme of Work", "Generate, edit, save and export a term scheme from imported curriculum databases", "📚")
    years = school_rows(AcademicYear, sid, AcademicYear.name)
    terms = school_rows(Term, sid, Term.number)
    classes = school_rows(ClassRoom, sid, ClassRoom.name)
    subjects = school_rows(Subject, sid, Subject.name)
    assignments = school_rows(TeachingAssignment, sid)
    if role in {"Teacher", "Class Teacher"}:
        assignments = [item for item in assignments if item.teacher_id == user["id"]]
    allowed_pairs = {(item.class_id, item.subject_id) for item in assignments}
    assigned_classes = [item for item in classes if any(pair[0] == item.id for pair in allowed_pairs)]
    assigned_subjects = [item for item in subjects if any(pair[1] == item.id for pair in allowed_pairs)]
    if not years or not terms:
        st.info("Configure academic years and terms before creating schemes.")
        return
    if role in {"Teacher", "Class Teacher"} and not assigned_classes:
        st.warning("No teaching assignments are linked to your account.")
        return

    curriculum_topic_count = session.scalar(select(func.count(CurriculumTopic.id))) or 0
    st.caption(f"{curriculum_topic_count} curriculum topics are loaded from the bundled and imported curriculum books.")
    tab_generate, tab_schemes = st.tabs(["Generate scheme", "My schemes"])
    with tab_generate:
        if role in {"Headteacher", "Deputy Headteacher", "Director of Studies"}:
            st.info("Leadership accounts can view submitted schemes from the approval list.")
        c1, c2, c3 = st.columns(3)
        with c1:
            selected_class = st.selectbox(
                "Class",
                assigned_classes or classes,
                format_func=lambda item: item.name,
                key="scheme_class",
            )
        available_subjects = [
            item for item in (assigned_subjects or subjects)
            if (role not in {"Teacher", "Class Teacher"}
                or (selected_class.id, item.id) in allowed_pairs)
        ]
        if not available_subjects:
            st.info("No subject is assigned to this class.")
            return
        with c2:
            selected_subject = st.selectbox(
                "Subject",
                available_subjects,
                format_func=lambda item: item.name,
                key="scheme_subject",
            )
        active_year = next((item for item in years if item.is_active), years[0])
        active_term = next(
            (item for item in terms if item.is_active and item.year_id == active_year.id),
            next((item for item in terms if item.year_id == active_year.id), None),
        )
        with c3:
            year_label = st.selectbox(
                "Academic year",
                [item.name for item in years],
                index=max(0, [item.name for item in years].index(active_year.name)),
            )
            year_id = next(item.id for item in years if item.name == year_label)
            year_terms = [item for item in terms if item.year_id == year_id]
            term_label = st.selectbox(
                "Term",
                [item.name for item in year_terms],
                index=max(
                    0,
                    [item.name for item in year_terms].index(active_term.name)
                    if active_term and active_term in year_terms else 0,
                ),
            )

        level = "A" if re.search(r"\bS\.?\s*[56]\b", selected_class.name, re.I) else "O"
        stream_options = {"All streams": None}
        class_streams = [stream for stream in school_rows(Stream, sid, Stream.name)
                         if stream.class_id == selected_class.id]
        stream_options.update({stream.name: stream.id for stream in class_streams})
        c4, c5, c6 = st.columns(3)
        with c4:
            weeks = st.number_input(
                "Weeks in term",
                min_value=6,
                max_value=20,
                value=11 if level == "A" else 13,
                step=1,
            )
        with c5:
            periods_per_week = st.number_input(
                "Periods per week",
                min_value=1,
                max_value=30,
                value=9 if level == "A" else 4,
                step=1,
            )
        with c6:
            stream_label = st.selectbox("Stream", list(stream_options))

        include_midterm = st.toggle(
            "Include mid-term examinations",
            value=level == "O",
            key="scheme_midterm_toggle",
        )
        mid_week = st.number_input(
            "Mid-term exam week",
            min_value=1,
            max_value=int(weeks),
            value=6,
            disabled=not include_midterm,
        )
        include_endterm = st.toggle(
            "Include end-of-term examinations",
            value=level == "O",
            key="scheme_endterm_toggle",
        )
        end_week = st.number_input(
            "End-of-term exam week",
            min_value=1,
            max_value=int(weeks),
            value=int(weeks),
            disabled=not include_endterm,
        )
        include_week1 = st.toggle(
            "Include week-1 review",
            value=(level == "O" and term_label not in {"Term 1", "1"}),
        )
        skipped_labels = st.multiselect(
            "Weeks to skip",
            [str(week) for week in range(1, int(weeks) + 1)],
        )
        content_mode = st.segmented_control(
            "Content mode",
            ["Basic", "Enriched"],
            key="scheme_content_mode",
        )

        if st.button("Generate scheme", type="primary", key="generate_scheme"):
            curriculum_rows = [
                {
                    "subject": row.subject,
                    "class_name": row.class_name,
                    "term_set": row.term_set,
                    "theme": row.theme,
                    "topic": row.topic,
                    "competency": row.competency,
                    "learning_outcomes_raw": row.learning_outcomes_raw,
                    "subject_content": row.subject_content,
                    "evidence_of_achievement": row.evidence_of_achievement,
                    "duration_periods": row.duration_periods,
                }
                for row in session.scalars(select(CurriculumTopic)).all()
            ]
            banks = load_school_scheme_banks(
                session, sid, selected_subject.name, selected_class.name
            )
            generated = generate_scheme({
                "class_name": selected_class.name,
                "subject": selected_subject.name,
                "term": term_label,
                "weeks": int(weeks),
                "periods_per_week": int(periods_per_week),
                "include_midterm": include_midterm,
                "mid_term_week": int(mid_week),
                "include_endterm": include_endterm,
                "end_term_week": int(end_week),
                "include_week1_review": include_week1,
                "skipped_weeks": [int(value) for value in skipped_labels],
                "skip_reasons": {},
                "content_mode": content_mode,
            }, curriculum_rows, banks=banks)
            st.session_state["scheme_preview_rows"] = generated["rows"]
            st.session_state["scheme_preview_warnings"] = generated["warnings"]
            st.session_state["scheme_preview_allocations"] = generated["allocations"]
            if not generated["rows"]:
                for warning in generated["warnings"]:
                    st.warning(warning)
            st.session_state["scheme_preview_identity"] = {
                "class_name": selected_class.name,
                "subject_id": selected_subject.id,
                "subject": selected_subject.name,
                "term": term_label,
                "year": year_label,
                "level": level,
                "stream": stream_label if stream_label != "All streams" else None,
                "settings": {
                    "weeks": int(weeks),
                    "periods_per_week": int(periods_per_week),
                    "include_midterm": include_midterm,
                    "include_endterm": include_endterm,
                    "include_week1_review": include_week1,
                    "skipped_weeks": [int(value) for value in skipped_labels],
                    "content_mode": content_mode,
                },
            }

        preview_rows = st.session_state.get("scheme_preview_rows")
        if preview_rows:
            for warning in st.session_state.get("scheme_preview_warnings", []):
                st.warning(warning)
            allocations = st.session_state.get("scheme_preview_allocations", [])
            if allocations:
                with st.expander("Period allocation summary"):
                    st.dataframe(
                        pd.DataFrame(allocations),
                        hide_index=True,
                        width="stretch",
                    )
            identity = st.session_state["scheme_preview_identity"]
            level = identity["level"]
            df_columns = (
                [
                    "Week", "Periods", "Topic", "Competency", "Learning Outcomes",
                    "Subject Content", "Methodology", "Materials", "Evidence",
                    "References", "Remarks",
                ] if level == "A" else
                [
                    "Week", "Periods", "Topic", "Competency", "Learning Outcomes",
                    "Methodology", "Materials", "References", "Remarks",
                ]
            )
            preview_df = pd.DataFrame([
                (
                    {
                        "Week": row["week_no"] or "",
                        "Periods": row["periods"],
                        "Topic": row["topic"] or "",
                        "Competency": row["competency"] or "",
                        "Learning Outcomes": row["learning_outcomes"] or "",
                        "Subject Content": row["subject_content"] or "",
                        "Methodology": row["methodology"] or "",
                        "Materials": row["materials"] or "",
                        "Evidence": row["evidence"] or "",
                        "References": row["references"] or "",
                        "Remarks": row["remarks"] or "",
                    } if level == "A" else
                    {
                        "Week": row["week_no"] or "",
                        "Periods": row["periods"],
                        "Topic": row["topic"] or "",
                        "Competency": row["competency"] or "",
                        "Learning Outcomes": row["learning_outcomes"] or "",
                        "Methodology": row["methodology"] or "",
                        "Materials": row["materials"] or "",
                        "References": row["references"] or "",
                        "Remarks": row["remarks"] or "",
                    }
                )
                for row in preview_rows
            ], columns=df_columns)
            edited = st.data_editor(
                preview_df,
                hide_index=True,
                num_rows="dynamic",
                width="stretch",
                key="scheme_preview_editor",
            )

            edited_rows = []
            for index, row in edited.iterrows():
                edited_rows.append({
                    "week_no": int(row["Week"]) if str(row["Week"]).strip().isdigit() else None,
                    "row_type": "teaching",
                    "periods": int(row["Periods"] or 0),
                    "topic": row["Topic"] or "",
                    "competency": row["Competency"] or "",
                    "learning_outcomes": row["Learning Outcomes"] or "",
                    "subject_content": row.get("Subject Content", "") or "",
                    "methodology": row["Methodology"] or "",
                    "materials": row["Materials"] or "",
                    "evidence": row.get("Evidence", "") or "",
                    "references": row["References"] or "",
                    "remarks": row["Remarks"] or "",
                    "sort_order": index + 1,
                })

            b1, b2, b3, b4 = st.columns(4)
            with b1:
                save = st.button("Save as draft", type="primary", key="save_scheme_draft")
            with b2:
                submit = st.button("Submit for approval", key="submit_scheme")
            roman_term = {
                "Term 1": "I", "Term 2": "II", "Term 3": "III",
            }.get(identity["term"], identity["term"])
            class_label = identity["class_name"].replace("Senior ", "S.")
            if re.fullmatch(r"S\.? ?[1-6]", class_label):
                class_label = re.sub(r"S\.? ?", "S.", class_label)
            file_stem = f"{class_label} {identity['subject']} Scheme Term {roman_term} {identity['year']} - {user['full_name']}"
            with b3:
                try:
                    pdf = scheme_work_pdf(
                        school, user["full_name"], class_label,
                        identity["subject"], roman_term, identity["year"],
                        edited_rows, level,
                    )
                    st.download_button(
                        "Download PDF",
                        pdf,
                        f"{file_stem}.pdf",
                        "application/pdf",
                        key="download_scheme_pdf",
                    )
                except Exception as exc:
                    st.error(str(exc))
            with b4:
                excel = scheme_work_excel(edited_rows, level)
                st.download_button(
                    "Download Excel",
                    excel,
                    f"{file_stem}.xlsx",
                    "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                    key="download_scheme_excel",
                )
            try:
                docx = scheme_work_docx(
                    school.name, user["full_name"], class_label,
                    identity["subject"], roman_term, identity["year"],
                    edited_rows, level,
                )
                st.download_button(
                    "Download Word",
                    docx,
                    f"{file_stem}.docx",
                    "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                    key="download_scheme_docx",
                )
            except Exception as exc:
                st.caption(str(exc))

            if save or submit:
                identity = st.session_state["scheme_preview_identity"]
                try:
                    save_scheme_of_work(
                        session,
                        sid,
                        user["id"],
                        identity,
                        edited_rows,
                        submit=submit,
                    )
                    changes_saved("Scheme was submitted." if submit else "Scheme was saved as draft.")
                except Exception as exc:
                    session.rollback()
                    st.error(str(exc))

        if role in {"Headteacher", "Deputy Headteacher", "Director of Studies"}:
            with st.expander("Import curriculum workbook"):
                workbook = st.file_uploader(
                    "Senior 1–6 curriculum workbook",
                    type=["xlsx"],
                    key="curriculum_workbook",
                )
                if workbook and st.button("Import curriculum", key="import_curriculum"):
                    import_path = UPLOAD_DIR / "curriculum_imports"
                    import_path.mkdir(parents=True, exist_ok=True)
                    target = import_path / workbook.name
                    target.write_bytes(workbook.getvalue())
                    try:
                        result = import_curriculum_workbook(session, target)
                        changes_saved(
                            f"Imported {result['imported']} rows; updated {result['updated']} rows."
                        )
                        if result["bad_rows"]:
                            st.warning(f"Rows skipped due to missing required fields: {result['bad_rows']}")
                    except Exception as exc:
                        st.error(str(exc))

    with tab_schemes:
        q = select(SchemeOfWork).where(SchemeOfWork.school_id == sid)
        if role in {"Teacher", "Class Teacher"}:
            q = q.where(SchemeOfWork.teacher_id == user["id"])
        schemes = list(session.scalars(q.order_by(SchemeOfWork.updated_at.desc())).all())
        if not schemes:
            st.info("No schemes have been saved.")
            return
        rows = []
        for scheme in schemes:
            subject = session.get(Subject, scheme.subject_id)
            teacher = session.get(User, scheme.teacher_id)
            rows.append({
                "Subject": subject.name if subject else "—",
                "Class": scheme.class_name,
                "Stream": scheme.stream or "All",
                "Term": scheme.term,
                "Year": scheme.year,
                "Status": scheme.status,
                "Last edited": scheme.updated_at.strftime("%d %b %Y"),
                "Teacher": teacher.full_name if teacher else "—",
                "Scheme ID": scheme.id,
            })
        st.dataframe(pd.DataFrame(rows), hide_index=True, width="stretch")
        for scheme in schemes:
            with st.expander(f"Scheme #{scheme.id} · {scheme.class_name} · {scheme.status}"):
                if role in {"Headteacher", "Deputy Headteacher", "Director of Studies"}:
                    decision = st.segmented_control(
                        "Approval decision",
                        ["Approve", "Return"],
                        key=f"scheme_decision_{scheme.id}",
                    )
                    comment = st.text_area(
                        "Comment",
                        key=f"scheme_comment_{scheme.id}",
                    )
                    if st.button("Record decision", key=f"scheme_decide_{scheme.id}", type="primary"):
                        session.add(SchemeApproval(
                            scheme_id=scheme.id,
                            role=role,
                            user_id=user["id"],
                            decision="Approved" if decision == "Approve" else "Returned",
                            comment=comment or None,
                        ))
                        scheme.status = "Approved" if decision == "Approve" else "Returned"
                        session.commit()
                        changes_saved(f"Scheme was marked {scheme.status.lower()}.")
                        st.rerun()


def render_aoi_assessment(user, school):
    sid = school.id
    role = user["role"]
    hero("AOI Assessment", "Enter AOI scores for the class in a row-and-column marksheet", "🧠")
    classes = school_rows(ClassRoom, sid, ClassRoom.name)
    streams = school_rows(Stream, sid, Stream.name)
    years = school_rows(AcademicYear, sid, AcademicYear.name)
    terms = school_rows(Term, sid, Term.number)
    subjects = school_rows(Subject, sid, Subject.name)
    assignments = school_rows(TeachingAssignment, sid)
    if role in {"Teacher", "Class Teacher"}:
        assignments = [item for item in assignments if item.teacher_id == user["id"]]
        allowed_class_ids = {item.class_id for item in assignments}
        classes = [item for item in classes if item.id in allowed_class_ids]
    if not classes or not years or not terms:
        st.info("Configure classes, years and terms before recording AOI assessment.")
        return

    c1, c2, c3 = st.columns(3)
    with c1:
        selected_class = st.selectbox(
            "Class",
            classes,
            format_func=lambda item: item.name,
            key="aoi_class",
        )
    class_streams = [item for item in streams if item.class_id == selected_class.id]
    stream_options = {"All streams": None, **{item.name: item.id for item in class_streams}}
    with c2:
        stream_label = st.selectbox("Stream", list(stream_options), key="aoi_stream")
        stream_id = stream_options[stream_label]
    with c3:
        selected_year = st.selectbox(
            "Academic year",
            years,
            format_func=lambda item: item.name,
            key="aoi_year",
        )
    year_terms = [item for item in terms if item.year_id == selected_year.id]
    if not year_terms:
        st.info("The selected academic year has no terms.")
        return
    selected_term = st.selectbox(
        "Term",
        year_terms,
        format_func=lambda item: item.name,
        key="aoi_term",
    )
    if role in {"Teacher", "Class Teacher"}:
        assigned_subject_ids = {
            item.subject_id for item in assignments
            if item.class_id == selected_class.id
        }
        subjects = [item for item in subjects if item.id in assigned_subject_ids]
    if not subjects:
        st.info("No subject is assigned to this class and teacher.")
        return
    selected_subject = st.selectbox(
        "Subject",
        subjects,
        format_func=lambda item: item.name,
        key="aoi_subject",
    )
    students = list(session.scalars(
        select(Student).where(
            Student.school_id == sid,
            Student.class_id == selected_class.id,
            Student.status == "Active",
        ).order_by(Student.full_name)
    ).all())
    if stream_id is not None:
        students = [item for item in students if item.stream_id == stream_id]
    if not students:
        st.info("No active students match the selected filters.")
        return

    existing_assessments = list(session.scalars(select(AOIAssessment).where(
        AOIAssessment.school_id == sid,
        AOIAssessment.student_id.in_([student.id for student in students]),
        AOIAssessment.year == selected_year.name,
        AOIAssessment.term == selected_term.name,
        AOIAssessment.subject == selected_subject.name,
    )).all())
    assessments_by_student = {item.student_id: item for item in existing_assessments}
    existing_max = next(
        (float(item.max_score) for item in existing_assessments if item.max_score),
        20.0,
    )
    c1, c2 = st.columns(2)
    with c1:
        aoi_title = st.text_input(
            "AOI title",
            value=next(
                (item.aoi_title for item in existing_assessments if item.aoi_title),
                "",
            ),
            key=f"aoi_title_{selected_class.id}_{selected_subject.id}_{selected_term.id}",
        )
        max_score = st.number_input(
            "Maximum AOI score",
            min_value=1.0,
            max_value=100.0,
            value=existing_max,
            step=1.0,
            key=f"aoi_max_{selected_class.id}_{selected_subject.id}_{selected_term.id}",
        )
    with c2:
        st.caption("Leave a score blank to leave that learner’s existing AOI score unchanged.")

    aoi_rows = []
    for student in students:
        assessment = assessments_by_student.get(student.id)
        aoi_rows.append({
            "Student": student.full_name,
            "Admission No.": student.admission_no,
            "AOI Score": float(assessment.score_obtained) if assessment else None,
            "Remark": assessment.remark if assessment else "",
        })
    aoi_df = pd.DataFrame(aoi_rows, columns=["Student", "Admission No.", "AOI Score", "Remark"])
    matrix_key = f"{selected_class.id}_{stream_id or 'all'}_{selected_subject.id}_{selected_year.id}_{selected_term.id}"
    review_key = f"aoi_matrix_review_{matrix_key}"
    edited_aoi = st.data_editor(
        aoi_df,
        hide_index=True,
        num_rows="fixed",
        width="stretch",
        disabled=["Student", "Admission No."],
        column_config={
            "AOI Score": st.column_config.NumberColumn(
                f"AOI Score (max {max_score:g})",
                min_value=0,
                max_value=float(max_score),
                step=.5,
                required=False,
            ),
            "Remark": st.column_config.TextColumn("Remark", max_chars=500),
        },
        key=f"aoi_matrix_editor_{matrix_key}",
    )
    current_aoi_signature = (
        f"{edited_aoi.to_json(orient='split', date_format='iso')}|"
        f"{float(max_score):g}|{aoi_title.strip()}"
    )
    review = st.session_state.get(review_key)
    if review and review["signature"] != current_aoi_signature:
        st.session_state.pop(review_key, None)
        review = None
    review_clicked = st.button(
        "Review AOI scores",
        type="primary",
        key=f"review_aoi_matrix_{matrix_key}",
    )
    if review_clicked:
        reviewed = {}
        preview_rows = []
        validation_error = None
        for index, student in enumerate(students):
            score = edited_aoi.iloc[index]["AOI Score"]
            remark = edited_aoi.iloc[index]["Remark"]
            if pd.isna(score):
                preview_score = ""
            else:
                try:
                    score = float(score)
                except (TypeError, ValueError):
                    validation_error = f"{student.full_name}: AOI score must be numeric."
                    break
                if score < 0 or score > float(max_score):
                    validation_error = f"{student.full_name}: AOI score must be between 0 and {float(max_score):g}."
                    break
                reviewed[student.id] = {"score": score, "remark": "" if pd.isna(remark) else str(remark)}
                preview_score = score
            preview_rows.append({
                "Student": student.full_name,
                "Admission No.": student.admission_no,
                "AOI Score": preview_score,
                "Remark": "" if pd.isna(remark) else str(remark),
            })
        if validation_error:
            st.error(validation_error)
        elif not reviewed:
            st.error("Enter at least one AOI score before reviewing.")
        else:
            st.session_state[review_key] = {
                "scores": reviewed,
                "rows": preview_rows,
                "signature": current_aoi_signature,
            }

    review = st.session_state.get(review_key)
    if review:
        st.subheader("Review before saving")
        st.caption(f"{aoi_title or 'AOI'} · maximum score {float(max_score):g}")
        st.dataframe(pd.DataFrame(review["rows"]), hide_index=True, width="stretch")
        if st.button("Save reviewed AOI scores", type="primary", key=f"save_aoi_matrix_{matrix_key}"):
            try:
                count = save_aoi_assessment_matrix(
                    session,
                    sid,
                    selected_class.id,
                    selected_class.name,
                    selected_subject.name,
                    selected_year.name,
                    selected_term.name,
                    max_score,
                    aoi_title,
                    review["scores"],
                    user["id"],
                )
                st.session_state.pop(review_key, None)
                changes_saved(f"AOI scores for {count} student(s) were saved.")
                st.rerun()
            except Exception as exc:
                session.rollback()
                st.error(str(exc))

    assessments = existing_assessments
    if assessments:
        student_map = {item.id: item for item in students}
        export_rows = [{
            "Student": student_map[item.student_id].full_name,
            "Admission No.": student_map[item.student_id].admission_no,
            "AOI": item.aoi_title or "—",
            "Score": f"{item.score_obtained:g}/{item.max_score:g}",
            "Percentage": f"{item.score_obtained / item.max_score * 100:.1f}%",
            "Remark": item.remark or "",
            "Evidence": "Yes" if item.evidence_path else "No",
        } for item in assessments]
        st.subheader("AOI marksheet")
        st.dataframe(pd.DataFrame(export_rows), hide_index=True, width="stretch")
        excel = dataframe_excel_bytes(pd.DataFrame(export_rows), "AOI Marks")
        st.download_button(
            "Download AOI Excel",
            excel,
            f"{selected_class.name}_{selected_subject.name}_AOI_{selected_term.name}_{selected_year.name}.xlsx",
            "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            key="download_aoi_excel",
        )
    if assessments:
        with st.expander("Attach evidence to a saved AOI assessment"):
            student_options = {
                f"{item.admission_no} — {item.full_name}": item for item in students
            }
            evidence_student = st.selectbox(
                "Student",
                list(student_options),
                key=f"aoi_evidence_student_{matrix_key}",
            )
            evidence_file = st.file_uploader(
                "AOI evidence",
                type=["jpg", "jpeg", "png", "pdf"],
                key=f"aoi_evidence_upload_{matrix_key}",
            )
            if st.button("Upload AOI evidence", key=f"upload_aoi_evidence_{matrix_key}"):
                assessment = assessments_by_student.get(evidence_student.id)
                if not assessment:
                    st.error("Save an AOI score for this student before attaching evidence.")
                elif not evidence_file:
                    st.error("Select an AOI evidence file.")
                else:
                    try:
                        upload_aoi_evidence(
                            session, sid, assessment.id, evidence_file.getvalue(),
                            evidence_file.name, user["id"],
                        )
                        changes_saved("AOI evidence was uploaded.")
                        st.rerun()
                    except Exception as exc:
                        st.error(str(exc))


def render_attendance(user, school):
    sid = school.id
    role = user["role"]
    hero("Student attendance", "Select the assigned teacher and subject, then tick present students", "📍")
    assignments = school_rows(TeachingAssignment, sid)
    if role in {"Teacher", "Class Teacher"}:
        assignments = [item for item in assignments if item.teacher_id == user["id"]]
    if not assignments:
        st.info("No teaching assignments are configured for this account.")
        return

    assigned_class_ids = {item.class_id for item in assignments}
    classes = [
        item for item in school_rows(ClassRoom, sid, ClassRoom.name)
        if item.id in assigned_class_ids
    ]
    c1, c2, c3 = st.columns(3)
    with c1:
        classroom = st.selectbox(
            "Class",
            classes,
            format_func=lambda item: item.name,
            key="attendance_class",
        )
    class_assignments = [item for item in assignments if item.class_id == classroom.id]
    teacher_ids = {item.teacher_id for item in class_assignments}
    teachers = [
        item for item in school_rows(User, sid, User.full_name)
        if item.id in teacher_ids and item.is_active
    ]
    with c2:
        teacher = st.selectbox(
            "Assigned teacher",
            teachers,
            format_func=lambda item: item.full_name,
            key=f"attendance_teacher_{classroom.id}",
        )
    teacher_assignments = [
        item for item in class_assignments if item.teacher_id == teacher.id
    ]
    subject_ids = {item.subject_id for item in teacher_assignments}
    subjects = [
        item for item in school_rows(Subject, sid, Subject.name)
        if item.id in subject_ids and item.active
    ]
    with c3:
        subject = st.selectbox(
            "Assigned subject",
            subjects,
            format_func=lambda item: item.name,
            key=f"attendance_subject_{classroom.id}_{teacher.id}",
        )
    if role in {"Teacher", "Class Teacher"} and teacher.id != user["id"]:
        st.error("You can only record attendance for your own assigned lessons.")
        return
    day = st.date_input("Attendance date", value=date.today(), key="attendance_date")
    students = list(session.scalars(select(Student).where(
        Student.school_id == sid,
        Student.class_id == classroom.id,
        Student.status == "Active",
    ).order_by(Student.full_name)).all())
    if not students:
        st.info("No active students are in this class.")
        return

    existing_attendance = {
        row.student_id: row for row in session.scalars(select(Attendance).where(
            Attendance.school_id == sid,
            Attendance.attendance_date == day,
            Attendance.student_id.in_([student.id for student in students]),
        )).all()
    }
    attendance_df = pd.DataFrame([{
        "Student": student.full_name,
        "Admission No.": student.admission_no,
        "Present": (
            existing_attendance[student.id].status != "Absent"
            if student.id in existing_attendance else True
        ),
        "Remarks": (
            existing_attendance[student.id].remarks or ""
            if student.id in existing_attendance else ""
        ),
    } for student in students], columns=["Student", "Admission No.", "Present", "Remarks"])
    register_key = f"{classroom.id}_{teacher.id}_{subject.id}_{day}"
    with st.form(f"attendance_register_{register_key}"):
        edited_attendance = st.data_editor(
            attendance_df,
            width="stretch",
            hide_index=True,
            disabled=["Student", "Admission No."],
            num_rows="fixed",
            column_config={
                "Present": st.column_config.CheckboxColumn("Present", default=True),
                "Remarks": st.column_config.TextColumn("Remarks", max_chars=250),
            },
            key=f"attendance_editor_{register_key}",
        )
        save_clicked = st.form_submit_button("Save attendance register", type="primary")
    if save_clicked:
        try:
            attendance_rows = {}
            for index, student in enumerate(students):
                row = edited_attendance.iloc[index]
                present = row["Present"]
                if pd.isna(present) or not isinstance(present, bool):
                    raise ValueError(f"Set present or absent for {student.full_name}.")
                attendance_rows[student.id] = {
                    "present": present,
                    "remarks": "" if pd.isna(row["Remarks"]) else str(row["Remarks"]),
                }
            count = save_attendance_register(
                session,
                sid,
                classroom.id,
                subject.id,
                teacher.id,
                day,
                attendance_rows,
                user["id"],
            )
            changes_saved(f"Attendance for {count} students was saved.")
        except Exception as exc:
            session.rollback()
            st.error(str(exc))

    section("📈 Attendance history")
    records = list(session.scalars(
        select(Attendance)
        .join(Student, Attendance.student_id == Student.id)
        .where(
            Attendance.school_id == sid,
            Student.class_id == classroom.id,
        )
        .order_by(desc(Attendance.attendance_date))
        .limit(250)
    ).all())
    if records:
        rows = [{
            "Date": item.attendance_date,
            "Student": session.get(Student, item.student_id).full_name,
            "Status": item.status,
            "Remarks": item.remarks or "",
        } for item in records]
        st.dataframe(pd.DataFrame(rows), width="stretch", hide_index=True)


def _student_report_data(
    school, student, year, term, report_type, subjects, include_finance=False,
):
    sid=school.id
    classroom=session.get(ClassRoom,student.class_id) if student.class_id else None
    framework=resolve_grading_framework(classroom) if classroom else "General"
    is_secondary=bool(classroom and (
        "lower secondary" in (classroom.level or "").casefold()
        or "upper secondary" in (classroom.level or "").casefold()
        or re.search(r"\bS\.?\s*[1-6]\b",classroom.name,re.IGNORECASE)
    ))
    grading_scale=get_grading_scale(session,sid,framework)
    enrollments=list(session.scalars(select(StudentSubject).where(
        StudentSubject.school_id==sid,
        StudentSubject.student_id==student.id,
    )).all())
    assigned_subject_ids={enrollment.subject_id for enrollment in enrollments}
    assigned_categories={
        enrollment.subject_id:enrollment.category for enrollment in enrollments
    }
    if assigned_subject_ids:
        subjects=[subject for subject in subjects if subject.id in assigned_subject_ids]
    subject_ids=[subject.id for subject in subjects]

    sheets=[]
    if classroom and subject_ids:
        sheets=list(session.scalars(select(MarkSheet).where(
            MarkSheet.school_id==sid,
            MarkSheet.year_id==year.id,
            MarkSheet.term_id==term.id,
            MarkSheet.class_id==classroom.id,
            MarkSheet.subject_id.in_(subject_ids),
            MarkSheet.status=="Confirmed",
        )).all())
    sheet_map={(sheet.subject_id,sheet.assessment):sheet for sheet in sheets}
    sheet_ids=[sheet.id for sheet in sheets]
    marks_by_sheet={
        mark.sheet_id:mark for mark in session.scalars(select(Mark).where(
            Mark.sheet_id.in_(sheet_ids) if sheet_ids else Mark.sheet_id==-1,
            Mark.student_id==student.id,
        )).all()
    }
    comments_by_subject={}
    if classroom and subject_ids:
        comments_by_subject={
            comment.subject_id:comment.comment
            for comment in session.scalars(select(ClassTeacherComment).where(
                ClassTeacherComment.school_id==sid,
                ClassTeacherComment.student_id==student.id,
                ClassTeacherComment.year_id==year.id,
                ClassTeacherComment.term_id==term.id,
                ClassTeacherComment.class_id==classroom.id,
                ClassTeacherComment.subject_id.in_(subject_ids),
            )).all()
        }
    teacher_ids={sheet.teacher_id for sheet in sheets}
    teachers={
        teacher.id:teacher
        for teacher in session.scalars(select(User).where(
            User.id.in_(teacher_ids) if teacher_ids else User.id==-1,
        )).all()
    }
    rows=[]
    for subject in subjects:
        row={
            "subject":subject.name,
            "category":assigned_categories.get(subject.id,""),
            "BOT":None,
            "Midterm":None,
            "EOT":None,
            "final":None,
            "grade":"—",
            "grade_descriptor":"",
            "teacher_initials":"",
            "teacher_comment":comments_by_subject.get(subject.id,""),
        }
        for assessment in ASSESSMENTS:
            sheet=sheet_map.get((subject.id,assessment))
            mark=marks_by_sheet.get(sheet.id) if sheet else None
            row[assessment]=mark.score if mark else None
        selected_assessment=(
            "Midterm" if "midterm" in report_type.casefold()
            else "BOT" if "beginning" in report_type.casefold()
            else "EOT"
        )
        selected_sheet=sheet_map.get((subject.id,selected_assessment))
        if selected_sheet:
            teacher=teachers.get(selected_sheet.teacher_id)
            if teacher:
                row["teacher_initials"]="".join(
                    part[0].upper() for part in teacher.full_name.split() if part
                )[:4]

        if report_type=="Midterm Progress Report":
            grade_value=row["Midterm"]
        elif report_type=="Beginning of Term Report":
            grade_value=row["BOT"]
        else:
            if is_secondary:
                grade_value=row["EOT"]
            else:
                final, _=final_subject_mark(
                    session,sid,student.id,year.id,term.id,classroom.id,subject.id,
                ) if classroom else (None,{})
                row["final"]=final
                grade_value=final
        row["grade"],row["grade_descriptor"]=grade(grade_value,grading_scale)
        if assigned_subject_ids or any(row[assessment] is not None for assessment in ASSESSMENTS) or row["teacher_comment"]:
            rows.append(row)

    class_position=None
    class_size=None
    if classroom and rows:
        roster=list(session.scalars(select(Student).where(
            Student.school_id==sid,
            Student.class_id==classroom.id,
            Student.status=="Active",
        ).order_by(Student.full_name)).all())
        class_size=len(roster)
        report_subject_ids={subject.id for subject in subjects}
        assessment=(
            "Midterm" if "midterm" in report_type.casefold()
            else "BOT" if "beginning" in report_type.casefold()
            else "EOT"
        )
        result_rows=list(session.execute(select(
            Mark.student_id,MarkSheet.subject_id,Mark.score,
        ).join(MarkSheet,Mark.sheet_id==MarkSheet.id).where(
            MarkSheet.school_id==sid,
            MarkSheet.year_id==year.id,
            MarkSheet.term_id==term.id,
            MarkSheet.class_id==classroom.id,
            MarkSheet.assessment==assessment,
            MarkSheet.status=="Confirmed",
            MarkSheet.subject_id.in_(report_subject_ids),
            Mark.score.is_not(None),
        )).all()) if report_subject_ids else []
        scores_by_student={}
        for result_student_id,subject_id,score in result_rows:
            scores_by_student.setdefault(result_student_id,{})[subject_id]=float(score)
        class_student_ids=[student_record.id for student_record in roster]
        class_enrollments=list(session.scalars(select(StudentSubject).where(
            StudentSubject.school_id==sid,
            StudentSubject.student_id.in_(class_student_ids) if class_student_ids else StudentSubject.student_id==-1,
        )).all())
        subjects_by_student={}
        for enrollment in class_enrollments:
            subjects_by_student.setdefault(enrollment.student_id,set()).add(enrollment.subject_id)
        rank_values=[]
        for student_record in roster:
            candidate_subjects=report_subject_ids.intersection(
                subjects_by_student.get(student_record.id,report_subject_ids)
            )
            marks=[
                score for subject_id,score in scores_by_student.get(student_record.id,{}).items()
                if subject_id in candidate_subjects
            ]
            if marks:
                rank_values.append((student_record.id,sum(marks)/len(marks),student_record.full_name))
        rank_values.sort(key=lambda item:(-item[1],item[2].casefold()))
        previous_score=None
        current_rank=None
        for index,(student_id,score,_) in enumerate(rank_values):
            if previous_score is None or score!=previous_score:
                current_rank=index+1
            if student_id==student.id:
                class_position=current_rank
                break
            previous_score=score

    return {
        "rows":rows,
        "class_name":classroom.name if classroom else None,
        "class_level":classroom.level if classroom else None,
        "class_position":class_position,
        "class_size":class_size,
        "fee_balance":student_balance(
            session,sid,student.id,year.id,term.id,
        )["balance"] if include_finance else None,
        "photo_path":student_photo_path(student),
    }


def render_reports(user, school):
    sid=school.id; role=user["role"]
    hero("Reports & print centre", "Generate learner progress reports and export registers", "🖨️")
    years=school_rows(AcademicYear,sid,AcademicYear.name)
    terms=school_rows(Term,sid,Term.number)
    students=school_rows(Student,sid,Student.full_name)
    classes=school_rows(ClassRoom,sid,ClassRoom.name)
    streams=school_rows(Stream,sid,Stream.name)
    subjects=[subject for subject in school_rows(Subject,sid,Subject.name) if subject.active]
    if role=="Parent":
        links=school_rows(ParentStudent,sid)
        child_ids={link.student_id for link in links if link.parent_id==user["id"]}
        students=[student for student in students if student.id in child_ids]
    elif role in {"Teacher","Class Teacher"}:
        assignments=school_rows(TeachingAssignment,sid)
        class_ids={assignment.class_id for assignment in assignments if assignment.teacher_id==user["id"]}
        students=[student for student in students if student.class_id in class_ids]
        classes=[classroom for classroom in classes if classroom.id in class_ids]
    if not students:
        st.info("No linked students are available for report generation.")
        return
    individual_tab,bulk_tab=st.tabs(
        ["Individual report","Bulk class PDF"],
        key=f"reports_tabs_{sid}_{user['id']}",
        on_change="rerun",
    )
    report_types=["Midterm Progress Report","Beginning of Term Report","End of Term Report"]
    if years and terms:
        with individual_tab:
            with st.form("report_form"):
                a,b,c=st.columns(3)
                with a:
                    student_label=st.selectbox(
                        "Student",[f"{student.admission_no} — {student.full_name}" for student in students],
                    )
                    year_label=st.selectbox("Academic year",[year.name for year in years])
                with b:
                    term_label=st.selectbox(
                        "Term",[f"{term.name} — {next((year.name for year in years if year.id==term.year_id),'')}" for term in terms],
                    )
                    report_type=st.selectbox("Report type",report_types)
                with c:
                    comments=st.text_area("Class teacher comment",height=90)
                generate=st.form_submit_button("Generate PDF report",type="primary")
            if generate:
                student=next(
                    student for student in students
                    if f"{student.admission_no} — {student.full_name}"==student_label
                )
                year=next(year for year in years if year.name==year_label)
                term=next(
                    term for term in terms
                    if f"{term.name} — {next((year.name for year in years if year.id==term.year_id),'')}"==term_label
                )
                if term.year_id!=year.id:
                    st.error("The selected term does not belong to the selected academic year.")
                else:
                    try:
                        data=_student_report_data(
                            school,student,year,term,report_type,subjects,
                            include_finance=role in {"Headteacher","Parent"},
                        )
                        if not data["rows"]:
                            st.warning("No confirmed marks were found for this student and assessment period.")
                        else:
                            pdf=report_card_pdf(
                                school,student,year.name,term.name,data["rows"],
                                report_type,comments,
                                photo_path=data["photo_path"],
                                class_name=data["class_name"],
                                class_level=data["class_level"],
                                class_position=data["class_position"],
                                class_size=data["class_size"],
                                fee_balance=data["fee_balance"],
                            )
                            st.download_button(
                                "⬇ Download student report (PDF)",pdf,
                                f"{student.admission_no}_{report_type.replace(' ','_')}.pdf",
                                "application/pdf",
                            )
                            st.success("Report generated. Midterm reports use confirmed midterm scores.")
                    except (FileNotFoundError,ValueError,OSError) as exc:
                        st.error(str(exc))
        with bulk_tab:
            if role=="Parent":
                st.info("Bulk class reports are available to school staff only.")
            else:
                _,bulk_students=select_class_stream_students(
                    classes,streams,[student for student in students if student.status=="Active"],
                    "bulk_reports",active_only=True,
                )
                year_label=st.selectbox(
                    "Academic year",[year.name for year in years],key="bulk_report_year",
                )
                term_label=st.selectbox(
                    "Term",[f"{term.name} — {next((year.name for year in years if year.id==term.year_id),'')}" for term in terms],
                    key="bulk_report_term",
                )
                bulk_type=st.selectbox("Report type",report_types,key="bulk_report_type")
                bulk_comments=st.text_area("Shared class teacher comment (optional)",key="bulk_report_comment")
                if st.button(
                    f"Generate PDF for {len(bulk_students)} students",
                    type="primary",disabled=not bulk_students,key="generate_bulk_reports",
                ):
                    year=next(year for year in years if year.name==year_label)
                    term=next(
                        term for term in terms
                        if f"{term.name} — {next((year.name for year in years if year.id==term.year_id),'')}"==term_label
                    )
                    if term.year_id!=year.id:
                        st.error("The selected term does not belong to the selected academic year.")
                    else:
                        try:
                            reports=[]
                            for student in bulk_students:
                                data=_student_report_data(
                                    school,student,year,term,bulk_type,subjects,
                                    include_finance=role=="Headteacher",
                                )
                                reports.append({
                                    "student":student,
                                    "year_name":year.name,
                                    "term_name":term.name,
                                    "rows":data["rows"],
                                    "report_type":bulk_type,
                                    "comments":bulk_comments,
                                    **{key:value for key,value in data.items() if key!="rows"},
                                })
                            pdf=report_cards_pdf(school,reports)
                            st.download_button(
                                "⬇ Download bulk class reports (PDF)",pdf,
                                f"{year.name}_{term.name}_{bulk_type.replace(' ','_')}.pdf",
                                "application/pdf",
                            )
                            st.success(
                                f"Generated {len(reports)} portrait pages, one per selected student."
                            )
                        except (FileNotFoundError,ValueError,OSError) as exc:
                            st.error(str(exc))
    with st.expander("Export school student register (Excel)"):
        if role in {"Headteacher","Deputy Headteacher","Bursar","Class Teacher"}:
            df=pd.DataFrame([{
                "Admission No.":student.admission_no,
                "Student":student.full_name,
                "Class":next((classroom.name for classroom in classes if classroom.id==student.class_id),""),
                "Status":student.status,
            } for student in students])
            st.download_button(
                "Download Excel register",dataframe_excel_bytes(df,"Student Register"),
                "student_register.xlsx",
            )


def render_announcements(user, school):
    sid=school.id
    hero("School notices", "Keep families and school teams informed", "📣")
    if user["role"] in {"Headteacher","Deputy Headteacher","Director of Studies"}:
        with st.expander("＋ Publish announcement",expanded=True):
            with st.form("announcement_form"):
                title=st.text_input("Announcement title"); body=st.text_area("Message",height=130); audience=st.selectbox("Audience",["All","Parents","Teachers","Students"]); ok=st.form_submit_button("Publish",type="primary")
            if ok:
                try:
                    create_announcement(session,sid,title,body,audience,user["id"])
                    changes_saved("Announcement was published.")
                except Exception as exc: st.error(str(exc))
    notices=list(session.scalars(select(Announcement).where(Announcement.school_id==sid,Announcement.active.is_(True)).order_by(desc(Announcement.created_at))).all())
    if user["role"]=="Parent": notices=[n for n in notices if n.audience in {"All","Parents","Students"}]
    if notices:
        for n in notices:
            with st.container(border=True):
                st.markdown(f"**{n.title}** <span class='pill'>{n.audience}</span>",unsafe_allow_html=True); st.write(n.body); st.caption(f"Published {n.created_at.strftime('%d %b %Y at %H:%M')}")
    else: st.info("No current announcements.")


def render_parent_portal(user, school):
    sid=school.id
    hero("Family portal", "Your children's learning, school requirements and fee accounts", "👪")
    links=list(session.scalars(select(ParentStudent).where(ParentStudent.school_id==sid,ParentStudent.parent_id==user["id"])).all())
    children=[session.get(Student,l.student_id) for l in links]
    children=[c for c in children if c]
    if not children:
        st.warning("No child has been linked to this parent account yet. Please contact the school office."); return
    selected=st.selectbox("Choose child",[f"{c.admission_no} — {c.full_name}" for c in children])
    child=next(c for c in children if f"{c.admission_no} — {c.full_name}"==selected)
    cl=session.get(ClassRoom,child.class_id) if child.class_id else None
    a,b,c=st.columns(3)
    with a: metric("Student",child.full_name,"Learner profile","🎒")
    with b: metric("Class",cl.name if cl else "Not assigned","Current enrolment","🏫")
    balance=student_balance(session,sid,child.id)
    with c: metric("Total outstanding",money(balance["balance"]),"Across recorded charges","💳")
    tabs=st.tabs(
        ["Fees","Requirements","Attendance","Results"],
        key=f"parent_portal_tabs_{sid}_{user['id']}",
        on_change="rerun",
    )
    with tabs[0]:
        st.write("**Fee account summary**")
        x,y,z=st.columns(3)
        with x: metric("Charges",money(balance["charges"]))
        with y: metric("Payments",money(balance["payments"]))
        with z: metric("Outstanding",money(balance["balance"]))
        payments=list(session.scalars(select(FeePayment).where(FeePayment.school_id==sid,FeePayment.student_id==child.id,FeePayment.is_reversed.is_(False)).order_by(desc(FeePayment.created_at))).all())
        st.dataframe(pd.DataFrame([{"Receipt":p.receipt_no,"Date":p.created_at.date(),"Amount":money(p.amount),"Method":p.method} for p in payments]),width="stretch",hide_index=True)
    with tabs[1]:
        reqs=school_rows(Requirement,sid); subs=school_rows(RequirementSubmission,sid)
        relevant=[r for r in reqs if r.class_id==child.class_id]
        rows=[]
        for r in relevant:
            sub=next((s for s in subs if s.requirement_id==r.id and s.student_id==child.id),None)
            rows.append({"Item":r.name,"Required":f"{r.quantity:g} {r.unit}","Received":sub.quantity_received if sub else 0,"Status":sub.status if sub else "Pending"})
        st.dataframe(pd.DataFrame(rows),width="stretch",hide_index=True) if rows else st.info("No requirements have been set for this class.")
    with tabs[2]:
        attend=list(session.scalars(select(Attendance).where(Attendance.school_id==sid,Attendance.student_id==child.id).order_by(desc(Attendance.attendance_date)).limit(100)).all())
        st.dataframe(pd.DataFrame([{"Date":a.attendance_date,"Status":a.status,"Remarks":a.remarks or ""} for a in attend]),width="stretch",hide_index=True) if attend else st.info("No attendance records are available.")
    with tabs[3]:
        st.info("Download official midterm and end-of-term reports from the Reports section of the parent portal navigation.")


def render_audit(user, school):
    hero("Audit trail", "A chronological record of important school and financial activity", "🛡️")
    logs=list(session.scalars(select(AuditLog).where(AuditLog.school_id==school.id).order_by(desc(AuditLog.created_at)).limit(500)).all())
    rows=[]
    for log in logs:
        actor=session.get(User,log.user_id) if log.user_id else None
        rows.append({"Date/time":log.created_at.strftime('%d %b %Y %H:%M:%S'),"User":actor.full_name if actor else "System","Action":log.action,"Entity":log.entity,"Record":log.entity_id or "—","Details":log.details or ""})
    st.dataframe(pd.DataFrame(rows),width="stretch",hide_index=True)
    if rows: st.download_button("Download audit log (Excel)",dataframe_excel_bytes(pd.DataFrame(rows),"Audit"),"school_audit_log.xlsx")


def render_platform_schools(user):
    hero("Schools & platform billing", "Manage institution registrations, subscriptions and platform payments", "🌐")
    schools=list(session.scalars(select(School).order_by(School.name)).all())
    with st.expander("＋ Create subscription plan"):
        with st.form("plan_form"):
            a,b,c=st.columns(3)
            with a: name=st.text_input("Plan name",placeholder="Standard Annual")
            with b: price=st.number_input("Price (UGX)",min_value=0.0,step=100000.0)
            with c: days=st.number_input("Duration (days)",min_value=1,value=365,step=30)
            maxs=st.number_input("Maximum students",min_value=1,value=500,step=50)
            ok=st.form_submit_button("Create plan")
        if ok:
            try:
                session.add(SubscriptionPlan(name=name.strip(),price=price,duration_days=int(days),max_students=int(maxs))); session.commit(); changes_saved("Subscription plan was created.")
            except Exception as exc: st.error(str(exc))
    plans=list(session.scalars(select(SubscriptionPlan).where(SubscriptionPlan.active.is_(True))).all())
    if plans:
        st.dataframe(pd.DataFrame([{"Plan":p.name,"Price":money(p.price),"Duration (days)":p.duration_days,"Maximum students":p.max_students} for p in plans]),width="stretch",hide_index=True)
    if schools:
        smap={f"{s.name} (ID {s.id})":s.id for s in schools}
        with st.expander("Edit registered school details"):
            profile_label=st.selectbox("School to edit",list(smap),key="profile_school")
            profile_school=session.get(School,smap[profile_label])
            current_logo=school_logo_path(profile_school)
            if current_logo:
                st.image(str(current_logo),width=72)
            with st.form(f"school_profile_form_{profile_school.id}"):
                name=st.text_input("Official school name",value=profile_school.name)
                a,b=st.columns(2)
                with a:
                    registration_number=st.text_input(
                        "School registration number",
                        value=profile_school.registration_number or "",
                    )
                    po_box=st.text_input("P.O. Box",value=profile_school.po_box or "")
                    district=st.text_input("District",value=profile_school.district or "")
                    address=st.text_input("Physical address",value=profile_school.address or "")
                    phone=st.text_input("School telephone",value=profile_school.phone or "")
                with b:
                    uneb_center_number=st.text_input(
                        "UNEB centre number",
                        value=profile_school.uneb_center_number or "",
                    )
                    email=st.text_input("Official email",value=profile_school.email or "")
                    region=st.text_input("Region",value=profile_school.region or "")
                    school_type=st.text_input("School type",value=profile_school.school_type or "")
                    ownership=st.text_input("Ownership",value=profile_school.ownership or "")
                education_levels=st.text_input(
                    "Education levels",value=profile_school.education_levels or "",
                )
                new_logo=st.file_uploader(
                    "Replace school badge/logo (optional)",
                    type=["png","jpg","jpeg"],
                    key=f"school_profile_logo_{profile_school.id}",
                )
                save_profile=st.form_submit_button("Save school details",type="primary")
            if save_profile:
                saved_logo=None
                try:
                    logo_path=profile_school.logo_path
                    if new_logo:
                        logo_path,saved_logo=save_school_logo(new_logo.getvalue())
                    update_school_profile(session,profile_school.id,{
                        "name":name,
                        "registration_number":registration_number,
                        "po_box":po_box,
                        "uneb_center_number":uneb_center_number,
                        "district":district,
                        "address":address,
                        "phone":phone,
                        "email":email,
                        "region":region,
                        "school_type":school_type,
                        "ownership":ownership,
                        "education_levels":education_levels,
                        "logo_path":logo_path,
                    },user["id"])
                    changes_saved(f"Details for {name.strip()} were updated.")
                except Exception as exc:
                    if saved_logo and saved_logo.exists():
                        saved_logo.unlink()
                    st.error(str(exc))
        with st.expander("Manage school status"):
            with st.form("school_status_form"):
                chosen=st.selectbox("School",list(smap)); status=st.selectbox("Set status",["Active","Suspended","Inactive"]); ok=st.form_submit_button("Update school status")
            if ok:
                s=session.get(School,smap[chosen]); s.status=status; session.commit(); audit_event(user,"SCHOOL_STATUS_CHANGED","School",s.id,status); changes_saved("School status was updated.")
        with st.expander("Assign / renew a school subscription"):
            if plans:
                with st.form("subscription_form"):
                    school_name=st.selectbox("School",list(smap),key="subscription_school"); plan_name=st.selectbox("Plan",[p.name for p in plans]); start=st.date_input("Start date",value=date.today()); ok=st.form_submit_button("Create subscription")
                if ok:
                    plan=next(p for p in plans if p.name==plan_name); expiry=start+timedelta(days=plan.duration_days)
                    sub=Subscription(school_id=smap[school_name],plan_id=plan.id,start_date=start,end_date=expiry,status="Active",amount_due=plan.price)
                    session.add(sub); session.commit(); audit_event(user,"SUBSCRIPTION_CREATED","Subscription",sub.id,plan_name); changes_saved(f"Subscription was created until {expiry}.")
            else: st.info("Create a subscription plan first.")
        subscriptions=list(session.scalars(select(Subscription).order_by(desc(Subscription.start_date))).all())
        if subscriptions:
            st.dataframe(pd.DataFrame([{"School":session.get(School,x.school_id).name,"Plan":session.get(SubscriptionPlan,x.plan_id).name,"Start":x.start_date,"End":x.end_date,"Status":x.status,"Amount due":money(x.amount_due)} for x in subscriptions]),width="stretch",hide_index=True)
            with st.expander("Record platform subscription payment"):
                with st.form("platform_payment_form"):
                    sub_label=st.selectbox("Subscription",[f"{session.get(School,x.school_id).name} · {session.get(SubscriptionPlan,x.plan_id).name} · ends {x.end_date}" for x in subscriptions]); pamount=st.number_input("Amount received (UGX)",min_value=0.0,step=50000.0); pref=st.text_input("Payment reference"); paid_on=st.date_input("Date paid",value=date.today()); ok=st.form_submit_button("Record platform payment")
                if ok:
                    sub=subscriptions[[f"{session.get(School,x.school_id).name} · {session.get(SubscriptionPlan,x.plan_id).name} · ends {x.end_date}" for x in subscriptions].index(sub_label)]
                    pp=PlatformPayment(school_id=sub.school_id,subscription_id=sub.id,amount=pamount,reference=pref,paid_on=paid_on,recorded_by=user["id"]); session.add(pp); session.commit(); audit_event(user,"PLATFORM_PAYMENT_RECORDED","PlatformPayment",pp.id,pref); changes_saved("Platform payment was recorded.")
    else: st.info("No school registrations are available yet.")
    section("All registered schools")
    st.dataframe(pd.DataFrame([{"School":s.name,"District":s.district or "—","Phone":s.phone or "—","Type":s.school_type,"Status":s.status,"Created":s.created_at.date()} for s in schools]),width="stretch",hide_index=True)
    school_badges=[
        (school,school_logo_path(school))
        for school in schools
        if school_logo_path(school)
    ]
    if school_badges:
        st.caption("Registered school badges")
        badge_columns=st.columns(min(4,len(school_badges)))
        for index,(school,logo_path) in enumerate(school_badges):
            with badge_columns[index % len(badge_columns)]:
                st.image(str(logo_path),width=64)
                st.caption(school.name)


def render_platform_audit(user):
    hero("Platform audit", "Administrative events across the multi-school platform", "🔐")
    logs=list(session.scalars(select(AuditLog).order_by(desc(AuditLog.created_at)).limit(500)).all())
    rows=[]
    for l in logs:
        u=session.get(User,l.user_id) if l.user_id else None; s=session.get(School,l.school_id) if l.school_id else None
        rows.append({"Date/time":l.created_at,"School":s.name if s else "Platform","User":u.full_name if u else "System","Action":l.action,"Entity":l.entity,"Details":l.details or ""})
    st.dataframe(pd.DataFrame(rows),width="stretch",hide_index=True)



def render_backup(user):
    hero("Backup & settings", "Create a consistent SQLite database snapshot before maintenance or upgrades", "🗄️")
    st.warning("Store downloaded backups in a separate, access-controlled location. A backup contains confidential student, parent and financial data.")
    if st.button("Create database backup", type="primary"):
        try:
            path = create_sqlite_backup()
            st.session_state.last_backup_path = str(path)
            st.success(f"Backup created: {path.name}")
        except Exception as exc:
            st.error(str(exc))
    backup_path = st.session_state.get("last_backup_path")
    if backup_path and Path(backup_path).exists():
        st.download_button("⬇ Download latest backup", Path(backup_path).read_bytes(), Path(backup_path).name, "application/octet-stream")
    st.caption("Automatic restore is intentionally not enabled in this prototype. To restore, stop Streamlit, copy a verified backup over school.db, then restart the app. Test on a copy first.")

def main():
    if "user" not in st.session_state:
        login_screen(); return
    user=st.session_state.user
    if user.get("must_change_password"):
        st.title("🔐 Change your temporary password")
        with st.form("force_password_change"):
            p1=st.text_input("New password",type="password"); p2=st.text_input("Confirm new password",type="password"); ok=st.form_submit_button("Update password",type="primary")
        if ok:
            try:
                if p1!=p2: raise ValueError("Passwords do not match.")
                change_password(session,user["id"],p1); st.session_state.user["must_change_password"]=False; changes_saved("Password was changed.")
            except Exception as exc: st.error(str(exc))
        return
    with st.sidebar:
        sidebar_school = school_user()
        logo_path = school_logo_path(sidebar_school) if sidebar_school else None
        if logo_path:
            st.image(str(logo_path), width=84, alt=f"{sidebar_school.name} logo")
        st.markdown(f"### :material/school: {APP_NAME}")
        st.caption(user["full_name"])
        st.markdown(f"<span class='pill'>{user['role']}</span>",unsafe_allow_html=True)
        st.markdown("---")
        if user["role"]=="Platform Super Administrator":
            nav_items=["Platform Overview","Schools & Billing","Platform Audit","Backup & Settings"]
        elif user["role"]=="Parent":
            nav_items=["Family Portal","Reports","Announcements"]
        elif user["role"]=="Bursar":
            nav_items=["Overview","Students","Fees","Announcements"]
        elif user["role"]=="Teacher":
            nav_items=["Overview","Marks","Project Assessment","AOI Assessment","Scheme of Work","Attendance","Reports","Announcements"]
        elif user["role"]=="Class Teacher":
            nav_items=["Overview","Students","Marks","Project Assessment","AOI Assessment","Scheme of Work","Attendance","Reports","Announcements"]
        elif user["role"]=="Director of Studies":
            nav_items=["Overview","Academics","Requirements","Marks","Project Assessment","AOI Assessment","Scheme of Work","Attendance","Reports","Announcements","Audit"]
        elif user["role"]=="Deputy Headteacher":
            nav_items=["Overview","Students","Staff & Parents","Academics","Requirements","Marks","Project Assessment","AOI Assessment","Scheme of Work","Attendance","Reports","Announcements","Audit"]
        else:
            nav_items=["Overview","Students","Staff & Parents","Academics","Fees","Requirements","Marks","Project Assessment","AOI Assessment","Scheme of Work","Attendance","Reports","Announcements","Audit","Backup & Settings"]
        nav_icons={
            "Overview":"home","Platform Overview":"dashboard",
            "Family Portal":"family_restroom","Schools & Billing":"school",
            "Platform Audit":"fact_check","Students":"school",
            "Staff & Parents":"groups","Academics":"menu_book",
            "Fees":"payments","Requirements":"inventory_2",
            "Marks":"edit_note","Attendance":"event_available",
            "Project Assessment":"assignment",
            "AOI Assessment":"integration_instructions","Scheme of Work":"table_chart",
            "Reports":"assessment","Announcements":"campaign",
            "Audit":"manage_search","Backup & Settings":"settings",
        }
        nav_groups = [
            ("Overview", ["Overview", "Platform Overview", "Family Portal"]),
            ("People", ["Students", "Staff & Parents"]),
            ("Teaching & learning", ["Academics", "Marks", "Project Assessment", "AOI Assessment", "Scheme of Work", "Attendance", "Reports", "Requirements"]),
            ("Finance", ["Fees", "Schools & Billing"]),
            ("Communication", ["Announcements"]),
            ("Administration", ["Audit", "Platform Audit", "Backup & Settings"]),
        ]
        page = st.session_state.get("active_page")
        if page not in nav_items:
            page = nav_items[0]
            st.session_state["active_page"] = page
        with st.container(key="sidebar-navigation"):
            for group_name, group_items in nav_groups:
                visible_items = [item for item in group_items if item in nav_items]
                if not visible_items:
                    continue
                st.caption(group_name)
                for item in visible_items:
                    key = f"sidebar_nav_{item.lower().replace(' ', '_').replace('&', 'and')}"
                    st.button(
                        item,
                        key=key,
                        type="primary" if item == page else "tertiary",
                        icon=f":material/{nav_icons.get(item, 'circle')}:",
                        width="stretch",
                        on_click=set_active_page,
                        args=(item,),
                    )
        st.markdown("---")
        st.caption("Local school workspace")
        if st.button("Sign out",width="stretch"):
            st.session_state.pop("user",None)
            st.session_state.pop("active_page",None)
            st.rerun()
    if user["role"]=="Platform Super Administrator":
        if page=="Platform Overview": render_dashboard(user,None)
        elif page=="Schools & Billing": render_platform_schools(user)
        elif page=="Platform Audit": render_platform_audit(user)
        elif page=="Backup & Settings": render_backup(user)
    else:
        school=session.get(School,user["school_id"])
        if not school:
            st.error("The school linked to this account could not be found."); return
        if page=="Overview": render_dashboard(user,school)
        elif page=="Students": render_students(user,school)
        elif page=="Staff & Parents": render_staff(user,school)
        elif page=="Academics": render_academics(user,school)
        elif page=="Fees": render_fees(user,school)
        elif page=="Requirements": render_requirements(user,school)
        elif page=="Marks": render_marks(user,school)
        elif page=="Project Assessment": render_project_assessment(user,school)
        elif page=="AOI Assessment": render_aoi_assessment(user,school)
        elif page=="Scheme of Work": render_scheme_of_work(user,school)
        elif page=="Attendance": render_attendance(user,school)
        elif page=="Reports": render_reports(user,school)
        elif page=="Announcements": render_announcements(user,school)
        elif page=="Family Portal": render_parent_portal(user,school)
        elif page=="Audit": render_audit(user,school)
        elif page=="Backup & Settings": render_backup(user)

try:
    main()
finally:
    session.close()
