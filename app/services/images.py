import os
import uuid
from io import BytesIO
from pathlib import Path
from typing import Tuple

from fastapi import HTTPException, UploadFile
from PIL import Image as PILImage, ImageOps

from app.config import settings
from app.database import utc_now

ALLOWED_MIMES = {"image/jpeg", "image/png", "image/webp", "image/gif"}
FORMAT_TO_MIME = {
    "JPEG": "image/jpeg",
    "PNG": "image/png",
    "WEBP": "image/webp",
    "GIF": "image/gif",
}
EXT_BY_MIME = {
    "image/jpeg": ".jpg",
    "image/png": ".png",
    "image/webp": ".webp",
    "image/gif": ".gif",
}
THUMB_MAX_SIZE = (640, 640)
_CHUNK_SIZE = 64 * 1024


def _ensure_dir(p: str | Path) -> None:
    Path(p).mkdir(parents=True, exist_ok=True)


def thumb_rel_path(rel_path: str) -> str:
    p = Path(rel_path)
    return (p.parent / "thumbs" / f"{p.stem}.webp").as_posix()


def _read_bounded(upload: UploadFile, max_bytes: int) -> bytes:
    buf = bytearray()
    while True:
        chunk = upload.file.read(_CHUNK_SIZE)
        if not chunk:
            break
        buf.extend(chunk)
        if len(buf) > max_bytes:
            raise HTTPException(413, f"File too large (>{settings.MAX_UPLOAD_SIZE_MB}MB)")
    if not buf:
        raise HTTPException(400, "Empty image file")
    return bytes(buf)


def _save_stripped(im: PILImage.Image, fmt: str, abs_path: Path) -> Tuple[int, int]:
    clean = ImageOps.exif_transpose(im)
    if fmt == "JPEG":
        if clean.mode in ("RGBA", "LA"):
            bg = PILImage.new("RGB", clean.size, (255, 255, 255))
            bg.paste(clean, mask=clean.split()[-1])
            clean = bg
        elif clean.mode != "RGB":
            clean = clean.convert("RGB")
        clean.save(abs_path, format="JPEG", quality=90, optimize=True)
    elif fmt == "PNG":
        clean.save(abs_path, format="PNG", optimize=True)
    elif fmt == "WEBP":
        clean.save(abs_path, format="WEBP", quality=90)
    elif fmt == "GIF":
        clean.save(abs_path, format="GIF")
    else:
        raise HTTPException(415, f"Unsupported image format: {fmt}")
    return clean.size


def _save_thumbnail(im: PILImage.Image, thumb_abs: Path) -> None:
    _ensure_dir(thumb_abs.parent)
    im.seek(0)
    thumb = ImageOps.exif_transpose(im).copy()
    if thumb.mode == "P":
        thumb = thumb.convert("RGBA" if "transparency" in thumb.info else "RGB")
    elif thumb.mode not in ("RGB", "RGBA"):
        thumb = thumb.convert("RGB")
    thumb.thumbnail(THUMB_MAX_SIZE, PILImage.Resampling.LANCZOS)
    thumb.save(thumb_abs, format="WEBP", quality=82)


def save_upload(upload: UploadFile) -> Tuple[str, str, int, int, int, str]:
    """Verify, strip EXIF, generate thumbnail, and save image upload."""
    if upload.content_type not in ALLOWED_MIMES:
        raise HTTPException(415, f"Unsupported image type: {upload.content_type}")

    max_bytes = settings.MAX_UPLOAD_SIZE_MB * 1024 * 1024
    raw = _read_bounded(upload, max_bytes)

    try:
        with PILImage.open(BytesIO(raw)) as verify_im:
            verify_im.verify()
    except Exception:
        raise HTTPException(400, "Invalid or corrupted image file")

    try:
        with PILImage.open(BytesIO(raw)) as im:
            fmt = im.format
            if fmt not in FORMAT_TO_MIME:
                raise HTTPException(415, f"Unsupported image format: {fmt}")

            mime = FORMAT_TO_MIME[fmt]
            ext = EXT_BY_MIME[mime]

            date_dir = utc_now().strftime("%Y/%m")
            rel_dir = Path(date_dir)
            abs_dir = Path(settings.UPLOAD_DIR) / rel_dir
            _ensure_dir(abs_dir)

            stem = uuid.uuid4().hex
            name = f"{stem}{ext}"
            rel_path = (rel_dir / name).as_posix()
            abs_path = abs_dir / name

            if fmt == "GIF" and getattr(im, "is_animated", False):
                with open(abs_path, "wb") as f:
                    f.write(raw)
                width, height = im.size
                file_size = len(raw)
            else:
                width, height = _save_stripped(im, fmt, abs_path)
                file_size = abs_path.stat().st_size

            thumb_abs = Path(settings.UPLOAD_DIR) / thumb_rel_path(rel_path)
            _save_thumbnail(im, thumb_abs)
    except HTTPException:
        raise
    except Exception:
        raise HTTPException(400, "Failed to process image file")

    return rel_path, str(abs_path), width, height, file_size, mime


def delete_file(rel_path: str) -> None:
    base = Path(settings.UPLOAD_DIR).resolve()
    for rel in (rel_path, thumb_rel_path(rel_path)):
        try:
            target = (base / rel).resolve()
            if base not in target.parents:
                continue
            if target.is_file():
                os.remove(target)
        except OSError:
            pass
