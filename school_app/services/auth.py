from sqlalchemy import select, func
from school_app.models import User, School, AuditLog
from school_app.security import hash_password, verify_password
from school_app.services.common import audit


def has_super_admin(session):
    return session.scalar(select(func.count(User.id)).where(User.role == "Platform Super Administrator")) > 0


def authenticate(session, username, password):
    user = session.scalar(select(User).where(User.username == username.strip()))
    if not user or not user.is_active or not verify_password(password, user.password_hash):
        session.add(AuditLog(school_id=user.school_id if user else None, user_id=user.id if user else None,
                             action="LOGIN_FAILED", entity="User", entity_id=str(user.id) if user else None,
                             details=f"Failed login for username: {username[:80]}"))
        session.commit()
        return None
    if user.school_id:
        school = session.get(School, user.school_id)
        if not school or school.status != "Active":
            return None
    audit(session, user.id, user.school_id, "LOGIN_SUCCESS", "User", user.id)
    session.commit()
    return {
        "id": user.id, "school_id": user.school_id, "username": user.username,
        "full_name": user.full_name, "role": user.role, "email": user.email,
        "must_change_password": user.must_change_password,
    }


def create_super_admin(session, full_name, username, email, password):
    if has_super_admin(session):
        raise ValueError("A platform administrator already exists.")
    if session.scalar(select(User).where(User.username == username.strip())):
        raise ValueError("That username is already in use.")
    user = User(school_id=None, full_name=full_name.strip(), username=username.strip(),
                email=email.strip().lower() if email else None,
                password_hash=hash_password(password), role="Platform Super Administrator")
    session.add(user)
    session.commit()
    audit(session, user.id, None, "SUPER_ADMIN_CREATED", "User", user.id)
    session.commit()
    return user


def register_school(session, school_data, head_data):
    """Create school and first Headteacher atomically."""
    for field, max_length in {
        "registration_number": 80,
        "po_box": 80,
        "uneb_center_number": 80,
    }.items():
        if len(str(school_data.get(field) or "").strip()) > max_length:
            raise ValueError(f"{field.replace('_', ' ').capitalize()} must be {max_length} characters or fewer.")
    if session.scalar(select(User).where(User.username == head_data["username"].strip())):
        raise ValueError("That username is already in use.")
    school = School(**school_data)
    session.add(school)
    session.flush()
    user = User(school_id=school.id, full_name=head_data["full_name"].strip(),
                username=head_data["username"].strip(),
                email=head_data.get("email", "").strip().lower() or None,
                phone=head_data.get("phone"), password_hash=hash_password(head_data["password"]),
                role="Headteacher", must_change_password=False)
    session.add(user)
    session.flush()
    audit(session, user.id, school.id, "SCHOOL_REGISTERED", "School", school.id, school.name)
    session.commit()
    return school, user


def update_school_profile(session, school_id, profile_data, updated_by):
    actor = session.scalar(select(User).where(
        User.id == updated_by,
        User.school_id.is_(None),
        User.role == "Platform Super Administrator",
        User.is_active.is_(True),
    ))
    if not actor:
        raise PermissionError("Only an active Platform Super Administrator can edit school details.")
    school = session.get(School, school_id)
    if not school:
        raise ValueError("School not found.")

    fields = {
        "name": 180,
        "registration_number": 80,
        "po_box": 80,
        "uneb_center_number": 80,
        "school_type": 40,
        "education_levels": 180,
        "ownership": 100,
        "address": 250,
        "district": 100,
        "region": 100,
        "phone": 40,
        "email": 160,
        "logo_path": 300,
    }
    unsupported_fields = set(profile_data) - set(fields)
    if unsupported_fields:
        raise ValueError("The school profile contains unsupported fields.")
    for field, max_length in fields.items():
        if field not in profile_data:
            continue
        raw_value = profile_data[field]
        value = str(raw_value).strip() if raw_value is not None else ""
        if field == "name" and not value:
            raise ValueError("School name is required.")
        if len(value) > max_length:
            raise ValueError(f"{field.replace('_', ' ').capitalize()} must be {max_length} characters or fewer.")
        setattr(school, field, value or None)

    audit(session, updated_by, school.id, "SCHOOL_PROFILE_UPDATED", "School", school.id)
    session.commit()
    return school


def create_user(session, school_id, user_data, created_by):
    if session.scalar(select(User).where(User.username == user_data["username"].strip())):
        raise ValueError("That username is already in use.")
    email = user_data.get("email", "").strip().lower() or None
    if email and session.scalar(select(User).where(User.email == email)):
        raise ValueError("That email address is already in use.")
    user = User(school_id=school_id, full_name=user_data["full_name"].strip(),
                username=user_data["username"].strip(), email=email,
                phone=user_data.get("phone"), role=user_data["role"],
                password_hash=hash_password(user_data["password"]), must_change_password=True)
    session.add(user)
    session.flush()
    audit(session, created_by, school_id, "USER_CREATED", "User", user.id, f"{user.role}: {user.username}")
    session.commit()
    return user


def update_school_user(session, school_id, user_id, user_data, updated_by):
    user = session.scalar(select(User).where(
        User.id == user_id, User.school_id == school_id
    ))
    if not user:
        raise ValueError("User account not found in this school.")
    full_name = user_data.get("full_name", "").strip()
    username = user_data.get("username", "").strip()
    if not full_name or not username:
        raise ValueError("Full name and username are required.")
    duplicate_username = session.scalar(select(User).where(
        User.username == username, User.id != user_id
    ))
    if duplicate_username:
        raise ValueError("That username is already in use.")
    email = user_data.get("email", "").strip().lower() or None
    if email and session.scalar(select(User).where(User.email == email, User.id != user_id)):
        raise ValueError("That email address is already in use.")
    user.full_name = full_name
    user.username = username
    user.email = email
    user.phone = user_data.get("phone", "").strip() or None
    audit(session, updated_by, school_id, "USER_UPDATED", "User", user.id)
    session.commit()
    return user


def reset_school_user_password(session, school_id, user_id, temporary_password, reset_by):
    user = session.scalar(select(User).where(
        User.id == user_id, User.school_id == school_id
    ))
    if not user:
        raise ValueError("User account not found in this school.")
    user.password_hash = hash_password(temporary_password)
    user.must_change_password = True
    audit(session, reset_by, school_id, "PASSWORD_RESET", "User", user.id)
    session.commit()
    return user


def change_password(session, user_id, new_password):
    user = session.get(User, user_id)
    if not user:
        raise ValueError("User account not found.")
    user.password_hash = hash_password(new_password)
    user.must_change_password = False
    audit(session, user_id, user.school_id, "PASSWORD_CHANGED", "User", user_id)
    session.commit()
