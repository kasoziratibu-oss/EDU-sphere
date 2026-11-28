import csv
import io
from sqlalchemy import delete, select
from school_app.models import Student, ClassRoom, Stream, ParentStudent
from school_app.services.common import audit


def parse_student_names_csv(content: bytes) -> list[str]:
    try:
        text = content.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise ValueError("The CSV must use UTF-8 text encoding.") from exc
    rows = list(csv.reader(io.StringIO(text)))
    header_pairs = {
        ("surname", "given names"),
        ("surname", "given name"),
        ("surname", "first names"),
        ("surname", "first name"),
        ("family name", "given names"),
        ("last name", "first names"),
        ("last name", "first name"),
    }
    header_index = next((
        index for index, row in enumerate(rows)
        if any(cell.strip() for cell in row)
        and tuple(cell.strip().casefold() for cell in row[:2]) in header_pairs
    ), None)
    names = []
    for row_number, row in enumerate(rows, start=1):
        if row_number - 1 == header_index:
            continue
        if not row or not any(cell.strip() for cell in row):
            continue
        if len(row) < 2:
            raise ValueError(
                f"CSV row {row_number} must contain a surname in column 1 "
                "and given names in column 2."
            )
        surname, given_names = row[0].strip(), row[1].strip()
        if not surname or not given_names:
            raise ValueError(
                f"CSV row {row_number} must include both surname and given names."
            )
        names.append(f"{surname} {given_names}")
    if not names:
        raise ValueError("The CSV does not contain any student names.")
    return names


def list_students(session, school_id, class_id=None, status="Active", search=None):
    q = select(Student).where(Student.school_id == school_id)
    if class_id:
        q = q.where(Student.class_id == class_id)
    if status and status != "All":
        q = q.where(Student.status == status)
    if search:
        term = f"%{search.strip()}%"
        q = q.where((Student.full_name.ilike(term)) | (Student.admission_no.ilike(term)))
    return list(session.scalars(q.order_by(Student.full_name)).all())


def create_student(session, school_id, data, user_id):
    if session.scalar(select(Student).where(Student.school_id == school_id, Student.admission_no == data["admission_no"].strip())):
        raise ValueError("Admission number already exists in this school.")
    if data.get("class_id") and not session.scalar(select(ClassRoom).where(ClassRoom.id == data["class_id"], ClassRoom.school_id == school_id)):
        raise ValueError("Invalid class selection.")
    if data.get("stream_id") and not session.scalar(select(Stream).where(Stream.id == data["stream_id"], Stream.school_id == school_id)):
        raise ValueError("Invalid stream selection.")
    student = Student(school_id=school_id, **data)
    session.add(student)
    session.flush()
    audit(session, user_id, school_id, "STUDENT_CREATED", "Student", student.id, student.admission_no)
    session.commit()
    return student


def import_students_by_name(session, school_id, names, class_id, user_id):
    cleaned_names = [str(name).strip() for name in names if str(name).strip()]
    if not cleaned_names:
        raise ValueError("Provide at least one student name.")
    if any(len(name) > 160 for name in cleaned_names):
        raise ValueError("Student names must be 160 characters or fewer.")
    if not session.scalar(select(ClassRoom).where(
        ClassRoom.id == class_id, ClassRoom.school_id == school_id
    )):
        raise ValueError("Select a class that belongs to this school.")

    existing_numbers = set(session.scalars(
        select(Student.admission_no).where(
            Student.school_id == school_id,
            Student.admission_no.like("IMP-%"),
        )
    ).all())
    next_number = 1
    students = []
    for name in cleaned_names:
        while f"IMP-{next_number:06d}" in existing_numbers:
            next_number += 1
        admission_no = f"IMP-{next_number:06d}"
        existing_numbers.add(admission_no)
        next_number += 1
        student = Student(
            school_id=school_id,
            admission_no=admission_no,
            full_name=name,
            class_id=class_id,
        )
        session.add(student)
        students.append(student)

    try:
        session.flush()
        audit(
            session,
            user_id,
            school_id,
            "STUDENTS_IMPORTED",
            "Student",
            details=f"Imported {len(students)} student names from CSV.",
        )
        session.commit()
    except Exception:
        session.rollback()
        raise
    return students


def _validated_student_update(session, school_id, student_id, data):
    student = session.scalar(select(Student).where(
        Student.id == student_id, Student.school_id == school_id
    ))
    if not student:
        raise ValueError("Student not found in this school.")
    full_name = data.get("full_name", student.full_name).strip()
    admission_no = data.get("admission_no", student.admission_no).strip()
    if not full_name:
        raise ValueError("Student name is required.")
    if len(full_name) > 160:
        raise ValueError("Student names must be 160 characters or fewer.")
    if not admission_no:
        raise ValueError("Admission number is required.")
    if len(admission_no) > 50:
        raise ValueError("Admission numbers must be 50 characters or fewer.")
    status = data.get("status", student.status)
    if status not in {"Active", "Inactive", "Graduated", "Transferred"}:
        raise ValueError("Select a valid student status.")
    duplicate = session.scalar(select(Student.id).where(
        Student.school_id == school_id,
        Student.admission_no == admission_no,
        Student.id != student_id,
    ))
    if duplicate:
        raise ValueError("Admission number already exists in this school.")
    class_id = data.get("class_id", student.class_id)
    stream_id = data.get("stream_id", student.stream_id)
    if class_id and not session.scalar(select(ClassRoom).where(
        ClassRoom.id == class_id, ClassRoom.school_id == school_id
    )):
        raise ValueError("Invalid class selection.")
    if stream_id:
        stream = session.scalar(select(Stream).where(
            Stream.id == stream_id, Stream.school_id == school_id
        ))
        if not stream or stream.class_id != class_id:
            raise ValueError("The selected stream must belong to the selected class.")
    return student


def _apply_student_update(student, data):
    for field in (
        "full_name", "admission_no", "gender", "date_of_birth", "admission_date", "class_id",
        "stream_id", "boarding_status", "previous_school", "address",
        "emergency_contact", "status",
    ):
        if field in data:
            setattr(student, field, data[field])


def update_student(session, school_id, student_id, data, user_id):
    student = _validated_student_update(session, school_id, student_id, data)
    if "class_id" in data and data["class_id"] != student.class_id:
        from school_app.models import StudentSubject
        session.execute(delete(StudentSubject).where(
            StudentSubject.school_id == school_id,
            StudentSubject.student_id == student.id,
        ))
    _apply_student_update(student, data)
    audit(session, user_id, school_id, "STUDENT_UPDATED", "Student", student.id)
    session.commit()
    return student


def update_students(session, school_id, updates, user_id):
    if not updates:
        raise ValueError("No student changes were provided.")
    student_ids = [student_id for student_id, _ in updates]
    if len(student_ids) != len(set(student_ids)):
        raise ValueError("A student appears more than once in the update.")

    validated = [
        (_validated_student_update(session, school_id, student_id, data), data)
        for student_id, data in updates
    ]
    try:
        for student, data in validated:
            if "class_id" in data and data["class_id"] != student.class_id:
                from school_app.models import StudentSubject
                session.execute(delete(StudentSubject).where(
                    StudentSubject.school_id == school_id,
                    StudentSubject.student_id == student.id,
                ))
            _apply_student_update(student, data)
            audit(session, user_id, school_id, "STUDENT_UPDATED", "Student", student.id)
        session.commit()
    except Exception:
        session.rollback()
        raise
    return [student for student, _ in validated]


def delete_student(session, school_id, student_id, user_id):
    from school_app.models import (
        Attendance, ClassTeacherComment, FeeCharge, FeeCredit, FeePayment, Mark, MarkCorrectionRequest,
        ParentStudent, RequirementSubmission, StudentSubject, User,
    )

    actor = session.scalar(select(User).where(
        User.id == user_id,
        User.school_id == school_id,
        User.role == "Headteacher",
        User.is_active.is_(True),
    ))
    if not actor:
        raise PermissionError("Only an active Headteacher can permanently delete a student.")
    student = session.scalar(select(Student).where(
        Student.id == student_id, Student.school_id == school_id
    ))
    if not student:
        raise ValueError("Student not found in this school.")

    from school_app.services.student_photos import student_photo_path
    try:
        photo_path = student_photo_path(student)
    except FileNotFoundError:
        photo_path = None
    mark_ids = list(session.scalars(select(Mark.id).where(
        Mark.school_id == school_id, Mark.student_id == student_id
    )).all())

    try:
        removed = {}
        if mark_ids:
            removed["mark correction requests"] = session.execute(delete(
                MarkCorrectionRequest
            ).where(
                MarkCorrectionRequest.school_id == school_id,
                MarkCorrectionRequest.mark_id.in_(mark_ids),
            )).rowcount or 0
        for label, model in (
            ("marks", Mark),
            ("subject assignments", StudentSubject),
            ("class teacher comments", ClassTeacherComment),
            ("parent links", ParentStudent),
            ("requirement submissions", RequirementSubmission),
            ("attendance records", Attendance),
            ("fee charges", FeeCharge),
            ("fee credits", FeeCredit),
            ("fee payments", FeePayment),
        ):
            statement = delete(model).where(
                model.school_id == school_id,
                model.student_id == student_id,
            )
            if model is Mark:
                statement = delete(Mark).where(Mark.id.in_(mark_ids)) if mark_ids else None
            if statement is not None:
                removed[label] = session.execute(statement).rowcount or 0

        audit(
            session,
            user_id,
            school_id,
            "STUDENT_PERMANENTLY_DELETED",
            "Student",
            student.id,
            "; ".join(f"{count} {label}" for label, count in removed.items()),
        )
        session.delete(student)
        session.commit()
    except Exception:
        session.rollback()
        raise

    cleanup_error = None
    if photo_path:
        try:
            photo_path.unlink(missing_ok=True)
        except OSError as exc:
            cleanup_error = str(exc)
    return {"dependent_records": sum(removed.values()), "photo_cleanup_error": cleanup_error}


def link_parent(session, school_id, parent_id, student_id, relationship="Parent/Guardian"):
    from school_app.models import User
    parent = session.scalar(select(User).where(User.id == parent_id, User.school_id == school_id, User.role == "Parent"))
    student = session.scalar(select(Student).where(Student.id == student_id, Student.school_id == school_id))
    if not parent or not student:
        raise ValueError("Parent and student must both belong to this school.")
    existing = session.scalar(select(ParentStudent).where(
        ParentStudent.school_id == school_id, ParentStudent.parent_id == parent_id,
        ParentStudent.student_id == student_id))
    if existing:
        return existing
    link = ParentStudent(school_id=school_id, parent_id=parent_id, student_id=student_id, relationship=relationship)
    session.add(link)
    session.commit()
    return link
