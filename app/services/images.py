import os
import uuid
from datetime import datetime
from pathlib import Path
from typing import Tuple

from PIL import Image as PILImage
from fastapi import UploadFile, HTTPException

from app.config import settings

ALLOWED_MIMES = {"image/jpeg", "image/png", "image/webp", "image/gif"}
EXT_BY_MIME = {
    "image/jpeg": ".jpg",
    "image/png": ".png",
    "image/webp": ".webp",
    "image/gif": ".gif",
}


def _ensure_dir(p: str | Path):
    Path(p).mkdir(parents=True, exist_ok=True)


def save_upload(upload: UploadFile) -> Tuple[str, str, int, int, int, str]:
    """Lưu file upload, trả về (filename, storage_path, width, height, size, mime)."""
    if upload.content_type not in ALLOWED_MIMES:
        raise HTTPException(415, f"Unsupported image type: {upload.content_type}")

    ext = EXT_BY_MIME[upload.content_type]
    _ensure_dir(settings.UPLOAD_DIR)

    date_dir = datetime.utcnow().strftime("%Y/%m")
    rel_dir = Path(date_dir)
    abs_dir = Path(settings.UPLOAD_DIR) / rel_dir
    _ensure_dir(abs_dir)

    name = f"{uuid.uuid4().hex}{ext}"
    rel_path = (rel_dir / name).as_posix()
    abs_path = abs_dir / name

    data = upload.file.read()
    max_bytes = settings.MAX_UPLOAD_SIZE_MB * 1024 * 1024
    if len(data) > max_bytes:
        raise HTTPException(413, f"File too large (>{settings.MAX_UPLOAD_SIZE_MB}MB)")

    with open(abs_path, "wb") as f:
        f.write(data)

    width = height = 0
    try:
        with PILImage.open(abs_path) as im:
            width, height = im.size
    except Exception:
        pass

    return rel_path, str(abs_path), width, height, len(data), upload.content_type


def delete_file(rel_path: str) -> None:
    p = Path(settings.UPLOAD_DIR) / rel_path
    try:
        if p.exists():
            os.remove(p)
    except OSError:
        pass
