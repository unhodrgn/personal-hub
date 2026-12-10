import time
from datetime import datetime, timedelta, timezone
from typing import Optional

from jose import jwt, JWTError
from passlib.context import CryptContext
from sqlalchemy.orm import Session

from app.config import settings
from app.models.user import User

pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")
_login_attempts: dict[str, list[float]] = {}


def _prune_attempts(client_ip: str, now: float) -> list[float]:
    cutoff = now - settings.LOGIN_RATE_LIMIT_WINDOW_SECONDS
    recent = [ts for ts in _login_attempts.get(client_ip, []) if ts > cutoff]
    if recent:
        _login_attempts[client_ip] = recent
    else:
        _login_attempts.pop(client_ip, None)
    return recent


def is_login_rate_limited(client_ip: str) -> bool:
    recent = _prune_attempts(client_ip, time.monotonic())
    return len(recent) >= settings.LOGIN_RATE_LIMIT_MAX_ATTEMPTS


def record_login_failure(client_ip: str) -> None:
    now = time.monotonic()
    recent = _prune_attempts(client_ip, now)
    recent.append(now)
    _login_attempts[client_ip] = recent


def clear_login_failures(client_ip: str) -> None:
    _login_attempts.pop(client_ip, None)


def reset_login_rate_limiter() -> None:
    _login_attempts.clear()


def hash_password(plain: str) -> str:
    return pwd_context.hash(plain)


def verify_password(plain: str, hashed: str) -> bool:
    return pwd_context.verify(plain, hashed)


def create_access_token(subject: str, expires_minutes: Optional[int] = None) -> str:
    expire = datetime.now(timezone.utc) + timedelta(
        minutes=expires_minutes or settings.ACCESS_TOKEN_EXPIRE_MINUTES
    )
    to_encode = {"sub": subject, "exp": expire}
    return jwt.encode(to_encode, settings.SECRET_KEY, algorithm=settings.ALGORITHM)


def decode_token(token: str) -> Optional[str]:
    try:
        payload = jwt.decode(token, settings.SECRET_KEY, algorithms=[settings.ALGORITHM])
        return payload.get("sub")
    except JWTError:
        return None


def authenticate_user(db: Session, username: str, password: str) -> Optional[User]:
    user = db.query(User).filter(User.username == username).first()
    if not user or not verify_password(password, user.password_hash):
        return None
    return user


def ensure_admin_exists(db: Session) -> User:
    """Bootstrap: tạo admin user từ env nếu chưa có ai trong DB."""
    user = db.query(User).filter(User.username == settings.ADMIN_USERNAME).first()
    if user:
        return user
    user = User(
        username=settings.ADMIN_USERNAME,
        password_hash=hash_password(settings.ADMIN_PASSWORD),
        display_name=settings.ADMIN_USERNAME.title(),
        bio="Hi, this is my personal corner of the internet.",
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return user
