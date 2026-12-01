"""Secure image upload validation, metadata stripping, and safe temporary-file cleanup.

Supported formats: JPEG, PNG, WEBP.
PDF receipts are explicitly deferred (rejected cleanly with an informative message).
"""

from __future__ import annotations

import base64
import io
import os
import tempfile
import uuid
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

from PIL import Image, ImageOps, UnidentifiedImageError

AllowedMime = Literal["image/jpeg", "image/png", "image/webp"]

ALLOWED_MIME_BY_FORMAT: dict[str, AllowedMime] = {
    "JPEG": "image/jpeg",
    "PNG": "image/png",
    "WEBP": "image/webp",
}

MAX_IMAGE_WIDTH = 8000
MAX_IMAGE_HEIGHT = 8000
MAX_IMAGE_PIXELS = 25_000_000  # Decompression-bomb guardrail (~25 MP)

# Dangerous file signatures explicitly rejected before decoding
_BLOCKED_PREFIXES: tuple[tuple[bytes, str], ...] = (
    (b"MZ", "Executable files are not allowed."),
    (b"\x7fELF", "Executable files are not allowed."),
    (b"PK\x03\x04", "Archive files (ZIP/Office) are not allowed."),
    (b"Rar!\x1a\x07", "Archive files are not allowed."),
    (b"\x1f\x8b", "Compressed archive files are not allowed."),
    (b"%PDF-", "PDF receipt extraction is deferred in this version; please upload a JPEG, PNG, or WEBP photo or use manual entry."),
    (b"<!DOCTYPE", "HTML files are not allowed."),
    (b"<html", "HTML files are not allowed."),
    (b"<HTML", "HTML files are not allowed."),
    (b"<svg", "SVG files are not allowed for security reasons."),
    (b"<?xml", "XML/SVG files are not allowed."),
)


class ImageUploadError(ValueError):
    """Raised when an uploaded file fails security, format, size, or decode validation."""

    def __init__(self, code: str, message: str, *, http_status: int = 400) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.http_status = http_status


@dataclass(frozen=True)
class ValidatedImagePayload:
    """Sanitized, EXIF-stripped image ready for in-memory Gemini transmission."""

    mime_type: AllowedMime
    format_name: str
    width: int
    height: int
    original_size_bytes: int
    sanitized_bytes: bytes
    safe_temp_id: str

    @property
    def base64_data(self) -> str:
        return base64.b64encode(self.sanitized_bytes).decode("ascii")


def _check_magic_signature(raw: bytes) -> str:
    """Inspect real file header bytes rather than trusting extensions or headers."""
    stripped = raw.lstrip()
    for prefix, reason in _BLOCKED_PREFIXES:
        if raw.startswith(prefix) or stripped.startswith(prefix):
            code = "PDF_DEFERRED" if prefix == b"%PDF-" else "UNSUPPORTED_FILE_TYPE"
            raise ImageUploadError(code, reason, http_status=415)

    if raw.startswith(b"\xff\xd8\xff"):
        return "JPEG"
    if raw.startswith(b"\x89PNG\r\n\x1a\n"):
        return "PNG"
    if len(raw) >= 12 and raw[:4] == b"RIFF" and raw[8:12] == b"WEBP":
        return "WEBP"

    raise ImageUploadError(
        "UNSUPPORTED_FILE_TYPE",
        "Unsupported file signature. Only authentic JPEG, PNG, and WEBP images are accepted.",
        http_status=415,
    )


def validate_and_sanitize_image(
    raw_bytes: bytes,
    *,
    declared_content_type: str | None = None,
    max_file_size_bytes: int = 10 * 1024 * 1024,
) -> ValidatedImagePayload:
    """Validate signature, size, dimensions, decompression limits, strip metadata, and clean up temp files."""
    if not raw_bytes:
        raise ImageUploadError("EMPTY_FILE", "Uploaded file is empty.", http_status=400)

    if len(raw_bytes) > max_file_size_bytes:
        limit_mb = max_file_size_bytes / (1024 * 1024)
        raise ImageUploadError(
            "FILE_TOO_LARGE",
            f"Uploaded image exceeds the maximum allowed size of {limit_mb:.1f} MB.",
            http_status=413,
        )

    # Check actual magic bytes before trusting declared Content-Type
    detected_format = _check_magic_signature(raw_bytes)
    expected_mime = ALLOWED_MIME_BY_FORMAT[detected_format]

    if declared_content_type:
        norm_ct = declared_content_type.split(";")[0].strip().lower()
        if norm_ct and norm_ct not in {"application/octet-stream", expected_mime}:
            # Allow image/jpg alias for JPEG
            if not (detected_format == "JPEG" and norm_ct == "image/jpg"):
                raise ImageUploadError(
                    "MIME_MISMATCH",
                    f"Declared MIME type '{norm_ct}' does not match detected image format '{expected_mime}'.",
                    http_status=415,
                )

    # Guard against decompression bombs via Pillow MAX_IMAGE_PIXELS
    prev_max = Image.MAX_IMAGE_PIXELS
    Image.MAX_IMAGE_PIXELS = MAX_IMAGE_PIXELS
    safe_temp_id = uuid.uuid4().hex
    temp_path: Path | None = None
    try:
        # Write to an isolated safe temporary filename (never user-supplied) and verify cleanup
        fd, raw_temp = tempfile.mkstemp(prefix=f"rashan360_{safe_temp_id}_", suffix=".img")
        temp_path = Path(raw_temp)
        try:
            with os.fdopen(fd, "wb") as f:
                f.write(raw_bytes)
        except Exception:
            os.close(fd)
            raise

        # Pass 1: Pillow verify() catches corrupted / truncated images
        with Image.open(temp_path) as img_verify:
            img_verify.verify()

        # Pass 2: Full decode, dimension check, orientation normalize, and EXIF/metadata strip
        with Image.open(temp_path) as img:
            if img.format not in ALLOWED_MIME_BY_FORMAT:
                raise ImageUploadError(
                    "UNSUPPORTED_FILE_TYPE",
                    "Decoded image format is not supported (only JPEG, PNG, WEBP allowed).",
                    http_status=415,
                )
            width, height = img.size
            if width <= 0 or height <= 0:
                raise ImageUploadError("MALFORMED_IMAGE", "Image dimensions are invalid.", http_status=400)
            if width > MAX_IMAGE_WIDTH or height > MAX_IMAGE_HEIGHT or (width * height) > MAX_IMAGE_PIXELS:
                raise ImageUploadError(
                    "IMAGE_DIMENSIONS_EXCEEDED",
                    f"Image dimensions ({width}x{height}) exceed safety limits.",
                    http_status=413,
                )

            # Transpose orientation safely, convert to clean pixel buffer, and re-encode without EXIF/ICC/comments
            normalized = ImageOps.exif_transpose(img)
            if normalized.mode not in ("RGB", "RGBA"):
                normalized = normalized.convert("RGB")
            if detected_format == "JPEG" and normalized.mode == "RGBA":
                normalized = normalized.convert("RGB")

            clean = Image.new(normalized.mode, normalized.size)
            clean.paste(normalized)

            out_buf = io.BytesIO()
            if detected_format == "JPEG":
                clean.save(out_buf, format="JPEG", quality=88, optimize=True)
            elif detected_format == "PNG":
                clean.save(out_buf, format="PNG", optimize=True)
            else:
                clean.save(out_buf, format="WEBP", quality=88)

            sanitized_bytes = out_buf.getvalue()
            out_w, out_h = clean.size

        return ValidatedImagePayload(
            mime_type=expected_mime,
            format_name=detected_format,
            width=out_w,
            height=out_h,
            original_size_bytes=len(raw_bytes),
            sanitized_bytes=sanitized_bytes,
            safe_temp_id=safe_temp_id,
        )
    except ImageUploadError:
        raise
    except Image.DecompressionBombError as exc:
        raise ImageUploadError(
            "DECOMPRESSION_BOMB",
            "Image rejected because it exceeds decompression safety limits.",
            http_status=413,
        ) from exc
    except (UnidentifiedImageError, OSError, SyntaxError, ValueError) as exc:
        raise ImageUploadError(
            "MALFORMED_IMAGE",
            "Uploaded file could not be decoded as a valid JPEG, PNG, or WEBP image.",
            http_status=400,
        ) from exc
    finally:
        Image.MAX_IMAGE_PIXELS = prev_max
        if temp_path is not None and temp_path.exists():
            try:
                temp_path.unlink(missing_ok=True)
            except OSError:
                pass
