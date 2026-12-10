import logging
from contextlib import asynccontextmanager
from pathlib import Path
from urllib.parse import quote, urlparse

from fastapi import Depends, FastAPI, Request
from fastapi.responses import JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.config import settings
from app.database import SessionLocal, get_db
from app.dependencies import AdminAuthRequired
from app.routers import auth, posts, images, projects, tags, dashboard, pages
from app.services.auth import ensure_admin_exists

logger = logging.getLogger("personal_hub")

_WEAK_SECRETS = {
    "change-me",
    "change-me-in-production",
    "replace-with-a-long-random-string-openssl-rand-hex-32",
}
_WEAK_PASSWORDS = {"admin123", "changemepls"}


@asynccontextmanager
async def lifespan(_: FastAPI):
    if settings.SECRET_KEY in _WEAK_SECRETS or len(settings.SECRET_KEY) < 16:
        logger.warning("SECRET_KEY is using a weak/default value; change it before production.")
    if settings.ADMIN_PASSWORD in _WEAK_PASSWORDS:
        logger.warning("ADMIN_PASSWORD is using a weak/default value; change it before production.")
    # Bootstrap admin user from env
    Path(settings.UPLOAD_DIR).mkdir(parents=True, exist_ok=True)
    db = SessionLocal()
    try:
        ensure_admin_exists(db)
    finally:
        db.close()
    yield


app = FastAPI(
    title=settings.SITE_TITLE,
    description=settings.SITE_DESCRIPTION,
    lifespan=lifespan,
)


@app.middleware("http")
async def csrf_origin_check(request: Request, call_next):
    if request.method in {"POST", "PUT", "PATCH", "DELETE"}:
        has_cookie = "access_token" in request.cookies
        has_bearer = (request.headers.get("Authorization") or "").startswith("Bearer ")
        if has_cookie and not has_bearer:
            origin = request.headers.get("Origin") or request.headers.get("Referer")
            if origin:
                host = request.headers.get("Host")
                if urlparse(origin).netloc != host:
                    return JSONResponse({"detail": "CSRF origin mismatch"}, status_code=403)
    return await call_next(request)


@app.exception_handler(AdminAuthRequired)
async def admin_auth_required_handler(request: Request, _exc: AdminAuthRequired):
    target = request.url.path
    if request.url.query:
        target = f"{target}?{request.url.query}"
    return RedirectResponse(url=f"/admin/login?next={quote(target, safe='/')}", status_code=303)


# Serve uploaded files
Path(settings.UPLOAD_DIR).mkdir(parents=True, exist_ok=True)
app.mount("/uploads", StaticFiles(directory=settings.UPLOAD_DIR), name="uploads")
app.mount("/static", StaticFiles(directory="app/static"), name="static")

# API routers
app.include_router(auth.router)
app.include_router(tags.router)
app.include_router(posts.router)
app.include_router(images.router)
app.include_router(projects.router)
app.include_router(dashboard.router)

# HTML pages (must be last so /api/* takes precedence)
app.include_router(pages.router)


@app.get("/healthz")
def healthz(db: Session = Depends(get_db)):
    try:
        db.execute(text("SELECT 1"))
        return {"ok": True, "db": "ok"}
    except Exception:
        return JSONResponse({"ok": False, "db": "error"}, status_code=503)
