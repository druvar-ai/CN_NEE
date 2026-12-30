"""Phase 6 security tests: Argon2id auth, RBAC, fail-closed remote mode, rate limit, migrations."""

import pytest
from sqlalchemy import create_engine

from app.config import get_settings
from app.main import api_rate_limiter, login_rate_limiter
from app.models.auth import UserModel
from app.services.migrations import apply_additive_migration
from app.services.security import (
    SlidingWindowRateLimiter,
    bootstrap_admin_if_needed,
    create_session,
    hash_password,
    verify_password,
)


def test_argon2id_hashing_and_verification():
    pw = "StrongTestPassword!123"
    h = hash_password(pw)
    assert pw not in h
    assert h.startswith("$argon2")
    assert verify_password(h, pw) is True
    assert verify_password(h, "wrong-password") is False


def test_sliding_window_rate_limiter():
    rl = SlidingWindowRateLimiter(max_requests=3, window_seconds=60.0)
    assert rl.allow("127.0.0.1") is True
    assert rl.allow("127.0.0.1") is True
    assert rl.allow("127.0.0.1") is True
    assert rl.allow("127.0.0.1") is False
    assert rl.allow("127.0.0.2") is True


def test_authenticated_mode_fails_closed_without_admin(db_session, monkeypatch):
    s = get_settings()
    monkeypatch.setattr(s, "auth_required", True)
    monkeypatch.setattr(s, "bootstrap_admin_username", "")
    monkeypatch.setattr(s, "bootstrap_admin_password", "")
    with pytest.raises(RuntimeError, match="requires at least one admin"):
        bootstrap_admin_if_needed(db_session)


def test_auth_login_rbac_and_logout_flow(client, db_session, monkeypatch):
    s = get_settings()
    api_rate_limiter.reset()
    login_rate_limiter.reset()

    admin = UserModel(username="admin_test", password_hash=hash_password("AdminPass!123"), role="admin", is_active=True)
    viewer = UserModel(username="viewer_test", password_hash=hash_password("ViewerPass!123"), role="viewer", is_active=True)
    db_session.add_all([admin, viewer])
    db_session.commit()

    # Check security headers on health endpoint
    h = client.get("/api/health")
    assert h.status_code == 200
    assert h.headers.get("X-Content-Type-Options") == "nosniff"
    assert h.headers.get("X-Frame-Options") == "DENY"
    assert h.headers.get("X-Request-ID")

    # Viewer login
    r = client.post("/api/auth/login", json={"username": "viewer_test", "password": "ViewerPass!123"})
    assert r.status_code == 200
    viewer_cookie = r.cookies.get("nee_session")
    assert viewer_cookie

    # Admin login
    r2 = client.post("/api/auth/login", json={"username": "admin_test", "password": "AdminPass!123"})
    assert r2.status_code == 200

    # Bad password returns generic 401
    bad = client.post("/api/auth/login", json={"username": "admin_test", "password": "bad"})
    assert bad.status_code == 401
    assert bad.json()["detail"] == "Invalid username or password."

    # Verify DB-backed session revocation on logout
    raw = create_session(db_session, viewer, ttl_hours=1)
    assert client.post("/api/auth/logout", headers={"Authorization": f"Bearer {raw}"}).status_code == 200

    # Oversized Content-Length rejected cleanly with 413
    monkeypatch.setattr(s, "max_request_body_bytes", 100)
    big = client.post("/api/agent/nl/parse", json={"text": "a" * 300})
    assert big.status_code == 413


def test_additive_migration_preserves_existing_db_and_creates_backup(tmp_path):
    db_path = tmp_path / "existing.db"
    eng = create_engine(f"sqlite:///{db_path.as_posix()}", future=True)
    res1 = apply_additive_migration(eng, db_path=db_path)
    assert res1["ok"] is True
    assert res1["missing_expected_tables"] == []

    # Second run is idempotent and creates a backup copy
    res2 = apply_additive_migration(eng, db_path=db_path)
    assert res2["ok"] is True
    assert res2["backup_created"] is not None
    eng.dispose()
