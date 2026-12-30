"""Authentication and user-management REST routes."""

from __future__ import annotations

from typing import Literal
from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.config import get_settings
from app.database import get_db
from app.models.auth import UserModel
from app.services.security import (
    SESSION_COOKIE_NAME,
    create_session,
    hash_password,
    require_role,
    resolve_authenticated_user,
    revoke_session,
    verify_password,
)

router = APIRouter(prefix="/auth", tags=["Authentication"])


class LoginRequest(BaseModel):
    username: str = Field(..., min_length=1, max_length=80)
    password: str = Field(..., min_length=1, max_length=256)


class UserCreateRequest(BaseModel):
    username: str = Field(..., min_length=3, max_length=80, pattern=r"^[A-Za-z0-9_.\-]+$")
    password: str = Field(..., min_length=8, max_length=256)
    role: Literal["admin", "operator", "viewer"] = "operator"


@router.get("/status")
def auth_status(request: Request, db: Session = Depends(get_db)):
    s = get_settings()
    user = resolve_authenticated_user(request, db)
    return {
        "deployment_mode": s.deployment_mode,
        "auth_required": s.effective_auth_required,
        "authenticated": user is not None,
        "user": {"username": user.username, "role": user.role} if user else None,
    }


@router.post("/login")
def login(payload: LoginRequest, response: Response, db: Session = Depends(get_db)):
    user = db.query(UserModel).filter(UserModel.username == payload.username.strip(), UserModel.is_active.is_(True)).first()
    if not user or not verify_password(user.password_hash, payload.password):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid username or password.",
        )
    s = get_settings()
    token = create_session(db, user, ttl_hours=s.session_ttl_hours)
    response.set_cookie(
        key=SESSION_COOKIE_NAME,
        value=token,
        httponly=True,
        samesite="lax",
        secure=s.session_cookie_secure,
        max_age=s.session_ttl_hours * 3600,
    )
    return {"username": user.username, "role": user.role}


@router.post("/logout")
def logout(request: Request, response: Response, db: Session = Depends(get_db)):
    raw = request.cookies.get(SESSION_COOKIE_NAME)
    if not raw:
        auth = request.headers.get("Authorization", "")
        if auth.lower().startswith("bearer "):
            raw = auth[7:].strip()
    if raw:
        revoke_session(db, raw)
    response.delete_cookie(SESSION_COOKIE_NAME)
    return {"status": "logged_out"}


@router.get("/me")
def me(user: UserModel | None = Depends(require_role("viewer"))):
    if user is None:
        return {"mode": "local_unauthenticated", "role": "local_admin"}
    return {"id": user.id, "username": user.username, "role": user.role}


@router.post("/users", status_code=status.HTTP_201_CREATED)
def create_user(
    payload: UserCreateRequest,
    _admin: UserModel | None = Depends(require_role("admin")),
    db: Session = Depends(get_db),
):
    if db.query(UserModel).filter(UserModel.username == payload.username).first():
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Username already exists.")
    user = UserModel(
        username=payload.username,
        password_hash=hash_password(payload.password),
        role=payload.role,
        is_active=True,
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return {"id": user.id, "username": user.username, "role": user.role}
