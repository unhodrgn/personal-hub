from datetime import datetime
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from slugify import slugify
from sqlalchemy import or_
from sqlalchemy.orm import Session

from app.database import get_db
from app.dependencies import require_user
from app.models import Post, Tag
from app.schemas import PostIn, PostOut
from app.services.markdown import render_markdown, make_excerpt

router = APIRouter(prefix="/api/posts", tags=["posts"])


def _apply_tags(db: Session, post: Post, tag_ids: List[int]):
    if tag_ids is None:
        return
    tags = db.query(Tag).filter(Tag.id.in_(tag_ids)).all() if tag_ids else []
    post.tags = tags


@router.get("", response_model=List[PostOut])
def list_posts(
    db: Session = Depends(get_db),
    status: Optional[str] = None,
    tag: Optional[str] = None,
    q: Optional[str] = None,
    limit: int = Query(50, le=200),
    offset: int = 0,
):
    query = db.query(Post)
    if status:
        query = query.filter(Post.status == status)
    if tag:
        query = query.join(Post.tags).filter(Tag.slug == tag)
    if q:
        like = f"%{q}%"
        query = query.filter(or_(Post.title.ilike(like), Post.content_md.ilike(like)))
    return (
        query.order_by(Post.published_at.desc().nullslast(), Post.created_at.desc())
        .offset(offset)
        .limit(limit)
        .all()
    )


@router.get("/{slug}", response_model=PostOut)
def get_post(slug: str, db: Session = Depends(get_db)):
    post = db.query(Post).filter(Post.slug == slug).first()
    if not post:
        raise HTTPException(404, "Post not found")
    return post


@router.post("", response_model=PostOut, dependencies=[Depends(require_user)])
def create_post(payload: PostIn, db: Session = Depends(get_db)):
    slug = payload.slug or slugify(payload.title)
    if db.query(Post).filter(Post.slug == slug).first():
        raise HTTPException(409, "Slug already in use")

    html = render_markdown(payload.content_md)
    excerpt = payload.excerpt or make_excerpt(payload.content_md)

    post = Post(
        slug=slug,
        title=payload.title,
        content_md=payload.content_md,
        content_html=html,
        excerpt=excerpt,
        cover_image_id=payload.cover_image_id,
        status=payload.status,
        published_at=datetime.utcnow() if payload.status == "published" else None,
    )
    db.add(post)
    db.flush()
    _apply_tags(db, post, payload.tag_ids)
    db.commit()
    db.refresh(post)
    return post


@router.put("/{post_id}", response_model=PostOut, dependencies=[Depends(require_user)])
def update_post(post_id: int, payload: PostIn, db: Session = Depends(get_db)):
    post = db.get(Post, post_id)
    if not post:
        raise HTTPException(404, "Post not found")

    new_slug = payload.slug or slugify(payload.title)
    if new_slug != post.slug and db.query(Post).filter(Post.slug == new_slug).first():
        raise HTTPException(409, "Slug already in use")

    post.slug = new_slug
    post.title = payload.title
    post.content_md = payload.content_md
    post.content_html = render_markdown(payload.content_md)
    post.excerpt = payload.excerpt or make_excerpt(payload.content_md)
    post.cover_image_id = payload.cover_image_id

    if post.status != "published" and payload.status == "published":
        post.published_at = datetime.utcnow()
    post.status = payload.status

    _apply_tags(db, post, payload.tag_ids)
    db.commit()
    db.refresh(post)
    return post


@router.delete("/{post_id}", dependencies=[Depends(require_user)])
def delete_post(post_id: int, db: Session = Depends(get_db)):
    post = db.get(Post, post_id)
    if not post:
        raise HTTPException(404, "Post not found")
    db.delete(post)
    db.commit()
    return {"ok": True}
