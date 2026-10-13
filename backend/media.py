"""Small helpers for validating and storing AirMes image files."""

from pathlib import Path
from uuid import uuid4

from backend import config


IMAGE_FORMATS = {
    "jpeg": (".jpg", "image/jpeg"),
    "png": (".png", "image/png"),
    "webp": (".webp", "image/webp"),
}


def detect_image_format(image_data: bytes) -> str | None:
    """Identify a supported image from its standard byte signature."""
    if (
        len(image_data) >= 33
        and image_data.startswith(b"\x89PNG\r\n\x1a\n")
        and image_data[8:12] == b"\x00\x00\x00\r"
        and image_data[12:16] == b"IHDR"
    ):
        return "png"
    if image_data.startswith(b"\xff\xd8") and image_data.endswith(b"\xff\xd9"):
        return "jpeg"
    if (
        len(image_data) >= 12
        and image_data.startswith(b"RIFF")
        and image_data[8:12] == b"WEBP"
        and int.from_bytes(image_data[4:8], "little") == len(image_data) - 8
    ):
        return "webp"
    return None


def sanitize_display_filename(filename: str | None) -> str | None:
    """Return a simple display basename without using it as a storage path."""
    if filename is None:
        return None
    basename = filename.replace("\\", "/").split("/")[-1].strip()
    if not basename:
        return None
    safe_characters = [character for character in basename if character.isprintable()]
    sanitized_name = "".join(safe_characters).strip()
    return sanitized_name[:255] or None


def write_image_file(image_data: bytes, image_format: str) -> str:
    """Write image bytes under a unique server-generated filename."""
    extension, _ = IMAGE_FORMATS[image_format]
    config.MEDIA_DIRECTORY.mkdir(parents=True, exist_ok=True)
    stored_filename = f"{uuid4().hex}{extension}"
    image_path = config.MEDIA_DIRECTORY / stored_filename
    try:
        image_path.write_bytes(image_data)
    except Exception:
        image_path.unlink(missing_ok=True)
        raise
    return stored_filename


def get_stored_image_path(stored_filename: str) -> Path:
    """Resolve one server-generated image identifier inside the media directory."""
    return config.MEDIA_DIRECTORY / stored_filename


def remove_image_file(stored_filename: str | None) -> None:
    """Remove a stored image if it still exists."""
    if stored_filename is None:
        return
    get_stored_image_path(stored_filename).unlink(missing_ok=True)
