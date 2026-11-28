"""Safe handling of uploaded documents.

Checks: allowed file types, size limits, real content (not just the file
name) and safe file names. Files are written to a temporary folder that the
caller deletes after use, so uploads are never stored.
"""

import io
from pathlib import Path

from PIL import Image
from werkzeug.datastructures import FileStorage
from werkzeug.utils import secure_filename

ALLOWED_SUFFIXES = {".txt", ".md", ".png", ".jpg", ".jpeg"}
IMAGE_FORMATS = {".png": "PNG", ".jpg": "JPEG", ".jpeg": "JPEG"}
MAX_FILES = 6
MAX_FILE_BYTES = 2 * 1024 * 1024  # 2 MB per file


class UploadError(ValueError):
    """Raised with a user-friendly message when an upload is not acceptable."""


def _check_content(suffix: str, data: bytes, display_name: str) -> None:
    """Make sure the bytes really are what the file extension claims."""
    if suffix in IMAGE_FORMATS:
        try:
            with Image.open(io.BytesIO(data)) as image:
                if image.format != IMAGE_FORMATS[suffix]:
                    raise UploadError(
                        f"'{display_name}' is not a real {IMAGE_FORMATS[suffix]} image."
                    )
                image.verify()
        except UploadError:
            raise
        except Exception:  # Pillow raises several error types for damaged files
            raise UploadError(f"'{display_name}' could not be read as an image.") from None
        return

    if b"\x00" in data:
        raise UploadError(f"'{display_name}' does not look like a plain text file.")
    try:
        data.decode("utf-8")
    except UnicodeDecodeError:
        raise UploadError(f"'{display_name}' must be plain UTF-8 text.") from None


def save_uploads(files: list[FileStorage], target_dir: Path) -> list[Path]:
    """Validate uploaded files and save them into target_dir."""
    chosen = [f for f in files if f and f.filename]
    if not chosen:
        raise UploadError("Please choose at least one file.")
    if len(chosen) > MAX_FILES:
        raise UploadError(f"Please upload at most {MAX_FILES} files at once.")

    saved: list[Path] = []
    used_names: set[str] = set()
    for index, storage in enumerate(chosen, start=1):
        original = Path(storage.filename)
        display_name = original.name[:60]
        suffix = original.suffix.lower()
        if suffix not in ALLOWED_SUFFIXES:
            raise UploadError(
                f"'{display_name}' is not a supported file type. "
                "Use .txt, .md, .png, .jpg or .jpeg."
            )

        # Read one byte past the limit so oversized files are detected.
        data = storage.stream.read(MAX_FILE_BYTES + 1)
        if not data:
            raise UploadError(f"'{display_name}' is empty.")
        if len(data) > MAX_FILE_BYTES:
            raise UploadError(
                f"'{display_name}' is larger than {MAX_FILE_BYTES // (1024 * 1024)} MB."
            )
        _check_content(suffix, data, display_name)

        # Folder parts are dropped by Path.stem; unusual names get a safe fallback.
        name = (secure_filename(original.stem) or f"upload_{index}") + suffix
        if name.lower() in used_names:
            raise UploadError("Two uploaded files have the same name. Please rename one.")
        used_names.add(name.lower())

        path = target_dir / name
        path.write_bytes(data)
        saved.append(path)
    return saved