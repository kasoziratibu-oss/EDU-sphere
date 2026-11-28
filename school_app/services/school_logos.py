from io import BytesIO
from pathlib import Path
from uuid import uuid4

from PIL import Image, ImageOps, UnidentifiedImageError

from school_app.config import UPLOAD_DIR

MAX_LOGO_BYTES = 20 * 1024 * 1024
MAX_LOGO_PIXELS = 20_000_000


def _normalized_logo(content: bytes) -> tuple[bytes, str]:
    if not content:
        raise ValueError("Choose a school logo to upload.")
    if len(content) > MAX_LOGO_BYTES:
        raise ValueError("School logos must be 20 MB or smaller.")

    try:
        with Image.open(BytesIO(content)) as image:
            if image.format not in {"JPEG", "PNG"}:
                raise ValueError("Upload a JPEG or PNG school logo.")
            if image.width * image.height > MAX_LOGO_PIXELS:
                raise ValueError("School logos must be 20 megapixels or smaller.")
            image_format = image.format
            image.verify()
        with Image.open(BytesIO(content)) as image:
            image = ImageOps.exif_transpose(image)
            image.thumbnail((1200, 1200))
            output = BytesIO()
            if image_format == "PNG":
                image.convert("RGBA").save(output, format="PNG", optimize=True)
                return output.getvalue(), "png"
            image.convert("RGB").save(output, format="JPEG", quality=90, optimize=True)
            return output.getvalue(), "jpg"
    except (UnidentifiedImageError, OSError, Image.DecompressionBombError) as exc:
        raise ValueError("The uploaded file is not a valid school logo.") from exc


def save_school_logo(content: bytes) -> tuple[str, Path]:
    image_bytes, extension = _normalized_logo(content)
    relative_path = Path("school_logos") / f"{uuid4().hex}.{extension}"
    logo_path = UPLOAD_DIR / relative_path
    logo_path.parent.mkdir(parents=True, exist_ok=True)
    logo_path.write_bytes(image_bytes)
    return relative_path.as_posix(), logo_path


def school_logo_path(school) -> Path | None:
    stored_path = getattr(school, "logo_path", None)
    if not stored_path:
        return None

    path = Path(stored_path)
    if path.is_absolute():
        return path if path.is_file() else None

    root = UPLOAD_DIR.resolve()
    if ".." in path.parts:
        return None
    resolved = (root / path).resolve()
    try:
        resolved.relative_to(root)
    except ValueError:
        return None
    return resolved if resolved.is_file() else None
