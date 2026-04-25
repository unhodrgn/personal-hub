from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles

from app.config import settings
from app.database import SessionLocal
from app.routers import auth, posts, images, projects, tags, dashboard, pages
from app.services.auth import ensure_admin_exists


@asynccontextmanager
async def lifespan(_: FastAPI):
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
def healthz():
    return {"ok": True}
