"""Tests for bounded and content-verified MCP image input."""

import base64
from io import BytesIO

import pytest
from PIL import Image

from sketchscaffold.images import ImageInputError, decode_image_base64, validate_image_bytes


def _png_bytes() -> bytes:
    output = BytesIO()
    Image.new("RGB", (20, 12), "white").save(output, format="PNG")
    return output.getvalue()


def test_validates_png_bytes_and_detects_mime_type() -> None:
    assert validate_image_bytes(_png_bytes()) == "image/png"


def test_decodes_validated_base64_image() -> None:
    image_bytes = _png_bytes()

    assert (
        decode_image_base64(base64.b64encode(image_bytes).decode("ascii"), "image/png")
        == image_bytes
    )


def test_rejects_mismatched_mime_type() -> None:
    with pytest.raises(ImageInputError, match="MIME type"):
        validate_image_bytes(_png_bytes(), "image/jpeg")


def test_rejects_invalid_image_bytes_and_base64() -> None:
    with pytest.raises(ImageInputError, match="valid image"):
        validate_image_bytes(b"this is not an image")
    with pytest.raises(ImageInputError, match="valid base64"):
        decode_image_base64("not+base64", "image/png")


def test_rejects_oversized_image_data() -> None:
    with pytest.raises(ImageInputError, match="12 MiB"):
        validate_image_bytes(b"x" * (12 * 1024 * 1024 + 1))
