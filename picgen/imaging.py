"""Small image helpers for the upscaler (client-side, no engine needed).

Pillow is used when available because its Lanczos filter is a true
high-quality resample.  Without Pillow the caller can fall back to Qt's
smooth scaling, so the app never hard-depends on it.
"""

from __future__ import annotations

from io import BytesIO

try:
    from PIL import Image

    PIL_AVAILABLE = True
except Exception:  # pragma: no cover - Pillow is optional
    Image = None  # type: ignore[assignment]
    PIL_AVAILABLE = False


def upscale_dims(
    width: int, height: int, factor: int, max_side: int = 4096
) -> tuple[int, int]:
    """Return pixel dimensions after a ``factor`` upscale, capped at max_side."""
    longest = max(width, height)
    scale = float(factor)
    if longest * scale > max_side:
        scale = max_side / longest
    if scale <= 1.0:
        return width, height
    return max(1, round(width * scale)), max(1, round(height * scale))


def resize_png(raw: bytes, width: int, height: int) -> bytes:
    """Resize PNG bytes with Lanczos and return PNG bytes.

    Raises ``RuntimeError`` when Pillow is not installed; the UI catches it
    and uses QImage's smooth scaling instead.
    """
    if not PIL_AVAILABLE:
        raise RuntimeError("Pillow is not installed")
    with Image.open(BytesIO(raw)) as image:
        if image.mode not in ("RGB", "RGBA"):
            image = image.convert("RGBA")
        resized = image.resize((width, height), Image.Resampling.LANCZOS)
        buffer = BytesIO()
        resized.save(buffer, format="PNG")
        return buffer.getvalue()
