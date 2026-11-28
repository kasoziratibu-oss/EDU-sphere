from datetime import datetime
import math
from sqlalchemy import delete, select
from school_app.models import (ClassRoom, Stream, Subject, AcademicYear, Term, TeachingAssignment,
                               Requirement, RequirementSubmission, Attendance, Announcement, Student)
from school_app.services.common import audit


def add_class(session, school_id, name, level=None):
    if session.scalar(select(ClassRoom).where(ClassRoom.school_id == school_id, ClassRoom.name == name.strip())):
        raise ValueError("Class already exists.")
    obj = ClassRoom(school_id=school_id, name=name.strip(), level=level)
    session.add(obj); session.commit(); return obj


def add_stream(session, school_id, class_id, name):
    if not session.scalar(select(ClassRoom).where(ClassRoom.id == class_id, ClassRoom.school_id == school_id)):
        raise ValueError("Invalid class.")
    obj = Stream(school_id=school_id, class_id=class_id, name=name.strip())
    session.add(obj); session.commit(); return obj


def add_subject(session, school_id, name, code):
    subject_name = name.strip()
    subject_code = code.strip().upper()
    if not subject_name or not subject_code:
        raise ValueError("Subject name and code are required.")
    if session.scalar(select(Subject).where(Subject.school_id == school_id, Subject.code == subject_code)):
        raise ValueError("Subject code already exists.")
    obj = Subject(school_id=school_id, name=subject_name, code=subject_code)
    session.add(obj); session.commit(); return obj


def add_academic_year(session, school_id, name, start_date=None, end_date=None, active=False):
    if session.scalar(select(AcademicYear).where(AcademicYear.school_id == school_id, AcademicYear.name == name.strip())):
        raise ValueError("Academic year already exists.")
    if active:
        for y in session.scalars(select(AcademicYear).where(AcademicYear.school_id == school_id)).all():
            y.is_active = False
    obj = AcademicYear(school_id=school_id, name=name.strip(), start_date=start_date,
                       end_date=end_date, is_active=active)
    session.add(obj); session.flush()
    for n in (1, 2, 3):
        session.add(Term(school_id=school_id, year_id=obj.id, number=n, name=f"Term {n}"))
    session.commit(); return obj


def set_active_term(session, school_id, term_id):
    term = session.scalar(select(Term).where(Term.id == term_id, Term.school_id == school_id))
    if not term:
        raise ValueError("Term not found.")
    for t in session.scalars(select(Term).where(Term.school_id == school_id)).all():
        t.is_active = (t.id == term_id)
    for y in session.scalars(select(AcademicYear).where(AcademicYear.school_id == school_id)).all():
        y.is_active = (y.id == term.year_id)
    session.commit()


def assign_teacher(session, school_id, class_id, subject_id, teacher_id):
    from school_app.models import User
    teacher = session.scalar(select(User).where(User.id == teacher_id, User.school_id == school_id))
    school_class = session.scalar(select(ClassRoom).where(ClassRoom.id == class_id, ClassRoom.school_id == school_id))
    school_subject = session.scalar(select(Subject).where(Subject.id == subject_id, Subject.school_id == school_id))
    if not school_class or not school_subject:
        raise ValueError("Class and subject must belong to this school.")
    if not teacher or teacher.role not in {"Teacher", "Class Teacher", "Director of Studies", "Deputy Headteacher", "Headteacher"}:
        raise ValueError("Select a valid school teaching staff account.")
    obj = TeachingAssignment(school_id=school_id, class_id=class_id, subject_id=subject_id, teacher_id=teacher_id)
    session.add(obj); session.commit(); return obj


def create_requirement(session, school_id, year_id, term_id, class_id, name, quantity, unit, compulsory, deadline=None):
    valid_year = session.scalar(select(AcademicYear).where(AcademicYear.id == year_id, AcademicYear.school_id == school_id))
    valid_term = session.scalar(select(Term).where(Term.id == term_id, Term.school_id == school_id, Term.year_id == year_id))
    valid_class = session.scalar(select(ClassRoom).where(ClassRoom.id == class_id, ClassRoom.school_id == school_id))
    if not all([valid_year, valid_term, valid_class]):
        raise ValueError("Academic year, term and class must belong to this school.")
    name = str(name).strip()
    unit = str(unit).strip()
    quantity = float(quantity)
    if not name or len(name) > 120 or not unit or len(unit) > 30:
        raise ValueError("Requirement name and unit are required and must fit their fields.")
    if not math.isfinite(quantity) or quantity <= 0:
        raise ValueError("Required quantity must be greater than zero.")
    obj = Requirement(school_id=school_id, year_id=year_id, term_id=term_id, class_id=class_id,
                      name=name, quantity=quantity, unit=unit,
                      compulsory=bool(compulsory), deadline=deadline)
    session.add(obj); session.commit(); return obj


def _require_headteacher(session, school_id, user_id):
    from school_app.models import User
    actor = session.scalar(select(User).where(
        User.id == user_id,
        User.school_id == school_id,
        User.role == "Headteacher",
        User.is_active.is_(True),
    ))
    if not actor:
        raise PermissionError("Only an active Headteacher can edit or delete saved requirements.")


def update_requirement(session, school_id, requirement_id, year_id, term_id, class_id,
                       name, quantity, unit, compulsory, deadline, user_id):
    _require_headteacher(session, school_id, user_id)
    requirement = session.scalar(select(Requirement).where(
        Requirement.id == requirement_id,
        Requirement.school_id == school_id,
    ))
    if not requirement:
        raise ValueError("Saved requirement not found.")
    has_submissions = session.scalar(select(RequirementSubmission.id).where(
        RequirementSubmission.school_id == school_id,
        RequirementSubmission.requirement_id == requirement_id,
    ).limit(1))
    if has_submissions and (
        requirement.year_id != year_id
        or requirement.term_id != term_id
        or requirement.class_id != class_id
    ):
        raise ValueError("A requirement with recorded receipts cannot be moved to another year, term or class.")
    valid_year = session.scalar(select(AcademicYear).where(
        AcademicYear.id == year_id, AcademicYear.school_id == school_id
    ))
    valid_term = session.scalar(select(Term).where(
        Term.id == term_id, Term.school_id == school_id, Term.year_id == year_id
    ))
    valid_class = session.scalar(select(ClassRoom).where(
        ClassRoom.id == class_id, ClassRoom.school_id == school_id
    ))
    name = str(name).strip()
    quantity = float(quantity)
    if not all([valid_year, valid_term, valid_class]):
        raise ValueError("Academic year, term and class must belong to this school.")
    if not name or len(name) > 120:
        raise ValueError("Requirement name is required and must be 120 characters or fewer.")
    if not math.isfinite(quantity) or quantity <= 0:
        raise ValueError("Required quantity must be greater than zero.")
    if not str(unit).strip() or len(str(unit)) > 30:
        raise ValueError("Requirement unit is required and must be 30 characters or fewer.")
    submissions = list(session.scalars(select(RequirementSubmission).where(
        RequirementSubmission.school_id == school_id,
        RequirementSubmission.requirement_id == requirement_id,
    )).all())
    requirement.year_id, requirement.term_id, requirement.class_id = year_id, term_id, class_id
    requirement.name, requirement.quantity, requirement.unit = name, quantity, str(unit).strip()
    requirement.compulsory, requirement.deadline = bool(compulsory), deadline
    for submission in submissions:
        received = float(submission.quantity_received)
        submission.status = (
            "Received" if received >= quantity
            else "Partially received" if received > 0
            else "Pending"
        )
    audit(session, user_id, school_id, "REQUIREMENT_UPDATED", "Requirement", requirement.id, name)
    session.commit()
    return requirement


def delete_requirement(session, school_id, requirement_id, user_id):
    _require_headteacher(session, school_id, user_id)
    requirement = session.scalar(select(Requirement).where(
        Requirement.id == requirement_id,
        Requirement.school_id == school_id,
    ))
    if not requirement:
        raise ValueError("Saved requirement not found.")
    session.execute(delete(RequirementSubmission).where(
        RequirementSubmission.school_id == school_id,
        RequirementSubmission.requirement_id == requirement_id,
    ))
    audit(session, user_id, school_id, "REQUIREMENT_DELETED", "Requirement", requirement.id, requirement.name)
    session.delete(requirement)
    session.commit()
    return requirement


def record_requirement(session, school_id, requirement_id, student_id, quantity, received_by, remarks=None):
    req = session.scalar(select(Requirement).where(Requirement.id == requirement_id, Requirement.school_id == school_id))
    student = session.scalar(select(Student).where(Student.id == student_id, Student.school_id == school_id))
    if not req or not student or req.class_id != student.class_id:
        raise ValueError("Requirement or student is invalid for this class.")
    from school_app.models import RequirementSubmission
    sub = session.scalar(select(RequirementSubmission).where(
        RequirementSubmission.school_id == school_id, RequirementSubmission.requirement_id == requirement_id,
        RequirementSubmission.student_id == student_id))
    if not sub:
        sub = RequirementSubmission(school_id=school_id, requirement_id=requirement_id, student_id=student_id)
        session.add(sub)
    sub.quantity_received = float(quantity)
    sub.status = "Received" if float(quantity) >= req.quantity else ("Partially received" if float(quantity) > 0 else "Pending")
    sub.received_by = received_by
    sub.received_at = datetime.utcnow() if float(quantity) > 0 else None
    sub.remarks = remarks
    session.commit(); return sub


def save_attendance(session, school_id, student_id, day, status, recorder_id, remarks=None):
    from school_app.models import User
    student = session.scalar(select(Student).where(Student.id == student_id, Student.school_id == school_id))
    recorder = session.scalar(select(User).where(User.id == recorder_id, User.school_id == school_id))
    if not student or not recorder:
        raise ValueError("Student and recorder must belong to this school.")
    if recorder.role in {"Teacher", "Class Teacher"}:
        assigned = session.scalar(select(TeachingAssignment.id).where(
            TeachingAssignment.school_id == school_id,
            TeachingAssignment.teacher_id == recorder_id,
            TeachingAssignment.class_id == student.class_id))
        if not assigned:
            raise PermissionError("Teacher is not assigned to this student's class.")
    if status not in {"Present", "Absent", "Late", "Sick", "Excused"}:
        raise ValueError("Invalid attendance status.")
    from sqlalchemy import select
    obj = session.scalar(select(Attendance).where(Attendance.school_id == school_id,
        Attendance.student_id == student_id, Attendance.attendance_date == day))
    if not obj:
        obj = Attendance(school_id=school_id, student_id=student_id, attendance_date=day,
                         status=status, recorded_by=recorder_id, remarks=remarks)
        session.add(obj)
    else:
        obj.status, obj.recorded_by, obj.remarks = status, recorder_id, remarks
    session.commit(); return obj


def create_announcement(session, school_id, title, body, audience, user_id):
    obj = Announcement(school_id=school_id, title=title.strip(), body=body.strip(),
                       audience=audience, created_by=user_id)
    session.add(obj); session.commit(); return obj
