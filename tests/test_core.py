from io import BytesIO
import re
from sqlalchemy import create_engine, select, text, inspect
from sqlalchemy.orm import sessionmaker
from school_app.database import Base, upgrade_school_profile_columns
from school_app.models import (
    School, User, Student, StudentSubject, AcademicYear, Term, ClassRoom, Stream, Subject,
    MarkSheet, Mark, FeeStructure, FeeCharge, FeeCredit, FeePayment,
    TeachingAssignment, MarkCorrectionRequest, ClassTeacherComment, ParentStudent, Requirement,
    RequirementSubmission, Attendance, AuditLog, GradeBand,
)
from school_app.security import hash_password, verify_password
from school_app.services.auth import (
    reset_school_user_password, update_school_user, update_school_profile,
)
from school_app.services.academics import (
    DEFAULT_GRADING_SCALES, grade, get_grading_scale, resolve_grading_framework,
    save_grading_scale, save_marksheet, submit_marksheet, confirm_marksheet,
    save_class_teacher_comments, set_student_subjects,
)
from school_app.services.students import (
    delete_student, import_students_by_name, parse_student_names_csv,
    update_student, update_students,
)
from school_app.services.operations import (
    add_subject, create_requirement, delete_requirement, record_requirement,
    update_requirement,
)
from school_app.services.student_photos import save_student_photo, student_photo_path
from school_app.reporting import receipt_pdf, report_card_pdf, report_cards_pdf
from PIL import Image
from school_app.services.finance import (
    delete_fee_line, record_payment, set_fee_line, student_balance, update_fee_line,
)
from datetime import date
import pytest

@pytest.fixture
def db():
    engine = create_engine("sqlite:///:memory:", connect_args={"check_same_thread": False})
    Base.metadata.create_all(engine)
    Session = sessionmaker(bind=engine, expire_on_commit=False)
    s = Session()
    yield s
    s.close(); engine.dispose()


def seed_school(db):
    school=School(name="Test School")
    db.add(school); db.flush()
    user=User(school_id=school.id,username="teacher",full_name="Teacher User",password_hash=hash_password("StrongPass123"),role="Teacher")
    admin=User(school_id=school.id,username="admin",full_name="Head Teacher",password_hash=hash_password("StrongPass123"),role="Headteacher")
    cl=ClassRoom(school_id=school.id,name="S.4")
    subject=Subject(school_id=school.id,name="Physics",code="PHY")
    year=AcademicYear(school_id=school.id,name="2027",is_active=True)
    db.add_all([user,admin,cl,subject,year]); db.flush()
    term=Term(school_id=school.id,year_id=year.id,number=1,name="Term 1")
    db.add(term); db.flush()
    db.add(TeachingAssignment(school_id=school.id, class_id=cl.id, subject_id=subject.id, teacher_id=user.id))
    student=Student(school_id=school.id,admission_no="A001",full_name="Learner One",class_id=cl.id,admission_date=date.today())
    db.add(student); db.commit()
    return school,user,admin,cl,subject,year,term,student


def test_password_hashing():
    hashed=hash_password("StrongPass123")
    assert verify_password("StrongPass123",hashed)
    assert not verify_password("WrongPass123",hashed)


def test_grade_boundaries():
    assert grade(80)[0]=="A"
    assert grade(79.99)[0]=="B"
    assert grade(70)[0]=="B"
    assert grade(60)[0]=="C"
    assert grade(50)[0]=="D"
    assert grade(49.99)[0]=="E"
    assert grade(None)[0]=="—"


def test_uneb_grading_frameworks_and_custom_scale(db):
    school,teacher,admin,cl,subject,year,term,student=seed_school(db)
    cl.level="Primary"; cl.name="P.7"
    assert resolve_grading_framework(cl)=="PLE"
    assert grade(89.9,DEFAULT_GRADING_SCALES["PLE"])==("D2","Distinction 2 — Excellent understanding")
    cl.level="Lower Secondary"; cl.name="S.4"
    assert resolve_grading_framework(cl)=="UCE"
    assert grade(80,DEFAULT_GRADING_SCALES["UCE"])[0]=="A"
    cl.level="Upper Secondary"; cl.name="S.5"
    assert resolve_grading_framework(cl)=="UACE"
    assert grade(85,DEFAULT_GRADING_SCALES["UACE"])[0]=="D1"

    custom_scale=[
        {"grade":"A+","min_score":90,"descriptor":"Outstanding"},
        {"grade":"B","min_score":0,"descriptor":"Developing"},
    ]
    saved=save_grading_scale(db,school.id,"UCE",custom_scale,admin.id)
    assert grade(90,saved)==("A+","Outstanding")
    assert grade(89.9,saved)==("B","Developing")
    assert db.scalar(select(GradeBand.grade).where(
        GradeBand.school_id==school.id,GradeBand.framework=="UCE",
        GradeBand.min_score==90,
    ))=="A+"
    with pytest.raises(ValueError,match="0%"):
        save_grading_scale(db,school.id,"UCE",custom_scale[:1],admin.id)
    with pytest.raises(PermissionError):
        save_grading_scale(db,school.id,"UCE",custom_scale,teacher.id)


def test_marksheet_locking(db):
    school,teacher,admin,cl,subject,year,term,student=seed_school(db)
    sheet=save_marksheet(db,school.id,year.id,term.id,cl.id,subject.id,"Midterm",teacher.id,{student.id:76},"Teacher")
    submit_marksheet(db,school.id,sheet.id,teacher.id)
    confirm_marksheet(db,school.id,sheet.id,admin.id,"Headteacher")
    with pytest.raises(ValueError):
        save_marksheet(db,school.id,year.id,term.id,cl.id,subject.id,"Midterm",teacher.id,{student.id:95},"Teacher")
    confirmed_at=sheet.confirmed_at
    deputy=User(
        school_id=school.id,username="deputy",full_name="Deputy",
        password_hash=hash_password("StrongPass123"),role="Deputy Headteacher",
    )
    dos=User(
        school_id=school.id,username="dos",full_name="Director",
        password_hash=hash_password("StrongPass123"),role="Director of Studies",
    )
    db.add_all([deputy,dos]); db.commit()
    for leader in [admin,deputy,dos]:
        updated=save_marksheet(
            db,school.id,year.id,term.id,cl.id,subject.id,"Midterm",
            leader.id,{student.id:90},leader.role,
        )
        assert updated.status=="Confirmed"
        assert updated.confirmed_at==confirmed_at
        assert db.scalar(select(Mark.score).where(Mark.sheet_id==sheet.id))==90


def test_class_teacher_comments_are_limited_to_assigned_class_subject(db):
    school,teacher,admin,cl,subject,year,term,student=seed_school(db)
    class_teacher=User(
        school_id=school.id,username="class.teacher",full_name="Class Teacher",
        password_hash=hash_password("StrongPass123"),role="Class Teacher",
    )
    db.add(class_teacher); db.flush()
    db.add(TeachingAssignment(
        school_id=school.id,class_id=cl.id,subject_id=subject.id,
        teacher_id=class_teacher.id,
    ))
    db.commit()

    saved_count=save_class_teacher_comments(
        db,school.id,year.id,term.id,cl.id,subject.id,class_teacher.id,
        {student.id:"Strong progress; keep practising problem solving."},
    )
    comment=db.scalar(select(ClassTeacherComment).where(
        ClassTeacherComment.student_id==student.id,
        ClassTeacherComment.subject_id==subject.id,
    ))
    assert saved_count==1
    assert comment.comment=="Strong progress; keep practising problem solving."

    save_class_teacher_comments(
        db,school.id,year.id,term.id,cl.id,subject.id,class_teacher.id,
        {student.id:"Excellent improvement."},
    )
    db.refresh(comment)
    assert comment.comment=="Excellent improvement."

    unassigned_class=ClassRoom(school_id=school.id,name="S.3")
    db.add(unassigned_class); db.commit()
    with pytest.raises(PermissionError,match="assigned class and subject"):
        save_class_teacher_comments(
            db,school.id,year.id,term.id,unassigned_class.id,subject.id,class_teacher.id,
            {student.id:"Unauthorised comment"},
        )
    with pytest.raises(ValueError,match="Class teacher"):
        save_class_teacher_comments(
            db,school.id,year.id,term.id,cl.id,subject.id,teacher.id,
            {student.id:"Wrong role"},
        )


def test_balance_and_payment(db):
    school,teacher,admin,cl,subject,year,term,student=seed_school(db)
    db.add(FeeCharge(school_id=school.id,student_id=student.id,year_id=year.id,term_id=term.id,description="Tuition",amount=500000,created_by=admin.id))
    db.commit()
    payment=record_payment(db,school.id,student.id,year.id,term.id,200000,"Cash",None,admin.id)
    balance=student_balance(db,school.id,student.id,year.id,term.id)
    assert float(balance["charges"])==500000
    assert float(balance["payments"])==200000
    assert float(balance["balance"])==300000
    assert payment.receipt_no


def test_payment_cannot_cross_school_boundary(db):
    school_a, teacher_a, admin_a, cl_a, subject_a, year_a, term_a, student_a = seed_school(db)
    school_b = School(name="Other School")
    db.add(school_b); db.commit()
    with pytest.raises(ValueError):
        record_payment(db, school_b.id, student_a.id, year_a.id, term_a.id, 1000, "Cash", None, admin_a.id)


def test_headteacher_can_edit_and_delete_fee_structure_without_rewriting_charges(db):
    school,teacher,admin,cl,subject,year,term,student=seed_school(db)
    line=set_fee_line(db,school.id,year.id,term.id,cl.id,"All","Tuition",100000)
    charge=FeeCharge(
        school_id=school.id,student_id=student.id,year_id=year.id,term_id=term.id,
        description="Tuition",amount=100000,created_by=admin.id,
    )
    db.add(charge); db.commit()
    update_fee_line(
        db,school.id,line.id,year.id,term.id,cl.id,"Day","Tuition (revised)",125000,admin.id
    )
    assert line.item_name=="Tuition (revised)"
    assert float(line.amount)==125000
    assert charge.description=="Tuition"
    with pytest.raises(PermissionError):
        update_fee_line(db,school.id,line.id,year.id,term.id,cl.id,"All","Wrong",0,teacher.id)
    delete_fee_line(db,school.id,line.id,admin.id)
    assert db.get(FeeStructure,line.id) is None
    assert db.get(FeeCharge,charge.id) is not None


def test_headteacher_can_edit_and_delete_requirements(db):
    school,teacher,admin,cl,subject,year,term,student=seed_school(db)
    req=create_requirement(db,school.id,year.id,term.id,cl.id,"Exercise book",2,"Book",True)
    submission=record_requirement(db,school.id,req.id,student.id,1,admin.id,"One received")
    update_requirement(
        db,school.id,req.id,year.id,term.id,cl.id,"Exercise books",1,"Books",False,None,admin.id
    )
    assert req.name=="Exercise books"
    assert submission.quantity_received==1
    assert submission.status=="Received"
    with pytest.raises(ValueError,match="cannot be moved"):
        update_requirement(
            db,school.id,req.id,year.id,term.id,cl.id+100,"Moved",3,"Books",False,None,admin.id
        )
    with pytest.raises(PermissionError):
        delete_requirement(db,school.id,req.id,teacher.id)
    delete_requirement(db,school.id,req.id,admin.id)
    assert db.get(Requirement,req.id) is None
    assert db.get(RequirementSubmission,submission.id) is None


def test_permanent_student_deletion_removes_related_records_and_photo(db,tmp_path,monkeypatch):
    import school_app.services.student_photos as student_photos

    monkeypatch.setattr(student_photos,"UPLOAD_DIR",tmp_path)
    school,teacher,admin,cl,subject,year,term,student=seed_school(db)
    image_bytes=BytesIO()
    Image.new("RGB",(80,100),color="blue").save(image_bytes,format="PNG")
    photo_path=save_student_photo(db,school.id,student.id,image_bytes.getvalue(),admin.id)
    sheet=MarkSheet(
        school_id=school.id,year_id=year.id,term_id=term.id,class_id=cl.id,
        subject_id=subject.id,assessment="BOT",teacher_id=teacher.id,
    )
    req=Requirement(
        school_id=school.id,year_id=year.id,term_id=term.id,class_id=cl.id,
        name="Exercise book",quantity=1,unit="Book",
    )
    db.add_all([sheet,req]); db.flush()
    mark=Mark(school_id=school.id,sheet_id=sheet.id,student_id=student.id,score=80)
    db.add(mark); db.flush()
    db.add_all([
        StudentSubject(
            school_id=school.id,student_id=student.id,
            subject_id=subject.id,category="Compulsory",
        ),
        ClassTeacherComment(
            school_id=school.id,student_id=student.id,year_id=year.id,term_id=term.id,
            class_id=cl.id,subject_id=subject.id,teacher_id=teacher.id,
            comment="Keep practising.",
        ),
        MarkCorrectionRequest(
            school_id=school.id,mark_id=mark.id,requested_by=teacher.id,
            requested_score=85,reason="Data entry correction",
        ),
        ParentStudent(school_id=school.id,parent_id=teacher.id,student_id=student.id),
        RequirementSubmission(school_id=school.id,requirement_id=req.id,student_id=student.id),
        Attendance(
            school_id=school.id,student_id=student.id,attendance_date=date.today(),
            recorded_by=admin.id,
        ),
        FeeCharge(
            school_id=school.id,student_id=student.id,year_id=year.id,term_id=term.id,
            description="Tuition",amount=1000,created_by=admin.id,
        ),
        FeeCredit(
            school_id=school.id,student_id=student.id,year_id=year.id,term_id=term.id,
            amount=100,reason="Waiver",approved_by=admin.id,
        ),
    ])
    db.commit()
    payment=record_payment(db,school.id,student.id,year.id,term.id,250,"Cash",None,admin.id)

    with pytest.raises(PermissionError):
        delete_student(db,school.id,student.id,teacher.id)
    result=delete_student(db,school.id,student.id,admin.id)
    assert result=={"dependent_records":10,"photo_cleanup_error":None}
    assert not photo_path.exists()
    assert db.get(Student,student.id) is None
    assert db.get(Mark,mark.id) is None
    assert db.get(FeePayment,payment.id) is None
    assert db.scalar(select(StudentSubject).where(
        StudentSubject.student_id==student.id,
    )) is None
    assert db.scalar(select(AuditLog).where(
        AuditLog.action=="STUDENT_PERMANENTLY_DELETED"
    )) is not None


def test_import_student_names_from_csv_and_edit_profiles(db):
    school, teacher, admin, cl, subject, year, term, existing = seed_school(db)
    names = parse_student_names_csv(
        b"Surname,Given Names,Extra data\r\nTwo,Learner,ignored\r\nThree,Learner,also ignored\r\n"
    )
    imported = import_students_by_name(db, school.id, names, cl.id, admin.id)
    assert [student.full_name for student in imported] == ["Two Learner", "Three Learner"]
    assert [student.admission_no for student in imported] == ["IMP-000001", "IMP-000002"]
    assert all(student.class_id == cl.id for student in imported)

    update_students(db, school.id, [
        (student.id, {"full_name": f"Edited {student.full_name}", "gender": "Female"})
        for student in imported
    ], admin.id)
    assert [student.full_name for student in imported] == ["Edited Two Learner", "Edited Three Learner"]
    assert all(student.gender == "Female" for student in imported)
    updated = update_student(db, school.id, imported[0].id, {
        "admission_no": "A002",
    }, admin.id)
    assert updated.admission_no == "A002"
    with pytest.raises(ValueError):
        update_student(db, school.id, imported[0].id, {
            "full_name": updated.full_name,
            "admission_no": existing.admission_no,
        }, admin.id)


def test_student_csv_requires_surname_and_given_names():
    with pytest.raises(ValueError, match="column 1"):
        parse_student_names_csv(b"OnlyOneColumn\n")


def test_student_photo_is_saved_and_embedded_in_report(db, tmp_path, monkeypatch):
    import school_app.services.student_photos as student_photos

    monkeypatch.setattr(student_photos, "UPLOAD_DIR", tmp_path)
    school, teacher, admin, cl, subject, year, term, student = seed_school(db)
    image_bytes = BytesIO()
    Image.new("RGB", (80, 100), color="blue").save(image_bytes, format="PNG")

    photo_path = save_student_photo(db, school.id, student.id, image_bytes.getvalue(), admin.id)
    assert photo_path.is_file()
    assert student_photo_path(student) == photo_path

    pdf = report_card_pdf(
        school,
        student,
        year.name,
        term.name,
        [{"subject": "Physics", "BOT": 80, "Midterm": 85, "EOT": 90, "final": 87, "grade": "A"}],
        photo_path=photo_path,
    )
    assert b"/Subtype /Image" in pdf

    with pytest.raises(ValueError, match="valid passport photo"):
        save_student_photo(db, school.id, student.id, b"not an image", admin.id)


def test_staff_account_update_and_password_reset(db):
    school, teacher, admin, cl, subject, year, term, student = seed_school(db)
    update_school_user(db, school.id, teacher.id, {
        "full_name": "Updated Teacher",
        "username": "teacher.updated",
        "email": "teacher@example.com",
        "phone": "0700000000",
    }, admin.id)
    reset_school_user_password(db, school.id, teacher.id, "Temporary123", admin.id)
    db.refresh(teacher)
    assert teacher.full_name == "Updated Teacher"
    assert teacher.username == "teacher.updated"
    assert teacher.must_change_password
    assert verify_password("Temporary123", teacher.password_hash)


def test_school_profile_update_is_super_admin_only(db):
    school,teacher,admin,cl,subject,year,term,student=seed_school(db)
    platform_admin=User(
        school_id=None,username="platform.admin",full_name="Platform Admin",
        password_hash=hash_password("StrongPass123"),
        role="Platform Super Administrator",
    )
    db.add(platform_admin)
    db.commit()

    updated=update_school_profile(db,school.id,{
        "name":"Updated School",
        "registration_number":"REG-123",
        "po_box":"P.O. Box 42",
        "uneb_center_number":"U1234",
    },platform_admin.id)
    assert updated.name=="Updated School"
    assert updated.registration_number=="REG-123"
    assert updated.po_box=="P.O. Box 42"
    assert updated.uneb_center_number=="U1234"

    with pytest.raises(PermissionError,match="Platform Super Administrator"):
        update_school_profile(db,school.id,{"name":"Not allowed"},admin.id)
    with pytest.raises(ValueError,match="80 characters"):
        update_school_profile(db,school.id,{"po_box":"x"*81},platform_admin.id)


def test_init_db_upgrade_adds_school_profile_columns_idempotently():
    engine=create_engine("sqlite:///:memory:")
    with engine.begin() as connection:
        connection.execute(text(
            "CREATE TABLE schools (id INTEGER PRIMARY KEY, name VARCHAR(180) NOT NULL)"
        ))
    upgrade_school_profile_columns(engine)
    upgrade_school_profile_columns(engine)
    columns={column["name"] for column in inspect(engine).get_columns("schools")}
    assert {"po_box","uneb_center_number"}.issubset(columns)
    engine.dispose()


def test_student_subject_assignments_limit_marks_to_enrolled_subjects(db):
    school,teacher,admin,cl,physics,year,term,student=seed_school(db)
    chemistry=Subject(school_id=school.id,name="Chemistry",code="CHE")
    second_student=Student(
        school_id=school.id,admission_no="A002",full_name="Learner Two",
        class_id=cl.id,admission_date=date.today(),
    )
    db.add_all([chemistry,second_student])
    db.commit()

    with pytest.raises(PermissionError):
        set_student_subjects(
            db,school.id,student.id,{physics.id:"Compulsory"},teacher.id,teacher.role,
        )
    set_student_subjects(
        db,school.id,student.id,{physics.id:"Compulsory"},admin.id,admin.role,
    )
    set_student_subjects(
        db,school.id,second_student.id,{chemistry.id:"Elective"},admin.id,admin.role,
    )
    with pytest.raises(ValueError,match="assigned subject"):
        save_marksheet(
            db,school.id,year.id,term.id,cl.id,physics.id,"Midterm",
            teacher.id,{second_student.id:75},"Teacher",
        )
    db.rollback()

    sheet=save_marksheet(
        db,school.id,year.id,term.id,cl.id,physics.id,"Midterm",
        teacher.id,{student.id:82},"Teacher",
    )
    assert db.scalar(select(Mark.score).where(Mark.sheet_id==sheet.id))==82
    assert db.scalar(select(StudentSubject.category).where(
        StudentSubject.student_id==student.id,
        StudentSubject.subject_id==physics.id,
    ))=="Compulsory"


def test_changing_student_class_clears_previous_subject_assignments(db):
    school,teacher,admin,cl,subject,year,term,student=seed_school(db)
    next_class=ClassRoom(school_id=school.id,name="S.5",level="Upper Secondary")
    db.add(next_class)
    db.flush()
    set_student_subjects(
        db,school.id,student.id,{subject.id:"Principal"},admin.id,admin.role,
    )

    update_student(
        db,school.id,student.id,{"class_id":next_class.id},admin.id,
    )

    assert db.scalar(select(StudentSubject).where(
        StudentSubject.student_id==student.id,
    )) is None


def test_bulk_reports_generate_one_page_per_student_and_include_school_logo(db,tmp_path):
    school,teacher,admin,cl,subject,year,term,student=seed_school(db)
    second_student=Student(
        school_id=school.id,admission_no="A002",full_name="Learner Two",
        class_id=cl.id,admission_date=date.today(),
    )
    logo_path=tmp_path/"school-logo.png"
    Image.new("RGB",(80,80),color="blue").save(logo_path,format="PNG")
    school.logo_path=str(logo_path)
    school.po_box="42"
    db.add(second_student)
    db.commit()
    payment=record_payment(
        db,school.id,student.id,year.id,term.id,1000,"Cash",None,admin.id,
    )
    receipt=receipt_pdf(school,student,payment,0,year.name,term.name)
    assert b"/Subtype /Image" in receipt
    report_data={
        "year_name":year.name,
        "term_name":term.name,
        "rows":[{
            "subject":"Physics","BOT":80,"Midterm":85,"EOT":90,
            "final":87,"grade":"A","grade_descriptor":"Excellent",
            "teacher_initials":"TU",
        }],
        "report_type":"End of Term Report",
        "class_name":cl.name,
        "class_level":"Lower Secondary",
        "class_position":1,
        "class_size":2,
        "fee_balance":2500,
    }
    pdf=report_cards_pdf(school,[
        {"student":student,**report_data},
        {"student":second_student,**report_data,"class_position":2},
    ])
    assert len(re.findall(rb"/Type\s*/Page\b",pdf))==2
    assert b"/Subtype /Image" in pdf


def test_student_and_staff_edits_stay_within_school(db):
    school, teacher, admin, cl, subject, year, term, student = seed_school(db)
    other_school = School(name="Other School")
    db.add(other_school)
    db.flush()
    other_class = ClassRoom(school_id=other_school.id, name="S.4")
    db.add(other_class)
    db.flush()
    other_stream = Stream(school_id=other_school.id, class_id=other_class.id, name="East")
    db.add(other_stream)
    second_student = Student(
        school_id=school.id,
        admission_no="A002",
        full_name="Learner Two",
        class_id=cl.id,
        admission_date=date.today(),
    )
    db.add(second_student)
    db.commit()

    with pytest.raises(ValueError):
        update_student(db, school.id, student.id, {
            "full_name": "Invalid update",
            "class_id": cl.id,
            "stream_id": other_stream.id,
        }, admin.id)
    with pytest.raises(ValueError):
        update_students(db, school.id, [
            (student.id, {"full_name": "Should not be saved"}),
            (second_student.id, {"class_id": cl.id, "stream_id": other_stream.id}),
        ], admin.id)
    db.refresh(student)
    assert student.full_name == "Learner One"
    with pytest.raises(ValueError):
        update_school_user(db, other_school.id, teacher.id, {
            "full_name": "Invalid update",
            "username": "invalid",
        }, admin.id)
    with pytest.raises(ValueError):
        reset_school_user_password(db, other_school.id, teacher.id, "Temporary123", admin.id)
    with pytest.raises(ValueError):
        add_subject(db, school.id, "", "")
