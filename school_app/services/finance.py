from datetime import datetime
from decimal import Decimal
from sqlalchemy import select, func
from school_app.models import FeeStructure, FeeCharge, FeeCredit, FeePayment, Student
from school_app.services.common import audit


def money(value):
    return Decimal(str(value or 0)).quantize(Decimal("0.01"))


def set_fee_line(session, school_id, year_id, term_id, class_id, boarding_status, item_name, amount):
    item_name, amount = _validate_fee_line(
        session, school_id, year_id, term_id, class_id, boarding_status, item_name, amount
    )
    line = FeeStructure(school_id=school_id, year_id=year_id, term_id=term_id,
                        class_id=class_id, boarding_status=boarding_status,
                        item_name=item_name.strip(), amount=amount)
    session.add(line)
    session.commit()
    return line


def _validate_fee_line(session, school_id, year_id, term_id, class_id, boarding_status, item_name, amount):
    from school_app.models import AcademicYear, Term, ClassRoom
    valid_year = session.scalar(select(AcademicYear).where(
        AcademicYear.id == year_id, AcademicYear.school_id == school_id
    ))
    valid_term = session.scalar(select(Term).where(
        Term.id == term_id, Term.school_id == school_id, Term.year_id == year_id
    ))
    valid_class = session.scalar(select(ClassRoom).where(
        ClassRoom.id == class_id, ClassRoom.school_id == school_id
    ))
    if not all([valid_year, valid_term, valid_class]):
        raise ValueError("Year, term and class must belong to this school, and the term must belong to the year.")
    if boarding_status not in {"All", "Day", "Boarding"}:
        raise ValueError("Select a valid student category.")
    item_name = str(item_name).strip()
    if not item_name or len(item_name) > 120:
        raise ValueError("Fee item name is required and must be 120 characters or fewer.")
    amount = money(amount)
    if not amount.is_finite() or amount < 0:
        raise ValueError("Fee amount must be a finite nonnegative amount.")
    return item_name, amount


def _require_headteacher(session, school_id, user_id):
    from school_app.models import User
    actor = session.scalar(select(User).where(
        User.id == user_id,
        User.school_id == school_id,
        User.role == "Headteacher",
        User.is_active.is_(True),
    ))
    if not actor:
        raise PermissionError("Only an active Headteacher can edit or delete saved fee items.")


def update_fee_line(session, school_id, line_id, year_id, term_id, class_id,
                    boarding_status, item_name, amount, user_id):
    from school_app.models import FeeStructure
    _require_headteacher(session, school_id, user_id)
    line = session.scalar(select(FeeStructure).where(
        FeeStructure.id == line_id, FeeStructure.school_id == school_id
    ))
    if not line:
        raise ValueError("Saved fee item not found.")
    item_name, amount = _validate_fee_line(
        session, school_id, year_id, term_id, class_id, boarding_status, item_name, amount
    )
    line.year_id, line.term_id, line.class_id = year_id, term_id, class_id
    line.boarding_status, line.item_name, line.amount = boarding_status, item_name, amount
    audit(session, user_id, school_id, "FEE_ITEM_UPDATED", "FeeStructure", line.id, item_name)
    session.commit()
    return line


def delete_fee_line(session, school_id, line_id, user_id):
    from school_app.models import FeeStructure
    _require_headteacher(session, school_id, user_id)
    line = session.scalar(select(FeeStructure).where(
        FeeStructure.id == line_id, FeeStructure.school_id == school_id
    ))
    if not line:
        raise ValueError("Saved fee item not found.")
    audit(session, user_id, school_id, "FEE_ITEM_DELETED", "FeeStructure", line.id, line.item_name)
    session.delete(line)
    session.commit()
    return line


def issue_class_charges(session, school_id, year_id, term_id, class_id, user_id):
    lines = list(session.scalars(select(FeeStructure).where(
        FeeStructure.school_id == school_id, FeeStructure.year_id == year_id,
        FeeStructure.term_id == term_id, FeeStructure.class_id == class_id)).all())
    students = list(session.scalars(select(Student).where(
        Student.school_id == school_id, Student.class_id == class_id, Student.status == "Active")).all())
    if not lines or not students:
        raise ValueError("Add fee items and active students to this class before issuing charges.")
    count = 0
    for student in students:
        for line in lines:
            if line.boarding_status not in ("All", student.boarding_status):
                continue
            # Avoid duplicates if the charge action is repeated.
            exists = session.scalar(select(FeeCharge.id).where(
                FeeCharge.school_id == school_id, FeeCharge.student_id == student.id,
                FeeCharge.year_id == year_id, FeeCharge.term_id == term_id,
                FeeCharge.description == line.item_name))
            if not exists:
                session.add(FeeCharge(school_id=school_id, student_id=student.id, year_id=year_id,
                    term_id=term_id, description=line.item_name, amount=line.amount, created_by=user_id))
                count += 1
    audit(session, user_id, school_id, "CLASS_FEES_ISSUED", "FeeCharge", None,
          f"Class {class_id}; created {count} charges")
    session.commit()
    return count


def student_balance(session, school_id, student_id, year_id=None, term_id=None):
    charges_q = select(func.coalesce(func.sum(FeeCharge.amount), 0)).where(
        FeeCharge.school_id == school_id, FeeCharge.student_id == student_id)
    credits_q = select(func.coalesce(func.sum(FeeCredit.amount), 0)).where(
        FeeCredit.school_id == school_id, FeeCredit.student_id == student_id)
    payments_q = select(func.coalesce(func.sum(FeePayment.amount), 0)).where(
        FeePayment.school_id == school_id, FeePayment.student_id == student_id, FeePayment.is_reversed.is_(False))
    if year_id:
        charges_q = charges_q.where(FeeCharge.year_id == year_id)
        credits_q = credits_q.where(FeeCredit.year_id == year_id)
        payments_q = payments_q.where(FeePayment.year_id == year_id)
    if term_id:
        charges_q = charges_q.where(FeeCharge.term_id == term_id)
        credits_q = credits_q.where(FeeCredit.term_id == term_id)
        payments_q = payments_q.where(FeePayment.term_id == term_id)
    charges = money(session.scalar(charges_q))
    credits = money(session.scalar(credits_q))
    payments = money(session.scalar(payments_q))
    return {"charges": charges, "credits": credits, "payments": payments,
            "balance": charges - credits - payments}


def record_payment(session, school_id, student_id, year_id, term_id, amount, method, reference, received_by):
    amount = money(amount)
    if amount <= 0:
        raise ValueError("Payment amount must be greater than zero.")
    from school_app.models import AcademicYear, Term
    student = session.scalar(select(Student).where(Student.id == student_id, Student.school_id == school_id))
    valid_year = session.scalar(select(AcademicYear).where(AcademicYear.id == year_id, AcademicYear.school_id == school_id))
    valid_term = session.scalar(select(Term).where(Term.id == term_id, Term.school_id == school_id, Term.year_id == year_id))
    if not student or not valid_year or not valid_term:
        raise ValueError("Student, academic year and term must belong to this school; term must belong to year.")
    receipt = f"{school_id}-{datetime.utcnow():%Y%m%d%H%M%S}-{student_id}-{int(amount)}"
    # A microsecond suffix makes collisions extremely unlikely and DB unique constraint is the final guard.
    receipt += f"-{datetime.utcnow().microsecond:06d}"
    payment = FeePayment(school_id=school_id, student_id=student_id, year_id=year_id,
        term_id=term_id, receipt_no=receipt, amount=amount, method=method,
        reference=reference, received_by=received_by)
    session.add(payment)
    session.flush()
    audit(session, received_by, school_id, "FEE_PAYMENT_RECORDED", "FeePayment", payment.id,
          f"Receipt {receipt}; UGX {amount}")
    session.commit()
    return payment


def record_credit(session, school_id, student_id, year_id, term_id, amount, reason, approved_by):
    from school_app.models import AcademicYear, Term
    amount = money(amount)
    if amount <= 0:
        raise ValueError("Credit/waiver amount must be greater than zero.")
    valid_student = session.scalar(select(Student).where(Student.id == student_id, Student.school_id == school_id))
    valid_year = session.scalar(select(AcademicYear).where(AcademicYear.id == year_id, AcademicYear.school_id == school_id))
    valid_term = session.scalar(select(Term).where(Term.id == term_id, Term.school_id == school_id, Term.year_id == year_id))
    if not all([valid_student, valid_year, valid_term]):
        raise ValueError("Student, academic year and term must belong to this school.")
    credit = FeeCredit(school_id=school_id, student_id=student_id, year_id=year_id,
                       term_id=term_id, amount=amount, reason=reason, approved_by=approved_by)
    session.add(credit)
    audit(session, approved_by, school_id, "FEE_CREDIT_CREATED", "FeeCredit", None, reason)
    session.commit()
    return credit


def reverse_payment(session, school_id, payment_id, user_id, reason):
    payment = session.scalar(select(FeePayment).where(FeePayment.id == payment_id, FeePayment.school_id == school_id))
    if not payment:
        raise ValueError("Payment not found.")
    if payment.is_reversed:
        raise ValueError("This payment has already been reversed.")
    payment.is_reversed = True
    payment.reversal_reason = reason
    audit(session, user_id, school_id, "PAYMENT_REVERSED", "FeePayment", payment.id, reason)
    session.commit()
    return payment
