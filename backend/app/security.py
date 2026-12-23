from __future__ import annotations

import hashlib
import re
import secrets
from datetime import datetime, timedelta, timezone

from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError
from fastapi import Depends, HTTPException, Request, Response
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.database import get_db
from app.models import User, UserSession, utcnow

_hasher = PasswordHasher()
SESSION_COOKIE = "rf_session"
CSRF_COOKIE = "rf_csrf"
_EMAIL = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def hash_password(password: str) -> str:
    return _hasher.hash(password)


def verify_password(password: str, password_hash: str) -> bool:
    try:
        return _hasher.verify(password_hash, password)
    except VerifyMismatchError:
        return False


def validate_password(password: str) -> None:
    if len(password) < 10 or len(password) > 128:
        raise HTTPException(status_code=422, detail="Password must be 10 to 128 characters.")
    if not re.search(r"[A-Za-z]", password) or not re.search(r"\d", password):
        raise HTTPException(status_code=422, detail="Password must include a letter and a number.")


def validate_email(email: str) -> str:
    cleaned = email.strip().lower()
    if not _EMAIL.match(cleaned) or len(cleaned) > 320:
        raise HTTPException(status_code=422, detail="Enter a valid email address.")
    return cleaned


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def cookie_kwargs(*, httponly: bool, max_age: int) -> dict:
    settings = get_settings()
    return {
        "httponly": httponly,
        "secure": settings.cookie_secure,
        "samesite": settings.cookie_samesite,
        "path": "/",
        "max_age": max_age,
    }


def set_csrf_cookie(response: Response, token: str | None = None) -> str:
    token = token or secrets.token_urlsafe(32)
    response.set_cookie(CSRF_COOKIE, token, **cookie_kwargs(httponly=True, max_age=60 * 60 * 24 * 14))
    return token


def issue_session(db: Session, user: User, user_agent: str) -> tuple[str, str]:
    raw = secrets.token_urlsafe(32)
    csrf = secrets.token_urlsafe(32)
    settings = get_settings()
    row = UserSession(
        user_id=user.id,
        token_hash=hash_token(raw),
        csrf_token=csrf,
        expires_at=datetime.now(timezone.utc) + timedelta(hours=settings.session_ttl_hours),
        user_agent=user_agent[:300],
    )
    db.add(row)
    db.commit()
    return raw, csrf


def apply_auth_cookies(response: Response, raw_token: str, csrf: str) -> None:
    settings = get_settings()
    max_age = settings.session_ttl_hours * 3600
    response.set_cookie(SESSION_COOKIE, raw_token, **cookie_kwargs(httponly=True, max_age=max_age))
    response.set_cookie(CSRF_COOKIE, csrf, **cookie_kwargs(httponly=True, max_age=max_age))


def clear_auth_cookies(response: Response) -> None:
    response.delete_cookie(SESSION_COOKIE, path="/")
    response.delete_cookie(CSRF_COOKIE, path="/")


def get_current_user(request: Request, db: Session = Depends(get_db)) -> User:
    raw = request.cookies.get(SESSION_COOKIE)
    if not raw:
        raise HTTPException(status_code=401, detail="Authentication required.")
    row = db.scalar(select(UserSession).where(UserSession.token_hash == hash_token(raw), UserSession.revoked.is_(False)))
    if row is None or row.expires_at < utcnow():
        raise HTTPException(status_code=401, detail="Session expired. Sign in again.")
    user = db.get(User, row.user_id)
    if user is None:
        raise HTTPException(status_code=401, detail="Authentication required.")
    request.state.session = row
    return user


def enforce_csrf(request: Request) -> None:
    if request.method in {"GET", "HEAD", "OPTIONS"}:
        return
    header = request.headers.get("x-csrf-token", "")
    cookie = request.cookies.get(CSRF_COOKIE, "")
    session = getattr(request.state, "session", None)
    if header and cookie and secrets.compare_digest(header, cookie):
        return
    if session is not None and header and secrets.compare_digest(header, session.csrf_token):
        return
    raise HTTPException(status_code=403, detail="CSRF token missing or invalid.")
