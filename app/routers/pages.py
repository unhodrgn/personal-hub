from datetime import date, timedelta
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import HTMLResponse
from fastapi.templating import Jinja2Templates
from sqlalchemy import or_, func
from sqlalchemy.orm import Session

from app.config import settings
from app.database import get_db
from app.dependencies import get_current_user_optional, require_user
from app.models import Post, Image, Project, Tag, StudyLog, FitnessLog, User

router = APIRouter(tags=["pages"])
templates = Jinja2Templates(directory="app/templates")


def _ctx(request: Request, user: Optional[User] = None, **extra):
    return {
        "request": request,
        "user": user,
        "site_title": settings.SITE_TITLE,
        "site_description": settings.SITE_DESCRIPTION,
        **extra,
    }


# ---------- Public ----------
@router.get("/", response_class=HTMLResponse)
def home(
    request: Request,
    db: Session = Depends(get_db),
    user: Optional[User] = Depends(get_current_user_optional),
):
    posts = (
        db.query(Post)
        .filter(Post.status == "published")
        .order_by(Post.published_at.desc())
        .limit(3)
        .all()
    )
    projects = (
        db.query(Project)
        .filter(Project.featured == True)  # noqa: E712
        .order_by(Project.display_order)
        .limit(3)
        .all()
    )
    images = db.query(Image).order_by(Image.uploaded_at.desc()).limit(6).all()
    return templates.TemplateResponse(
        "home.html",
        _ctx(request, user, posts=posts, projects=projects, images=images),
    )


@router.get("/blog", response_class=HTMLResponse)
def blog_list(
    request: Request,
    db: Session = Depends(get_db),
    user: Optional[User] = Depends(get_current_user_optional),
    tag: Optional[str] = None,
    q: Optional[str] = None,
):
    query = db.query(Post).filter(Post.status == "published")
    if tag:
        query = query.join(Post.tags).filter(Tag.slug == tag)
    if q:
        like = f"%{q}%"
        query = query.filter(or_(Post.title.ilike(like), Post.content_md.ilike(like)))
    posts = query.order_by(Post.published_at.desc()).all()
    tags = db.query(Tag).order_by(Tag.name).all()
    return templates.TemplateResponse(
        "blog/list.html",
        _ctx(request, user, posts=posts, tags=tags, current_tag=tag, q=q or ""),
    )


@router.get("/blog/{slug}", response_class=HTMLResponse)
def blog_detail(
    slug: str,
    request: Request,
    db: Session = Depends(get_db),
    user: Optional[User] = Depends(get_current_user_optional),
):
    post = db.query(Post).filter(Post.slug == slug).first()
    if not post or (post.status != "published" and not user):
        raise HTTPException(404, "Post not found")
    return templates.TemplateResponse(
        "blog/detail.html", _ctx(request, user, post=post)
    )


@router.get("/projects", response_class=HTMLResponse)
def projects_page(
    request: Request,
    db: Session = Depends(get_db),
    user: Optional[User] = Depends(get_current_user_optional),
):
    projects = db.query(Project).order_by(Project.display_order, Project.created_at.desc()).all()
    return templates.TemplateResponse(
        "projects.html", _ctx(request, user, projects=projects)
    )


@router.get("/gallery", response_class=HTMLResponse)
def gallery(
    request: Request,
    db: Session = Depends(get_db),
    user: Optional[User] = Depends(get_current_user_optional),
    tag: Optional[str] = None,
):
    query = db.query(Image)
    if tag:
        query = query.join(Image.tags).filter(Tag.slug == tag)
    images = query.order_by(Image.uploaded_at.desc()).all()
    tags = db.query(Tag).order_by(Tag.name).all()
    return templates.TemplateResponse(
        "gallery.html", _ctx(request, user, images=images, tags=tags, current_tag=tag),
    )


# ---------- Admin ----------
@router.get("/admin/login", response_class=HTMLResponse)
def admin_login(request: Request, error: Optional[int] = None):
    return templates.TemplateResponse(
        "admin/login.html", _ctx(request, None, error=bool(error))
    )


@router.get("/admin", response_class=HTMLResponse)
def admin_home(
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(require_user),
):
    counts = {
        "posts": db.query(func.count(Post.id)).scalar(),
        "drafts": db.query(func.count(Post.id)).filter(Post.status == "draft").scalar(),
        "images": db.query(func.count(Image.id)).scalar(),
        "projects": db.query(func.count(Project.id)).scalar(),
    }
    since = date.today() - timedelta(days=7)
    week_study = (
        db.query(func.coalesce(func.sum(StudyLog.duration_minutes), 0))
        .filter(StudyLog.log_date >= since).scalar()
    )
    week_fitness = (
        db.query(func.coalesce(func.sum(FitnessLog.duration_minutes), 0))
        .filter(FitnessLog.log_date >= since).scalar()
    )
    return templates.TemplateResponse(
        "admin/dashboard.html",
        _ctx(request, user, counts=counts,
             week_study=int(week_study or 0),
             week_fitness=int(week_fitness or 0)),
    )


@router.get("/admin/posts", response_class=HTMLResponse)
def admin_posts(
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(require_user),
):
    posts = db.query(Post).order_by(Post.created_at.desc()).all()
    return templates.TemplateResponse(
        "admin/posts.html", _ctx(request, user, posts=posts)
    )


@router.get("/admin/posts/new", response_class=HTMLResponse)
def admin_post_new(
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(require_user),
):
    tags = db.query(Tag).order_by(Tag.name).all()
    images = db.query(Image).order_by(Image.uploaded_at.desc()).limit(50).all()
    return templates.TemplateResponse(
        "admin/post_form.html",
        _ctx(request, user, post=None, tags=tags, images=images),
    )


@router.get("/admin/posts/{post_id}/edit", response_class=HTMLResponse)
def admin_post_edit(
    post_id: int,
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(require_user),
):
    post = db.get(Post, post_id)
    if not post:
        raise HTTPException(404, "Post not found")
    tags = db.query(Tag).order_by(Tag.name).all()
    images = db.query(Image).order_by(Image.uploaded_at.desc()).limit(50).all()
    return templates.TemplateResponse(
        "admin/post_form.html",
        _ctx(request, user, post=post, tags=tags, images=images),
    )


@router.get("/admin/images", response_class=HTMLResponse)
def admin_images(
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(require_user),
):
    images = db.query(Image).order_by(Image.uploaded_at.desc()).all()
    return templates.TemplateResponse(
        "admin/images.html", _ctx(request, user, images=images)
    )


@router.get("/admin/projects", response_class=HTMLResponse)
def admin_projects(
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(require_user),
):
    projects = db.query(Project).order_by(Project.display_order).all()
    images = db.query(Image).order_by(Image.uploaded_at.desc()).limit(100).all()
    return templates.TemplateResponse(
        "admin/projects.html", _ctx(request, user, projects=projects, images=images)
    )


@router.get("/admin/logs", response_class=HTMLResponse)
def admin_logs(
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(require_user),
):
    since = date.today() - timedelta(days=30)
    studies = (
        db.query(StudyLog).filter(StudyLog.log_date >= since)
        .order_by(StudyLog.log_date.desc(), StudyLog.id.desc()).all()
    )
    fitness = (
        db.query(FitnessLog).filter(FitnessLog.log_date >= since)
        .order_by(FitnessLog.log_date.desc(), FitnessLog.id.desc()).all()
    )
    return templates.TemplateResponse(
        "admin/logs.html",
        _ctx(request, user, studies=studies, fitness=fitness, today=date.today()),
    )
