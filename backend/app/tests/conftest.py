"""Pytest fixtures for isolated SQLite test database and FastAPI TestClient."""

import sys
from pathlib import Path
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker

BACKEND_DIR = Path(__file__).resolve().parents[2]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.database import Base, get_db  # noqa: E402
from app.main import app  # noqa: E402


@pytest.fixture()
def db_session(tmp_path):
    db_path = tmp_path / "test_nee.db"
    eng = create_engine(
        f"sqlite:///{db_path.as_posix()}",
        connect_args={"check_same_thread": False},
        future=True,
    )

    @event.listens_for(eng, "connect")
    def _pragma(dbapi_conn, _rec):
        cur = dbapi_conn.cursor()
        cur.execute("PRAGMA foreign_keys=ON")
        cur.close()

    Base.metadata.create_all(bind=eng)
    TestSession = sessionmaker(autocommit=False, autoflush=False, bind=eng, future=True)
    session = TestSession()
    try:
        yield session
    finally:
        session.close()
        eng.dispose()


@pytest.fixture()
def client(db_session, tmp_path, monkeypatch):
    from app.main import api_rate_limiter, login_rate_limiter

    api_rate_limiter.reset()
    login_rate_limiter.reset()
    # Dependency overrides alone do not isolate startup recovery or sample seeding.
    startup_engine = create_engine(f"sqlite:///{(tmp_path / 'startup.db').as_posix()}")
    monkeypatch.setattr("app.main.SessionLocal", sessionmaker(bind=startup_engine))
    monkeypatch.setattr("app.main.init_db", lambda: Base.metadata.create_all(startup_engine))

    def _override_get_db():
        try:
            yield db_session
        finally:
            pass

    app.dependency_overrides[get_db] = _override_get_db
    try:
        with TestClient(app) as tc:
            yield tc
    finally:
        app.dependency_overrides.clear()
        startup_engine.dispose()
