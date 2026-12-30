"""Security, Argon2id password hashing, opaque DB sessions, RBAC, and rate limiting."""

from __future__ import annotations

from collections import defaultdict, deque
from datetime import datetime, timedelta, timezone
import hashlib
import logging
import secrets
import threading
import time
from typing import Deque, Dict, Optional

from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError
from fastapi import Depends, HTTPException, Request, status
from sqlalchemy.orm import Session

from app.config import get_settings
from app.database import get_db
from app.models.auth import AuthSessionModel, UserModel

logger = logging.getLogger(__name__)
_ph = PasswordHasher()

SESSION_COOKIE_NAME = "nee_session"
ROLE_ORDER = {"viewer": 1, "operator": 2, "admin": 3}


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def hash_password(password: str) -> str:
    return _ph.hash(password)


def verify_password(password_hash: str, password: str) -> bool:
    try:
        return bool(_ph.verify(password_hash, password))
    except (VerifyMismatchError, Exception):
        return False


def hash_session_token(raw_token: str) -> str:
    return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()


def create_session(db: Session, user: UserModel, ttl_hours: int) -> str:
    raw = secrets.token_urlsafe(32)
    sess = AuthSessionModel(
        token_hash=hash_session_token(raw),
        user_id=user.id,
        expires_at=_utcnow() + timedelta(hours=max(1, ttl_hours)),
        revoked=False,
    )
    db.add(sess)
    db.commit()
    return raw


def revoke_session(db: Session, raw_token: str) -> bool:
    th = hash_session_token(raw_token)
    sess = db.query(AuthSessionModel).filter(AuthSessionModel.token_hash == th).first()
    if not sess:
        return False
    sess.revoked = True
    db.commit()
    return True


def bootstrap_admin_if_needed(db: Session) -> None:
    """Create initial admin from env vars if configured; fail closed if remote auth has no admin."""
    s = get_settings()
    existing_admin = db.query(UserModel).filter(UserModel.role == "admin", UserModel.is_active.is_(True)).first()
    if existing_admin:
        return
    if s.bootstrap_admin_username and s.bootstrap_admin_password:
        if len(s.bootstrap_admin_password) < 8:
            raise RuntimeError("NEE_BOOTSTRAP_ADMIN_PASSWORD must be at least 8 characters.")
        user = UserModel(
            username=s.bootstrap_admin_username.strip(),
            password_hash=hash_password(s.bootstrap_admin_password),
            role="admin",
            is_active=True,
        )
        db.add(user)
        db.commit()
        logger.info("Bootstrapped administrator user '%s'.", user.username)
        return
    if s.effective_auth_required:
        raise RuntimeError(
            "Authenticated deployment mode requires at least one admin user. "
            "Set NEE_BOOTSTRAP_ADMIN_USERNAME and NEE_BOOTSTRAP_ADMIN_PASSWORD before startup."
        )


def resolve_authenticated_user(request: Request, db: Session) -> Optional[UserModel]:
    raw_token = request.cookies.get(SESSION_COOKIE_NAME)
    if not raw_token:
        auth = request.headers.get("Authorization", "")
        if auth.lower().startswith("bearer "):
            raw_token = auth[7:].strip()
    if not raw_token:
        return None
    sess = (
        db.query(AuthSessionModel)
        .filter(AuthSessionModel.token_hash == hash_session_token(raw_token), AuthSessionModel.revoked.is_(False))
        .first()
    )
    if not sess:
        return None
    exp = sess.expires_at
    if exp.tzinfo is None:
        exp = exp.replace(tzinfo=timezone.utc)
    if exp <= _utcnow():
        return None
    user = db.query(UserModel).filter(UserModel.id == sess.user_id, UserModel.is_active.is_(True)).first()
    return user


def require_role(min_role: str):
    """FastAPI dependency enforcing RBAC when authenticated mode is active."""
    min_level = ROLE_ORDER[min_role]

    def _dep(request: Request, db: Session = Depends(get_db)) -> Optional[UserModel]:
        if not get_settings().effective_auth_required:
            return None
        user = resolve_authenticated_user(request, db)
        if user is None:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Authentication required.",
            )
        if ROLE_ORDER.get(user.role, 0) < min_level:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Insufficient permissions (requires role '{min_role}').",
            )
        return user

    return _dep


class SlidingWindowRateLimiter:
    """Thread-safe in-memory per-client sliding-window rate limiter."""

    def __init__(self, max_requests: int, window_seconds: float = 60.0) -> None:
        self.max_requests = max(1, max_requests)
        self.window_seconds = window_seconds
        self._lock = threading.Lock()
        self._hits: Dict[str, Deque[float]] = defaultdict(deque)

    def allow(self, key: str) -> bool:
        now = time.monotonic()
        cutoff = now - self.window_seconds
        with self._lock:
            q = self._hits[key]
            while q and q[0] < cutoff:
                q.popleft()
            if len(q) >= self.max_requests:
                return False
            q.append(now)
            return True

    def reset(self) -> None:
        with self._lock:
            self._hits.clear()
