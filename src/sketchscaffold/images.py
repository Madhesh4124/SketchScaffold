"""Validate and decode inline image input for the sketch parser and diff."""

from __future__ import annotations

import base64
import binascii
import warnings
from io import BytesIO
from typing import Literal

from PIL import Image, UnidentifiedImageError

ImageMimeType = Literal["image/png", "image/jpeg", "image/webp"]
MAX_IMAGE_BYTES = 12 * 1024 * 1024
MAX_IMAGE_PIXELS = 40_000_000
MAX_BASE64_LENGTH = ((MAX_IMAGE_BYTES + 2) // 3) * 4
_FORMATS: dict[str, ImageMimeType] = {
    "PNG": "image/png",
    "JPEG": "image/jpeg",
    "WEBP": "image/webp",
}


class ImageInputError(ValueError):
    """Raised when user-supplied image bytes are unsupported or malformed."""


def decode_image_base64(encoded: str, mime_type: ImageMimeType) -> bytes:
    if not isinstance(encoded, str) or len(encoded) > MAX_BASE64_LENGTH:
        raise ImageInputError("Image data is too large or malformed")
    try:
        image_bytes = base64.b64decode(encoded, validate=True)
    except (binascii.Error, ValueError) as exc:
        raise ImageInputError("Image data must be valid base64") from exc
    validate_image_bytes(image_bytes, mime_type)
    return image_bytes


def validate_image_bytes(
    image_bytes: bytes, mime_type: ImageMimeType | None = None
) -> ImageMimeType:
    if not isinstance(image_bytes, bytes) or not image_bytes or len(image_bytes) > MAX_IMAGE_BYTES:
        raise ImageInputError("Image must be non-empty and no larger than 12 MiB")
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("error", Image.DecompressionBombWarning)
            with Image.open(BytesIO(image_bytes)) as image:
                detected = _FORMATS.get(image.format or "")
                width, height = image.size
                image.verify()
    except (UnidentifiedImageError, OSError, ValueError, Image.DecompressionBombError) as exc:
        raise ImageInputError("Input is not a supported, valid image") from exc
    except Image.DecompressionBombWarning as exc:
        raise ImageInputError("Image dimensions exceed the safety limit") from exc

    if detected is None:
        raise ImageInputError("Only PNG, JPEG, and WebP images are supported")
    if mime_type is not None and detected != mime_type:
        raise ImageInputError("Declared MIME type does not match the image content")
    if width < 1 or height < 1 or width * height > MAX_IMAGE_PIXELS:
        raise ImageInputError("Image dimensions exceed the safety limit")
    return detected
