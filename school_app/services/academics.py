from datetime import datetime
import math
import re
from sqlalchemy import select
from school_app.models import (AssessmentWeight, ClassTeacherComment, GradeBand, MarkSheet, Mark, Student, StudentSubject, ClassRoom,
                               TeachingAssignment, MarkCorrectionRequest)
from school_app.services.common import audit

ASSESSMENTS = ["BOT", "Midterm", "EOT"]

DEFAULT_GRADING_SCALES = {
    "General": [
        {"grade": "A", "min_score": 80, "descriptor": "Exceptional"},
        {"grade": "B", "min_score": 70, "descriptor": "Outstanding"},
        {"grade": "C", "min_score": 60, "descriptor": "Satisfactory"},
        {"grade": "D", "min_score": 50, "descriptor": "Basic"},
        {"grade": "E", "min_score": 0, "descriptor": "Elementary"},
    ],
    "PLE": [
        {"grade": "D1", "min_score": 90, "descriptor": "Distinction 1 — Outstanding mastery"},
        {"grade": "D2", "min_score": 80, "descriptor": "Distinction 2 — Excellent understanding"},
        {"grade": "C3", "min_score": 70, "descriptor": "Credit 3 — Very good performance"},
        {"grade": "C4", "min_score": 60, "descriptor": "Credit 4 — Good understanding"},
        {"grade": "C5", "min_score": 55, "descriptor": "Credit 5 — Fairly good"},
        {"grade": "C6", "min_score": 50, "descriptor": "Credit 6 — Competent pass"},
        {"grade": "P7", "min_score": 45, "descriptor": "Pass 7 — Fair pass"},
        {"grade": "P8", "min_score": 40, "descriptor": "Pass 8 — Weak pass"},
        {"grade": "F9", "min_score": 0, "descriptor": "Fail 9 — Below pass standard"},
    ],
    "UCE": [
        {"grade": "A", "min_score": 80, "descriptor": "Exceptional — Extraordinary competence through innovative application"},
        {"grade": "B", "min_score": 70, "descriptor": "Outstanding — High level of competence in real-life application"},
        {"grade": "C", "min_score": 60, "descriptor": "Satisfactory — Adequate level of competence"},
        {"grade": "D", "min_score": 50, "descriptor": "Basic — Minimum level of competency"},
        {"grade": "E", "min_score": 0, "descriptor": "Elementary — Below the basic level of competency"},
    ],
    "UACE": [
        {"grade": "D1", "min_score": 85, "descriptor": "Distinction 1"},
        {"grade": "D2", "min_score": 80, "descriptor": "Distinction 2"},
        {"grade": "C3", "min_score": 75, "descriptor": "Credit 3"},
        {"grade": "C4", "min_score": 70, "descriptor": "Credit 4"},
        {"grade": "C5", "min_score": 65, "descriptor": "Credit 5"},
        {"grade": "C6", "min_score": 60, "descriptor": "Credit 6"},
        {"grade": "P7", "min_score": 50, "descriptor": "Pass 7"},
        {"grade": "P8", "min_score": 40, "descriptor": "Pass 8"},
        {"grade": "F9", "min_score": 0, "descriptor": "Fail 9"},
    ],
}

GRADE_FRAMEWORKS = tuple(DEFAULT_GRADING_SCALES)


def grade(score, grading_scale=None):
    if score is None:
        return "—", "Not entered"
    scale = grading_scale or DEFAULT_GRADING_SCALES["General"]
    numeric_score = float(score)
    for band in sorted(scale, key=lambda item: float(item["min_score"]), reverse=True):
        if numeric_score >= float(band["min_score"]):
            return band["grade"], band["descriptor"]
    return "—", "No grade band"


def resolve_grading_framework(school_class):
    level = (school_class.level or "").casefold()
    class_name = school_class.name.casefold()
    if "upper secondary" in level or re.search(r"\b(?:s\.?\s*[56]|a[\s-]?level)\b", class_name):
        return "UACE"
    if "lower secondary" in level or re.search(r"\b(?:s\.?\s*[1-4]|o[\s-]?level)\b", class_name):
        return "UCE"
    if "primary" in level or re.search(r"\b(?:p\.?\s*|primary\s+)[1-7]\b", class_name):
        primary_level = re.search(r"\b(?:p\.?\s*|primary\s+)([1-7])\b", class_name)
        if primary_level and int(primary_level.group(1)) >= 4:
            return "PLE"
    return "General"


def get_grading_scale(session, school_id, framework):
    if framework not in GRADE_FRAMEWORKS:
        raise ValueError("Select a valid grading framework.")
    rows = list(session.scalars(select(GradeBand).where(
        GradeBand.school_id == school_id,
        GradeBand.framework == framework,
    ).order_by(GradeBand.min_score.desc())).all())
    if rows:
        return [
            {"grade": row.grade, "min_score": row.min_score, "descriptor": row.descriptor}
            for row in rows
        ]
    return [dict(band) for band in DEFAULT_GRADING_SCALES[framework]]


def save_grading_scale(session, school_id, framework, bands, user_id):
    from school_app.models import User

    actor = session.scalar(select(User).where(
        User.id == user_id,
        User.school_id == school_id,
        User.role.in_(["Headteacher", "Deputy Headteacher", "Director of Studies"]),
        User.is_active.is_(True),
    ))
    if not actor:
        raise PermissionError("Only an active Headteacher, Deputy Headteacher or Director of Studies can edit grading scales.")
    if framework not in GRADE_FRAMEWORKS:
        raise ValueError("Select a valid grading framework.")
    if not bands:
        raise ValueError("A grading scale must contain at least one grade band.")

    validated = []
    seen_grades = set()
    seen_scores = set()
    for band in bands:
        raw_grade = band.get("grade")
        raw_descriptor = band.get("descriptor")
        grade_label = "" if raw_grade is None else str(raw_grade).strip()
        descriptor = "" if raw_descriptor is None else str(raw_descriptor).strip()
        try:
            min_score = float(band.get("min_score"))
        except (TypeError, ValueError) as exc:
            raise ValueError("Each grade band must have a valid minimum score.") from exc
        if (
            not grade_label
            or grade_label.casefold() in {"nan", "none", "<na>"}
            or not descriptor
            or descriptor.casefold() in {"nan", "none", "<na>"}
            or len(grade_label) > 20
            or len(descriptor) > 180
        ):
            raise ValueError("Each band needs a grade (up to 20 characters) and descriptor (up to 180 characters).")
        if not math.isfinite(min_score) or not 0 <= min_score <= 100:
            raise ValueError("Grade thresholds must be between 0 and 100.")
        if grade_label.casefold() in seen_grades or min_score in seen_scores:
            raise ValueError("Grade labels and minimum scores must be unique within a scale.")
        seen_grades.add(grade_label.casefold())
        seen_scores.add(min_score)
        validated.append({"grade": grade_label, "descriptor": descriptor, "min_score": min_score})
    if 0 not in seen_scores:
        raise ValueError("The grading scale must include a band starting at 0% to cover every mark.")

    try:
        session.query(GradeBand).filter_by(
            school_id=school_id, framework=framework
        ).delete(synchronize_session=False)
        session.add_all([
            GradeBand(
                school_id=school_id,
                framework=framework,
                grade=band["grade"],
                descriptor=band["descriptor"],
                min_score=band["min_score"],
            )
            for band in validated
        ])
        audit(session, user_id, school_id, "GRADING_SCALE_UPDATED", "GradeBand", framework)
        session.commit()
    except Exception:
        session.rollback()
        raise
    return get_grading_scale(session, school_id, framework)


def save_weights(session, school_id, year_id, term_id, class_id, bot, mid, eot):
    from school_app.models import AcademicYear, Term, ClassRoom
    valid_year = session.scalar(select(AcademicYear).where(AcademicYear.id == year_id, AcademicYear.school_id == school_id))
    valid_term = session.scalar(select(Term).where(Term.id == term_id, Term.school_id == school_id, Term.year_id == year_id))
    valid_class = session.scalar(select(ClassRoom).where(ClassRoom.id == class_id, ClassRoom.school_id == school_id))
    if not all([valid_year, valid_term, valid_class]):
        raise ValueError("Academic year, term and class must belong to this school.")
    weights = [float(bot), float(mid), float(eot)]
    if any(x < 0 or x > 100 for x in weights) or round(sum(weights), 2) != 100:
        raise ValueError("Assessment weights must be between 0 and 100 and total exactly 100%.")
    obj = session.scalar(select(AssessmentWeight).where(
        AssessmentWeight.school_id == school_id, AssessmentWeight.year_id == year_id,
        AssessmentWeight.term_id == term_id, AssessmentWeight.class_id == class_id))
    if not obj:
        obj = AssessmentWeight(school_id=school_id, year_id=year_id, term_id=term_id,
                               class_id=class_id, bot_weight=weights[0], mid_weight=weights[1], eot_weight=weights[2])
        session.add(obj)
    else:
        obj.bot_weight, obj.mid_weight, obj.eot_weight = weights
    session.commit()
    return obj


def get_weights(session, school_id, year_id, term_id, class_id):
    obj = session.scalar(select(AssessmentWeight).where(
        AssessmentWeight.school_id == school_id, AssessmentWeight.year_id == year_id,
        AssessmentWeight.term_id == term_id, AssessmentWeight.class_id == class_id))
    return obj or AssessmentWeight(bot_weight=20, mid_weight=20, eot_weight=60)


def set_student_subjects(session, school_id, student_id, assignments, user_id, role):
    from school_app.models import Subject, User

    if role not in {"Headteacher", "Deputy Headteacher", "Director of Studies"}:
        raise PermissionError("Only school academic leaders can assign student subjects.")
    actor = session.scalar(select(User).where(
        User.id == user_id,
        User.school_id == school_id,
        User.role == role,
        User.is_active.is_(True),
    ))
    student = session.scalar(select(Student).where(
        Student.id == student_id,
        Student.school_id == school_id,
        Student.status == "Active",
        Student.class_id.is_not(None),
    ))
    if not actor or not student:
        raise ValueError("Select an active student and an authorised academic leader in this school.")
    if not session.scalar(select(ClassRoom.id).where(
        ClassRoom.id == student.class_id,
        ClassRoom.school_id == school_id,
    )):
        raise ValueError("The student's class must belong to this school.")
    if not isinstance(assignments, dict):
        raise ValueError("Provide subject assignments as a subject-to-category mapping.")

    allowed_categories = {
        "Compulsory", "Elective", "Principal", "General Paper", "Subsidiary", "Other",
    }
    normalized = {}
    for subject_id, category in assignments.items():
        if category not in allowed_categories:
            raise ValueError("Select a valid curriculum subject category.")
        if subject_id in normalized:
            raise ValueError("A subject can only be assigned once to a student.")
        subject = session.scalar(select(Subject).where(
            Subject.id == subject_id,
            Subject.school_id == school_id,
            Subject.active.is_(True),
        ))
        if not subject:
            raise ValueError("Every selected subject must be active and belong to this school.")
        normalized[subject_id] = category
    if not normalized:
        raise ValueError("Assign at least one subject to the student.")

    try:
        existing = list(session.scalars(select(StudentSubject).where(
            StudentSubject.school_id == school_id,
            StudentSubject.student_id == student_id,
        )).all())
        for record in existing:
            session.delete(record)
        for subject_id, category in normalized.items():
            session.add(StudentSubject(
                school_id=school_id,
                student_id=student_id,
                subject_id=subject_id,
                category=category,
            ))
        audit(
            session, user_id, school_id, "STUDENT_SUBJECTS_UPDATED",
            "Student", student_id, f"Assigned {len(normalized)} subjects",
        )
        session.commit()
    except Exception:
        session.rollback()
        raise


def save_marksheet(session, school_id, year_id, term_id, class_id, subject_id,
                   assessment, teacher_id, scores: dict[int, float | None], role="Teacher"):
    if assessment not in ASSESSMENTS:
        raise ValueError("Select a valid assessment category.")
    from school_app.models import AcademicYear, Term, ClassRoom, Subject, User
    valid_year = session.scalar(select(AcademicYear).where(AcademicYear.id == year_id, AcademicYear.school_id == school_id))
    valid_term = session.scalar(select(Term).where(Term.id == term_id, Term.school_id == school_id, Term.year_id == year_id))
    valid_class = session.scalar(select(ClassRoom).where(ClassRoom.id == class_id, ClassRoom.school_id == school_id))
    valid_subject = session.scalar(select(Subject).where(Subject.id == subject_id, Subject.school_id == school_id))
    valid_teacher = session.scalar(select(User).where(
        User.id == teacher_id,
        User.school_id == school_id,
        User.is_active.is_(True),
    ))
    if not all([valid_year, valid_term, valid_class, valid_subject, valid_teacher]):
        raise ValueError("Academic records and user must belong to this school.")
    if valid_teacher.role != role:
        raise PermissionError("The user's account role does not match the requested marksheet action.")
    teacher_roles = {"Teacher", "Class Teacher"}
    leadership_roles = {"Headteacher", "Deputy Headteacher", "Director of Studies"}
    if role in teacher_roles:
        from school_app.models import TeachingAssignment
        assigned = session.scalar(select(TeachingAssignment.id).where(
            TeachingAssignment.school_id == school_id,
            TeachingAssignment.class_id == class_id,
            TeachingAssignment.subject_id == subject_id,
            TeachingAssignment.teacher_id == teacher_id))
        if not assigned:
            raise PermissionError("Teacher is not assigned to this class and subject.")
    elif role not in leadership_roles:
        raise PermissionError("This account cannot edit marksheets.")
    sheet = session.scalar(select(MarkSheet).where(
        MarkSheet.school_id == school_id, MarkSheet.year_id == year_id,
        MarkSheet.term_id == term_id, MarkSheet.class_id == class_id,
        MarkSheet.subject_id == subject_id, MarkSheet.assessment == assessment))
    if sheet and sheet.status == "Confirmed" and role not in leadership_roles:
        raise ValueError("This mark sheet is confirmed and locked. Use the correction request process.")
    if sheet and sheet.status == "Submitted" and role not in leadership_roles:
        raise ValueError("This sheet has been submitted and can no longer be edited by the teacher.")
    if not sheet:
        sheet = MarkSheet(school_id=school_id, year_id=year_id, term_id=term_id,
            class_id=class_id, subject_id=subject_id, assessment=assessment,
            teacher_id=teacher_id, status="Draft")
        session.add(sheet)
        session.flush()
    active_students = set(session.scalars(select(Student.id).where(
        Student.school_id == school_id, Student.class_id == class_id, Student.status == "Active")).all())
    assignments = list(session.execute(select(
        StudentSubject.student_id, StudentSubject.subject_id,
    ).where(
        StudentSubject.school_id == school_id,
        StudentSubject.student_id.in_(active_students) if active_students else StudentSubject.student_id == -1,
    )).all())
    assigned_subjects = {}
    for assigned_student_id, assigned_subject_id in assignments:
        assigned_subjects.setdefault(assigned_student_id, set()).add(assigned_subject_id)
    for student_id, raw_score in scores.items():
        if student_id not in active_students:
            raise ValueError("One or more students do not belong to this class.")
        if assigned_subjects.get(student_id) and subject_id not in assigned_subjects[student_id]:
            raise ValueError("A student can only receive marks for an assigned subject.")
        score = None if raw_score is None else float(raw_score)
        if score is not None and not 0 <= score <= 100:
            raise ValueError("Marks must be between 0 and 100.")
        mark = session.scalar(select(Mark).where(Mark.sheet_id == sheet.id, Mark.student_id == student_id))
        if not mark:
            mark = Mark(school_id=school_id, sheet_id=sheet.id, student_id=student_id)
            session.add(mark)
        mark.score = score
        mark.status = "Not entered" if score is None else "Entered"
    if sheet.status == "Confirmed":
        audit_action = "MARKS_OVERRIDDEN_AFTER_CONFIRMATION"
    elif sheet.status == "Submitted":
        audit_action = "MARKS_UPDATED_AFTER_SUBMISSION"
    else:
        audit_action = "MARKS_SAVED"
    audit(session, teacher_id, school_id, audit_action, "MarkSheet", sheet.id, assessment)
    session.commit()
    return sheet


def submit_marksheet(session, school_id, sheet_id, user_id):
    from school_app.models import User
    actor = session.scalar(select(User).where(
        User.id == user_id, User.school_id == school_id, User.is_active.is_(True)
    ))
    sheet = session.scalar(select(MarkSheet).where(MarkSheet.id == sheet_id, MarkSheet.school_id == school_id))
    if not actor or actor.role not in {"Teacher", "Class Teacher", "Headteacher", "Deputy Headteacher", "Director of Studies"}:
        raise PermissionError("This account cannot submit marksheets.")
    if actor.role in {"Teacher", "Class Teacher"} and sheet and sheet.teacher_id != user_id:
        raise PermissionError("Teachers can submit only their own marksheets.")
    if not sheet or sheet.status != "Draft":
        raise ValueError("Only draft mark sheets can be submitted.")
    sheet.status = "Submitted"
    sheet.submitted_at = datetime.utcnow()
    audit(session, user_id, school_id, "MARKS_SUBMITTED", "MarkSheet", sheet.id, sheet.assessment)
    session.commit()
    return sheet


def confirm_marksheet(session, school_id, sheet_id, user_id, role):
    if role not in {"Headteacher", "Deputy Headteacher", "Director of Studies"}:
        raise PermissionError("Only the Headteacher, Deputy Headteacher or DOS can confirm a mark sheet.")
    from school_app.models import User
    actor = session.scalar(select(User).where(
        User.id == user_id,
        User.school_id == school_id,
        User.role == role,
        User.is_active.is_(True),
    ))
    if not actor:
        raise PermissionError("The reviewer account does not match the selected academic role.")
    sheet = session.scalar(select(MarkSheet).where(MarkSheet.id == sheet_id, MarkSheet.school_id == school_id))
    if not sheet or sheet.status != "Submitted":
        raise ValueError("Only submitted mark sheets can be confirmed.")
    sheet.status = "Confirmed"
    sheet.confirmed_at = datetime.utcnow()
    sheet.confirmed_by = user_id
    audit(session, user_id, school_id, "MARKS_CONFIRMED", "MarkSheet", sheet.id, sheet.assessment)
    session.commit()
    return sheet


def request_mark_correction(session, school_id, mark_id, user_id, new_score, reason):
    from school_app.models import User
    actor = session.scalar(select(User).where(
        User.id == user_id,
        User.school_id == school_id,
        User.role.in_(["Teacher", "Class Teacher", "Deputy Headteacher", "Director of Studies"]),
        User.is_active.is_(True),
    ))
    if not actor:
        raise PermissionError("This account cannot request mark corrections.")
    if not 0 <= float(new_score) <= 100:
        raise ValueError("Requested mark must be between 0 and 100.")
    mark = session.scalar(select(Mark).where(Mark.id == mark_id, Mark.school_id == school_id))
    if not mark:
        raise ValueError("Mark not found.")
    sheet = session.get(MarkSheet, mark.sheet_id)
    if sheet.status != "Confirmed":
        raise ValueError("Correction requests are for confirmed marks only.")
    if actor.role in {"Teacher", "Class Teacher"}:
        assigned = session.scalar(select(TeachingAssignment.id).where(
            TeachingAssignment.school_id == school_id,
            TeachingAssignment.teacher_id == user_id,
            TeachingAssignment.class_id == sheet.class_id,
            TeachingAssignment.subject_id == sheet.subject_id,
        ))
        if not assigned:
            raise PermissionError("Teachers can request corrections only for their assigned class and subject.")
    req = MarkCorrectionRequest(school_id=school_id, mark_id=mark_id,
        requested_by=user_id, requested_score=float(new_score), reason=reason)
    session.add(req)
    audit(session, user_id, school_id, "MARK_CORRECTION_REQUESTED", "Mark", mark_id, reason)
    session.commit()
    return req


def review_correction(session, school_id, request_id, reviewer_id, approve):
    from school_app.models import User
    reviewer = session.scalar(select(User).where(
        User.id == reviewer_id,
        User.school_id == school_id,
        User.role.in_(["Headteacher", "Deputy Headteacher", "Director of Studies"]),
        User.is_active.is_(True),
    ))
    if not reviewer:
        raise PermissionError("Only an active school academic leader can review a correction.")
    req = session.scalar(select(MarkCorrectionRequest).where(
        MarkCorrectionRequest.id == request_id, MarkCorrectionRequest.school_id == school_id))
    if not req or req.status != "Pending":
        raise ValueError("Pending correction request not found.")
    req.status = "Approved" if approve else "Rejected"
    req.reviewed_by = reviewer_id
    if approve:
        mark = session.get(Mark, req.mark_id)
        mark.score = req.requested_score
        audit(session, reviewer_id, school_id, "MARK_CORRECTION_APPROVED", "Mark", mark.id,
              f"New score {req.requested_score}; request #{req.id}")
    else:
        audit(session, reviewer_id, school_id, "MARK_CORRECTION_REJECTED", "Mark", req.mark_id, f"Request #{req.id}")
    session.commit()
    return req


def final_subject_mark(session, school_id, student_id, year_id, term_id, class_id, subject_id):
    weights = get_weights(session, school_id, year_id, term_id, class_id)
    weight_map = {"BOT": weights.bot_weight, "Midterm": weights.mid_weight, "EOT": weights.eot_weight}
    weighted = 0.0
    used = 0.0
    details = {}
    for assessment, weight in weight_map.items():
        sheet = session.scalar(select(MarkSheet).where(
            MarkSheet.school_id == school_id, MarkSheet.year_id == year_id,
            MarkSheet.term_id == term_id, MarkSheet.class_id == class_id,
            MarkSheet.subject_id == subject_id, MarkSheet.assessment == assessment,
            MarkSheet.status == "Confirmed"))
        mark = session.scalar(select(Mark).where(Mark.sheet_id == sheet.id, Mark.student_id == student_id)) if sheet else None
        score = mark.score if mark else None
        details[assessment] = score
        if score is not None:
            weighted += float(score) * float(weight) / 100
            used += float(weight)
    if used < 99.999:
        return None, details
    return round(weighted, 2), details


def save_class_teacher_comments(
    session, school_id, year_id, term_id, class_id, subject_id, teacher_id, comments
):
    from school_app.models import AcademicYear, Term, Subject, User

    teacher = session.scalar(select(User).where(
        User.id == teacher_id,
        User.school_id == school_id,
        User.role == "Class Teacher",
        User.is_active.is_(True),
    ))
    valid_year = session.scalar(select(AcademicYear).where(
        AcademicYear.id == year_id, AcademicYear.school_id == school_id
    ))
    valid_term = session.scalar(select(Term).where(
        Term.id == term_id, Term.school_id == school_id, Term.year_id == year_id
    ))
    valid_class = session.scalar(select(ClassRoom).where(
        ClassRoom.id == class_id, ClassRoom.school_id == school_id
    ))
    valid_subject = session.scalar(select(Subject).where(
        Subject.id == subject_id, Subject.school_id == school_id
    ))
    if not teacher or not all([valid_year, valid_term, valid_class, valid_subject]):
        raise ValueError("Class teacher and academic records must belong to this school.")
    assignment = session.scalar(select(TeachingAssignment.id).where(
        TeachingAssignment.school_id == school_id,
        TeachingAssignment.teacher_id == teacher_id,
        TeachingAssignment.class_id == class_id,
        TeachingAssignment.subject_id == subject_id,
    ))
    if not assignment:
        raise PermissionError("Class teachers can comment only on their assigned class and subject.")

    active_students = set(session.scalars(select(Student.id).where(
        Student.school_id == school_id,
        Student.class_id == class_id,
        Student.status == "Active",
    )).all())
    configured_students = set(session.scalars(select(StudentSubject.student_id).where(
        StudentSubject.school_id == school_id,
        StudentSubject.student_id.in_(active_students) if active_students else StudentSubject.student_id == -1,
    )).all())
    assigned_to_subject = set(session.scalars(select(StudentSubject.student_id).where(
        StudentSubject.school_id == school_id,
        StudentSubject.subject_id == subject_id,
        StudentSubject.student_id.in_(active_students) if active_students else StudentSubject.student_id == -1,
    )).all())
    validated = {}
    for student_id, raw_comment in comments.items():
        if student_id not in active_students:
            raise ValueError("One or more students do not belong to this active class.")
        if student_id in configured_students and student_id not in assigned_to_subject:
            raise ValueError("A student can only receive comments for an assigned subject.")
        comment = str(raw_comment or "").strip()
        if len(comment) > 1000:
            raise ValueError("Each performance comment must be 1000 characters or fewer.")
        validated[student_id] = comment

    try:
        for student_id, comment in validated.items():
            saved = session.scalar(select(ClassTeacherComment).where(
                ClassTeacherComment.school_id == school_id,
                ClassTeacherComment.student_id == student_id,
                ClassTeacherComment.year_id == year_id,
                ClassTeacherComment.term_id == term_id,
                ClassTeacherComment.subject_id == subject_id,
            ))
            if not comment:
                if saved:
                    session.delete(saved)
                continue
            if not saved:
                saved = ClassTeacherComment(
                    school_id=school_id,
                    student_id=student_id,
                    year_id=year_id,
                    term_id=term_id,
                    class_id=class_id,
                    subject_id=subject_id,
                    teacher_id=teacher_id,
                    comment=comment,
                )
                session.add(saved)
            else:
                saved.class_id = class_id
                saved.teacher_id = teacher_id
                saved.comment = comment
        audit(
            session,
            teacher_id,
            school_id,
            "CLASS_TEACHER_COMMENTS_SAVED",
            "ClassTeacherComment",
            None,
            f"Class {class_id}; subject {subject_id}; term {term_id}",
        )
        session.commit()
    except Exception:
        session.rollback()
        raise
    return len([comment for comment in validated.values() if comment])
