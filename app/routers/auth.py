from typing import Optional
from urllib.parse import quote

from fastapi import APIRouter, Depends, Form, HTTPException, Request, status
from fastapi.responses import RedirectResponse
from sqlalchemy.orm import Session

from app.config import settings
from app.database import get_db
from app.schemas import LoginIn, TokenOut
from app.services.auth import (
    authenticate_user,
    clear_login_failures,
    create_access_token,
    is_login_rate_limited,
    record_login_failure,
)

router = APIRouter(prefix="/auth", tags=["auth"])


def _client_ip(request: Request) -> str:
    forwarded = request.headers.get("X-Forwarded-For")
    if forwarded:
        return forwarded.split(",")[0].strip()
    return request.client.host if request.client else "unknown"


def _safe_next_url(next_url: Optional[str]) -> str:
    if next_url and next_url.startswith("/admin") and not next_url.startswith("//"):
        return next_url
    return "/admin"


@router.post("/login", response_model=TokenOut)
def login_api(payload: LoginIn, request: Request, db: Session = Depends(get_db)):
    ip = _client_ip(request)
    if is_login_rate_limited(ip):
        raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS, "Too many login attempts")
    user = authenticate_user(db, payload.username, payload.password)
    if not user:
        record_login_failure(ip)
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid credentials")
    clear_login_failures(ip)
    token = create_access_token(user.username)
    return TokenOut(access_token=token)


@router.post("/login-form")
def login_form(
    request: Request,
    username: str = Form(...),
    password: str = Form(...),
    next_url: Optional[str] = Form(None, alias="next"),
    db: Session = Depends(get_db),
):
    """Browser form login -> set cookie, redirect to /admin."""
    ip = _client_ip(request)
    safe_next = _safe_next_url(next_url)
    next_param = f"&next={quote(safe_next, safe='/')}" if next_url else ""

    if is_login_rate_limited(ip):
        return RedirectResponse(url=f"/admin/login?error=rate_limit{next_param}", status_code=303)

    user = authenticate_user(db, username, password)
    if not user:
        record_login_failure(ip)
        return RedirectResponse(url=f"/admin/login?error=1{next_param}", status_code=303)

    clear_login_failures(ip)
    token = create_access_token(user.username)
    resp = RedirectResponse(url=safe_next, status_code=303)
    resp.set_cookie(
        "access_token",
        token,
        httponly=True,
        samesite="lax",
        secure=settings.COOKIE_SECURE,
        max_age=settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60,
    )
    return resp


@router.post("/logout")
def logout():
    resp = RedirectResponse(url="/", status_code=303)
    resp.delete_cookie("access_token")
    return resp
