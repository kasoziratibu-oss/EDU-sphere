from io import BytesIO
from pathlib import Path
from uuid import uuid4

from PIL import Image, ImageOps, UnidentifiedImageError
from sqlalchemy import select

from school_app.config import UPLOAD_DIR
from school_app.models import Student
from school_app.services.common import audit

MAX_PHOTO_BYTES = 10 * 1024 * 1024
MAX_PHOTO_PIXELS = 20_000_000


def _normalized_jpeg(content: bytes) -> bytes:
    if not content:
        raise ValueError("Choose a passport photo to upload.")
    if len(content) > MAX_PHOTO_BYTES:
        raise ValueError("Passport photos must be 10 MB or smaller.")

    try:
        with Image.open(BytesIO(content)) as image:
            if image.format not in {"JPEG", "PNG"}:
                raise ValueError("Upload a JPEG or PNG passport photo.")
            if image.width * image.height > MAX_PHOTO_PIXELS:
                raise ValueError("Passport photos must be 20 megapixels or smaller.")
            image.verify()
        with Image.open(BytesIO(content)) as image:
            image = ImageOps.exif_transpose(image)
            image.thumbnail((1200, 1600))
            output = BytesIO()
            image.convert("RGB").save(output, format="JPEG", quality=88, optimize=True)
            return output.getvalue()
    except (UnidentifiedImageError, OSError, Image.DecompressionBombError) as exc:
        raise ValueError("The uploaded file is not a valid passport photo.") from exc


def _resolve_photo_path(stored_path: str | None) -> Path | None:
    if not stored_path:
        return None

    root = UPLOAD_DIR.resolve()
    relative_path = Path(stored_path)
    if relative_path.is_absolute() or ".." in relative_path.parts:
        raise ValueError("The stored student photo path is invalid.")
    photo_path = (root / relative_path).resolve()
    try:
        photo_path.relative_to(root)
    except ValueError as exc:
        raise ValueError("The stored student photo path is invalid.") from exc
    if not photo_path.is_file():
        raise FileNotFoundError("The stored student passport photo is missing.")
    return photo_path


def student_photo_path(student: Student) -> Path | None:
    return _resolve_photo_path(student.photo_path)


def save_student_photo(session, school_id, student_id, content: bytes, user_id):
    student = session.scalar(select(Student).where(
        Student.id == student_id,
        Student.school_id == school_id,
    ))
    if not student:
        raise ValueError("Student not found in this school.")

    photo_bytes = _normalized_jpeg(content)
    relative_path = Path("student_photos") / str(school_id) / str(student_id) / f"{uuid4().hex}.jpg"
    photo_path = UPLOAD_DIR / relative_path
    photo_path.parent.mkdir(parents=True, exist_ok=True)
    previous_photo = student.photo_path

    try:
        photo_path.write_bytes(photo_bytes)
        student.photo_path = relative_path.as_posix()
        audit(session, user_id, school_id, "STUDENT_PHOTO_UPDATED", "Student", student.id)
        session.commit()
    except Exception:
        session.rollback()
        photo_path.unlink(missing_ok=True)
        raise

    if previous_photo:
        try:
            previous_path = _resolve_photo_path(previous_photo)
        except (ValueError, FileNotFoundError):
            previous_path = None
        if previous_path and previous_path.parent == photo_path.parent and previous_path != photo_path:
            previous_path.unlink(missing_ok=True)
    return photo_path
