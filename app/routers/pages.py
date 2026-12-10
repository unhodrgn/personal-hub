from datetime import date, timedelta
from typing import Iterable, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.templating import Jinja2Templates
from sqlalchemy import func, or_
from sqlalchemy.orm import Session

from app.config import settings
from app.database import get_db
from app.dependencies import get_current_user_optional, require_admin_page
from app.models import FitnessLog, Image, Post, Project, StudyLog, Tag, User

router = APIRouter(tags=["pages"])
templates = Jinja2Templates(directory="app/templates")


def _ctx(request: Request, user: Optional[User] = None, **extra):
    return {
        "request": request,
        "user": user,
        "current_path": request.url.path,
        "site_title": settings.SITE_TITLE,
        "site_description": settings.SITE_DESCRIPTION,
        **extra,
    }


def _render(request: Request, name: str, user: Optional[User] = None, **extra):
    return templates.TemplateResponse(
        request=request,
        name=name,
        context=_ctx(request, user, **extra),
    )


def _escape_like(value: str) -> str:
    return value.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


def _ensure_cover_images(images: list[Image], cover_images: Iterable[Optional[Image]]) -> list[Image]:
    seen = {img.id for img in images}
    result = list(images)
    for cover in cover_images:
        if cover is not None and cover.id not in seen:
            result.append(cover)
            seen.add(cover.id)
    return result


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
    return _render(request, "home.html", user, posts=posts, projects=projects, images=images)


@router.get("/blog", response_class=HTMLResponse)
def blog_list(
    request: Request,
    db: Session = Depends(get_db),
    user: Optional[User] = Depends(get_current_user_optional),
    tag: Optional[str] = None,
    q: Optional[str] = None,
    page: int = Query(1, ge=1),
):
    per_page = 10
    query = db.query(Post).filter(Post.status == "published")
    if tag:
        query = query.join(Post.tags).filter(Tag.slug == tag).distinct()
    if q:
        like = f"%{_escape_like(q)}%"
        query = query.filter(
            or_(Post.title.ilike(like, escape="\\"), Post.content_md.ilike(like, escape="\\"))
        )
    total = query.count()
    total_pages = max(1, (total + per_page - 1) // per_page)
    posts = (
        query.order_by(Post.published_at.desc())
        .offset((page - 1) * per_page)
        .limit(per_page)
        .all()
    )
    tags = db.query(Tag).order_by(Tag.name).all()
    return _render(
        request,
        "blog/list.html",
        user,
        posts=posts,
        tags=tags,
        current_tag=tag,
        q=q or "",
        page=page,
        total=total,
        total_pages=total_pages,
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
    return _render(request, "blog/detail.html", user, post=post)


@router.get("/projects", response_class=HTMLResponse)
def projects_page(
    request: Request,
    db: Session = Depends(get_db),
    user: Optional[User] = Depends(get_current_user_optional),
):
    projects = db.query(Project).order_by(Project.display_order, Project.created_at.desc()).all()
    return _render(request, "projects.html", user, projects=projects)


@router.get("/gallery", response_class=HTMLResponse)
def gallery(
    request: Request,
    db: Session = Depends(get_db),
    user: Optional[User] = Depends(get_current_user_optional),
    tag: Optional[str] = None,
    page: int = Query(1, ge=1),
):
    per_page = 24
    query = db.query(Image)
    if tag:
        query = query.join(Image.tags).filter(Tag.slug == tag).distinct()
    total = query.count()
    total_pages = max(1, (total + per_page - 1) // per_page)
    images = (
        query.order_by(Image.uploaded_at.desc())
        .offset((page - 1) * per_page)
        .limit(per_page)
        .all()
    )
    tags = db.query(Tag).order_by(Tag.name).all()
    return _render(
        request,
        "gallery.html",
        user,
        images=images,
        tags=tags,
        current_tag=tag,
        page=page,
        total=total,
        total_pages=total_pages,
    )


# ---------- Admin ----------
@router.get("/admin/login", response_class=HTMLResponse)
def admin_login(
    request: Request,
    error: Optional[str] = None,
    next: Optional[str] = None,
    user: Optional[User] = Depends(get_current_user_optional),
):
    if user is not None:
        return RedirectResponse(url="/admin", status_code=303)
    safe_next = next if (next and next.startswith("/admin") and not next.startswith("//")) else ""
    return _render(request, "admin/login.html", None, error=error, next_url=safe_next)


@router.get("/admin", response_class=HTMLResponse)
def admin_home(
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(require_admin_page),
):
    counts = {
        "posts": db.query(func.count(Post.id)).scalar(),
        "drafts": db.query(func.count(Post.id)).filter(Post.status == "draft").scalar(),
        "images": db.query(func.count(Image.id)).scalar(),
        "projects": db.query(func.count(Project.id)).scalar(),
    }
    since = date.today() - timedelta(days=6)
    week_study = (
        db.query(func.coalesce(func.sum(StudyLog.duration_minutes), 0))
        .filter(StudyLog.log_date >= since)
        .scalar()
    )
    week_fitness = (
        db.query(func.coalesce(func.sum(FitnessLog.duration_minutes), 0))
        .filter(FitnessLog.log_date >= since)
        .scalar()
    )
    study_by_subject = sorted(
        (
            (k, int(v))
            for k, v in db.query(StudyLog.subject, func.sum(StudyLog.duration_minutes))
            .filter(StudyLog.log_date >= since)
            .group_by(StudyLog.subject)
            .all()
        ),
        key=lambda item: item[1],
        reverse=True,
    )
    fitness_by_activity = sorted(
        (
            (k, int(v))
            for k, v in db.query(FitnessLog.activity, func.sum(FitnessLog.duration_minutes))
            .filter(FitnessLog.log_date >= since)
            .group_by(FitnessLog.activity)
            .all()
        ),
        key=lambda item: item[1],
        reverse=True,
    )
    return _render(
        request,
        "admin/dashboard.html",
        user,
        counts=counts,
        week_study=int(week_study or 0),
        week_fitness=int(week_fitness or 0),
        study_by_subject=study_by_subject,
        fitness_by_activity=fitness_by_activity,
    )


@router.get("/admin/posts", response_class=HTMLResponse)
def admin_posts(
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(require_admin_page),
    page: int = Query(1, ge=1),
):
    per_page = 20
    query = db.query(Post)
    total = query.count()
    total_pages = max(1, (total + per_page - 1) // per_page)
    posts = (
        query.order_by(Post.created_at.desc())
        .offset((page - 1) * per_page)
        .limit(per_page)
        .all()
    )
    return _render(
        request,
        "admin/posts.html",
        user,
        posts=posts,
        page=page,
        total=total,
        total_pages=total_pages,
    )


@router.get("/admin/posts/new", response_class=HTMLResponse)
def admin_post_new(
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(require_admin_page),
):
    tags = db.query(Tag).order_by(Tag.name).all()
    images = db.query(Image).order_by(Image.uploaded_at.desc()).limit(50).all()
    return _render(request, "admin/post_form.html", user, post=None, tags=tags, images=images)


@router.get("/admin/posts/{post_id}/edit", response_class=HTMLResponse)
def admin_post_edit(
    post_id: int,
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(require_admin_page),
):
    post = db.get(Post, post_id)
    if not post:
        raise HTTPException(404, "Post not found")
    tags = db.query(Tag).order_by(Tag.name).all()
    images = _ensure_cover_images(
        db.query(Image).order_by(Image.uploaded_at.desc()).limit(50).all(),
        [post.cover_image],
    )
    return _render(request, "admin/post_form.html", user, post=post, tags=tags, images=images)


@router.get("/admin/images", response_class=HTMLResponse)
def admin_images(
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(require_admin_page),
    page: int = Query(1, ge=1),
):
    per_page = 24
    query = db.query(Image)
    total = query.count()
    total_pages = max(1, (total + per_page - 1) // per_page)
    images = (
        query.order_by(Image.uploaded_at.desc())
        .offset((page - 1) * per_page)
        .limit(per_page)
        .all()
    )
    tags = db.query(Tag).order_by(Tag.name).all()
    return _render(
        request,
        "admin/images.html",
        user,
        images=images,
        tags=tags,
        page=page,
        total=total,
        total_pages=total_pages,
    )


@router.get("/admin/projects", response_class=HTMLResponse)
def admin_projects(
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(require_admin_page),
):
    projects = db.query(Project).order_by(Project.display_order, Project.created_at.desc()).all()
    images = _ensure_cover_images(
        db.query(Image).order_by(Image.uploaded_at.desc()).limit(100).all(),
        (p.cover_image for p in projects),
    )
    return _render(request, "admin/projects.html", user, projects=projects, images=images)


@router.get("/admin/tags", response_class=HTMLResponse)
def admin_tags(
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(require_admin_page),
):
    tags = db.query(Tag).order_by(Tag.name).all()
    return _render(request, "admin/tags.html", user, tags=tags)


@router.get("/admin/logs", response_class=HTMLResponse)
def admin_logs(
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(require_admin_page),
):
    since = date.today() - timedelta(days=29)
    studies = (
        db.query(StudyLog)
        .filter(StudyLog.log_date >= since)
        .order_by(StudyLog.log_date.desc(), StudyLog.id.desc())
        .all()
    )
    fitness = (
        db.query(FitnessLog)
        .filter(FitnessLog.log_date >= since)
        .order_by(FitnessLog.log_date.desc(), FitnessLog.id.desc())
        .all()
    )
    return _render(
        request,
        "admin/logs.html",
        user,
        studies=studies,
        fitness=fitness,
        today=date.today(),
    )
