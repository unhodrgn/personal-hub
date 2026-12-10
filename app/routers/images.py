from typing import List, Optional

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile, Query
from sqlalchemy.orm import Session

from app.database import get_db
from app.dependencies import require_user
from app.models import Image, Tag
from app.schemas import ImageOut, ImageUpdate
from app.services.images import save_upload, delete_file

router = APIRouter(prefix="/api/images", tags=["images"])


@router.get("", response_model=List[ImageOut])
def list_images(
    db: Session = Depends(get_db),
    tag: Optional[str] = None,
    limit: int = Query(100, ge=1, le=500),
    offset: int = Query(0, ge=0),
):
    query = db.query(Image)
    if tag:
        query = query.join(Image.tags).filter(Tag.slug == tag).distinct()
    return query.order_by(Image.uploaded_at.desc()).offset(offset).limit(limit).all()


@router.post("", response_model=ImageOut, dependencies=[Depends(require_user)])
def upload_image(
    file: UploadFile = File(...),
    alt_text: str = Form(""),
    caption: str = Form(""),
    db: Session = Depends(get_db),
):
    rel_path, abs_path, w, h, size, mime = save_upload(file)
    image = Image(
        filename=rel_path,
        storage_path=abs_path,
        width=w,
        height=h,
        file_size=size,
        mime_type=mime,
        alt_text=alt_text[:255],
        caption=caption[:2000],
    )
    db.add(image)
    try:
        db.commit()
    except Exception:
        db.rollback()
        delete_file(rel_path)
        raise
    db.refresh(image)
    return image


@router.put("/{image_id}", response_model=ImageOut, dependencies=[Depends(require_user)])
def update_image(image_id: int, payload: ImageUpdate, db: Session = Depends(get_db)):
    image = db.get(Image, image_id)
    if not image:
        raise HTTPException(404, "Image not found")
    if payload.alt_text is not None:
        image.alt_text = payload.alt_text
    if payload.caption is not None:
        image.caption = payload.caption
    if payload.tag_ids is not None:
        image.tags = (
            db.query(Tag).filter(Tag.id.in_(payload.tag_ids)).all()
            if payload.tag_ids
            else []
        )
    db.commit()
    db.refresh(image)
    return image


@router.delete("/{image_id}", dependencies=[Depends(require_user)])
def delete_image(image_id: int, db: Session = Depends(get_db)):
    image = db.get(Image, image_id)
    if not image:
        raise HTTPException(404, "Image not found")
    rel_path = image.filename
    db.delete(image)
    db.commit()
    delete_file(rel_path)
    return {"ok": True}
