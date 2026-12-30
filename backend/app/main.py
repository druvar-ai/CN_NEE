"""FastAPI application entrypoint for Network Evolution Engine (NEE)."""

from contextlib import asynccontextmanager
import logging
import platform
from uuid import uuid4
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.api import (
    agent_routes,
    analysis_routes,
    auth_routes,
    experiment_routes,
    nl_routes,
    optimization_routes,
    simulation_routes,
    topology_routes,
)
from app.config import get_settings
from app.database import SessionLocal, init_db
from app.services.job_executor import get_job_executor, recover_interrupted_jobs
from app.services.sample_data import seed_sample_topologies
from app.services.security import (
    ROLE_ORDER,
    SlidingWindowRateLimiter,
    bootstrap_admin_if_needed,
    resolve_authenticated_user,
)
from app.utils.logging_config import setup_logging

settings = get_settings()
setup_logging(settings.log_level)
logger = logging.getLogger(__name__)

api_rate_limiter = SlidingWindowRateLimiter(settings.rate_limit_requests_per_minute, window_seconds=60.0)
login_rate_limiter = SlidingWindowRateLimiter(settings.login_rate_limit_per_minute, window_seconds=60.0)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    logger.info("Initializing Network Evolution Engine database and synthetic samples...")
    init_db()
    executor = get_job_executor()
    executor.reset_for_accepting_jobs()
    db = SessionLocal()
    try:
        bootstrap_admin_if_needed(db)
        recover_interrupted_jobs(db)
        seed_sample_topologies(db, force=False)
    finally:
        db.close()
    yield
    logger.info("Shutting down Network Evolution Engine and cancelling active jobs...")
    executor.shutdown(timeout_seconds=settings.job_shutdown_timeout_seconds)
    logger.info("Shutdown complete.")


app = FastAPI(
    title="Network Evolution Engine (NEE)",
    description=(
        "An Evolutionary Optimization Framework for Resilient and Cost-Efficient Network Topology Design."
    ),
    version="2.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins_list,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "DELETE", "OPTIONS"],
    allow_headers=["*"],
)


@app.middleware("http")
async def security_and_protection_middleware(request: Request, call_next):
    req_id = request.headers.get("X-Request-ID") or uuid4().hex[:16]
    s = get_settings()
    path = request.url.path

    # Body size limit guard
    content_length = request.headers.get("content-length")
    if content_length:
        try:
            if int(content_length) > s.max_request_body_bytes:
                return JSONResponse(status_code=413, content={"detail": "Request payload too large."})
        except ValueError:
            return JSONResponse(status_code=400, content={"detail": "Invalid Content-Length header."})

    # Rate limiting (stricter on login endpoint)
    client_ip = request.client.host if request.client else "unknown"
    if path == "/api/auth/login" and request.method == "POST":
        if not login_rate_limiter.allow(client_ip):
            return JSONResponse(status_code=429, content={"detail": "Too many login attempts. Try again shortly."})
    elif path.startswith("/api/") and path != "/api/health":
        if not api_rate_limiter.allow(client_ip):
            return JSONResponse(status_code=429, content={"detail": "Rate limit exceeded."})

    # Global fail-closed RBAC gate when authenticated mode is enabled
    if (
        s.effective_auth_required
        and path.startswith("/api/")
        and path not in {"/api/health", "/api/auth/status", "/api/auth/login", "/api/auth/logout"}
        and request.method != "OPTIONS"
    ):
        db = SessionLocal()
        try:
            user = resolve_authenticated_user(request, db)
        finally:
            db.close()
        if user is None:
            return JSONResponse(status_code=401, content={"detail": "Authentication required."})
        required_role = "viewer" if request.method in {"GET", "HEAD"} else "operator"
        if path.startswith("/api/auth/users"):
            required_role = "admin"
        if ROLE_ORDER.get(user.role, 0) < ROLE_ORDER[required_role]:
            return JSONResponse(
                status_code=403,
                content={"detail": f"Insufficient permissions (requires role '{required_role}')."},
            )

    response = await call_next(request)
    response.headers["X-Request-ID"] = req_id
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "same-origin"
    return response


@app.exception_handler(Exception)
async def unhandled_exception_handler(_request: Request, exc: Exception):
    logger.exception("Unhandled server exception: %s", exc)
    return JSONResponse(
        status_code=500,
        content={"detail": "Internal server error. Check server logs for details."},
    )


app.include_router(auth_routes.router, prefix="/api")
app.include_router(topology_routes.router, prefix="/api")
app.include_router(analysis_routes.router, prefix="/api")
app.include_router(simulation_routes.router, prefix="/api")
app.include_router(optimization_routes.router, prefix="/api")
app.include_router(experiment_routes.router, prefix="/api")
app.include_router(agent_routes.router, prefix="/api")
app.include_router(nl_routes.router, prefix="/api")


@app.get("/api/health", tags=["Health"])
def health_check():
    return {
        "status": "healthy",
        "service": settings.app_name,
        "version": "2.0.0",
        "platform": platform.system(),
        "python_version": platform.python_version(),
        "mininet_mode": "optional_wsl2_only",
        "simulation_mode": "deterministic_graph_flow_model",
        "deployment_mode": settings.deployment_mode,
        "auth_required": settings.effective_auth_required,
    }
