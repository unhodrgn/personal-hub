from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from slugify import slugify
from sqlalchemy import or_
from sqlalchemy.orm import Session

from app.database import get_db, utc_now
from app.dependencies import get_current_user_optional, require_user
from app.models import Post, Tag, User
from app.schemas import MarkdownPreviewIn, MarkdownPreviewOut, PostIn, PostOut
from app.services.markdown import make_excerpt, render_markdown

router = APIRouter(prefix="/api/posts", tags=["posts"])


def _escape_like(value: str) -> str:
    return value.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


def _apply_tags(db: Session, post: Post, tag_ids: List[int]):
    if tag_ids is None:
        return
    tags = db.query(Tag).filter(Tag.id.in_(tag_ids)).all() if tag_ids else []
    post.tags = tags


@router.get("", response_model=List[PostOut])
def list_posts(
    db: Session = Depends(get_db),
    user: Optional[User] = Depends(get_current_user_optional),
    status: Optional[str] = None,
    tag: Optional[str] = None,
    q: Optional[str] = None,
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
):
    query = db.query(Post)
    if user is None:
        if status and status != "published":
            return []
        query = query.filter(Post.status == "published")
    elif status:
        query = query.filter(Post.status == status)

    if tag:
        query = query.join(Post.tags).filter(Tag.slug == tag).distinct()
    if q:
        like = f"%{_escape_like(q)}%"
        query = query.filter(
            or_(Post.title.ilike(like, escape="\\"), Post.content_md.ilike(like, escape="\\"))
        )
    return (
        query.order_by(Post.published_at.desc().nullslast(), Post.created_at.desc())
        .offset(offset)
        .limit(limit)
        .all()
    )


@router.post("/preview", response_model=MarkdownPreviewOut, dependencies=[Depends(require_user)])
def preview_markdown(payload: MarkdownPreviewIn):
    return MarkdownPreviewOut(content_html=render_markdown(payload.content_md))


@router.get("/{slug}", response_model=PostOut)
def get_post(
    slug: str,
    db: Session = Depends(get_db),
    user: Optional[User] = Depends(get_current_user_optional),
):
    post = db.query(Post).filter(Post.slug == slug).first()
    if not post or (post.status != "published" and user is None):
        raise HTTPException(404, "Post not found")
    return post


@router.post("", response_model=PostOut, dependencies=[Depends(require_user)])
def create_post(payload: PostIn, db: Session = Depends(get_db)):
    slug = slugify(payload.slug or payload.title)
    if not slug:
        raise HTTPException(422, "Could not derive a valid slug from title/slug")
    if db.query(Post).filter(Post.slug == slug).first():
        raise HTTPException(409, "Slug already in use")

    html = render_markdown(payload.content_md)
    excerpt = (payload.excerpt or make_excerpt(payload.content_md))[:500]

    post = Post(
        slug=slug,
        title=payload.title,
        content_md=payload.content_md,
        content_html=html,
        excerpt=excerpt,
        cover_image_id=payload.cover_image_id,
        status=payload.status,
        published_at=utc_now() if payload.status == "published" else None,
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

    new_slug = slugify(payload.slug or payload.title)
    if not new_slug:
        raise HTTPException(422, "Could not derive a valid slug from title/slug")
    if new_slug != post.slug and db.query(Post).filter(Post.slug == new_slug).first():
        raise HTTPException(409, "Slug already in use")

    post.slug = new_slug
    post.title = payload.title
    post.content_md = payload.content_md
    post.content_html = render_markdown(payload.content_md)
    post.excerpt = (payload.excerpt or make_excerpt(payload.content_md))[:500]
    post.cover_image_id = payload.cover_image_id

    if post.status != "published" and payload.status == "published":
        post.published_at = utc_now()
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
