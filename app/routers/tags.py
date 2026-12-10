from typing import List
from fastapi import APIRouter, Depends, HTTPException
from slugify import slugify
from sqlalchemy.orm import Session

from app.database import get_db
from app.dependencies import require_user
from app.models import Tag
from app.schemas import TagIn, TagOut

router = APIRouter(prefix="/api/tags", tags=["tags"])


@router.get("", response_model=List[TagOut])
def list_tags(db: Session = Depends(get_db)):
    return db.query(Tag).order_by(Tag.name).all()


@router.post("", response_model=TagOut, dependencies=[Depends(require_user)])
def create_tag(payload: TagIn, db: Session = Depends(get_db)):
    slug = slugify(payload.name)
    if not slug:
        raise HTTPException(422, "Could not derive a valid slug from tag name")
    if db.query(Tag).filter((Tag.name == payload.name) | (Tag.slug == slug)).first():
        raise HTTPException(409, "Tag already exists")
    tag = Tag(name=payload.name, slug=slug, color=payload.color)
    db.add(tag)
    db.commit()
    db.refresh(tag)
    return tag


@router.delete("/{tag_id}", dependencies=[Depends(require_user)])
def delete_tag(tag_id: int, db: Session = Depends(get_db)):
    tag = db.get(Tag, tag_id)
    if not tag:
        raise HTTPException(404, "Tag not found")
    db.delete(tag)
    db.commit()
    return {"ok": True}
