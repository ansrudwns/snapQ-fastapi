"""Validation and storage helpers for untrusted multipart image uploads."""

from __future__ import annotations

import io
import json
import os
import re
import tempfile
from pathlib import Path

from PIL import Image, UnidentifiedImageError


MAX_UPLOAD_BYTES = 10 * 1024 * 1024
MAX_IMAGE_PIXELS = 25_000_000
MAX_IMAGES_PER_REQUEST = 10
_SAFE_FILENAME = re.compile(
    r"^(?P<date>\d{8})[A-Za-z0-9_-]*\.(?P<extension>jpg|jpeg|png|jfif)$",
    re.IGNORECASE,
)
_FORMAT_EXTENSIONS = {
    "JPEG": {"jpg", "jpeg", "jfif"},
    "PNG": {"png"},
}


class UploadValidationError(ValueError):
    """Raised when untrusted upload metadata or content violates the contract."""


def validate_filename(filename: str) -> tuple[str, str]:
    candidate = str(filename or "").strip()
    if not candidate or Path(candidate).name != candidate or len(candidate) > 255:
        raise UploadValidationError("Invalid upload filename")
    match = _SAFE_FILENAME.fullmatch(candidate)
    if not match:
        raise UploadValidationError("Filename must start with YYYYMMDD and use a supported image extension")
    return match.group("date"), match.group("extension").lower()


def parse_requested_filenames(raw_values: list[str], expected_count: int) -> list[str]:
    if not 1 <= expected_count <= MAX_IMAGES_PER_REQUEST:
        raise UploadValidationError(
            f"Upload count must be between 1 and {MAX_IMAGES_PER_REQUEST}"
        )
    if len(raw_values) != 1:
        raise UploadValidationError("filePathList must contain one JSON array")
    try:
        filenames = json.loads(raw_values[0])
    except (json.JSONDecodeError, TypeError) as exc:
        raise UploadValidationError("filePathList must be a valid JSON array") from exc
    if not isinstance(filenames, list) or len(filenames) != expected_count:
        raise UploadValidationError("Filename count must match uploaded file count")
    for filename in filenames:
        if not isinstance(filename, str):
            raise UploadValidationError("Every filename must be a string")
        validate_filename(filename)
    if len(set(filenames)) != len(filenames):
        raise UploadValidationError("Duplicate filenames are not allowed")
    return filenames


def _validate_image(content: bytes, extension: str) -> None:
    if not content or len(content) > MAX_UPLOAD_BYTES:
        raise UploadValidationError(f"Image must be between 1 byte and {MAX_UPLOAD_BYTES} bytes")
    try:
        with Image.open(io.BytesIO(content)) as image:
            image_format = str(image.format or "").upper()
            width, height = image.size
            if width <= 0 or height <= 0 or width * height > MAX_IMAGE_PIXELS:
                raise UploadValidationError("Image dimensions exceed the allowed limit")
            image.verify()
    except UploadValidationError:
        raise
    except (UnidentifiedImageError, OSError, ValueError) as exc:
        raise UploadValidationError("Uploaded content is not a valid image") from exc
    if extension not in _FORMAT_EXTENSIONS.get(image_format, set()):
        raise UploadValidationError("Image content does not match its file extension")


def store_uploaded_image(upload_root: Path, filename: str, content: bytes) -> Path:
    date_folder, extension = validate_filename(filename)
    _validate_image(content, extension)

    root = Path(upload_root).resolve()
    destination_dir = (root / date_folder).resolve()
    destination = (destination_dir / filename).resolve()
    if not destination.is_relative_to(root):
        raise UploadValidationError("Upload destination escaped the configured root")

    destination_dir.mkdir(parents=True, exist_ok=True)
    temporary_path: Path | None = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="wb", dir=destination_dir, prefix=".upload-", delete=False
        ) as temporary:
            temporary.write(content)
            temporary_path = Path(temporary.name)
        os.replace(temporary_path, destination)
    finally:
        if temporary_path and temporary_path.exists():
            temporary_path.unlink()
    return destination
