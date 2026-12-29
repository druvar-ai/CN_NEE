"""FastAPI application entrypoint for Network Evolution Engine (NEE)."""

from contextlib import asynccontextmanager
import logging
import platform
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.api import (
    agent_routes,
    analysis_routes,
    experiment_routes,
    optimization_routes,
    simulation_routes,
    topology_routes,
)
from app.config import get_settings
from app.database import SessionLocal, init_db
from app.services.job_executor import get_job_executor, recover_interrupted_jobs
from app.services.sample_data import seed_sample_topologies
from app.utils.logging_config import setup_logging

settings = get_settings()
setup_logging(settings.log_level)
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    logger.info("Initializing Network Evolution Engine database and synthetic samples...")
    init_db()
    executor = get_job_executor()
    executor.reset_for_accepting_jobs()
    db = SessionLocal()
    try:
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
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins_list,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "DELETE", "OPTIONS"],
    allow_headers=["*"],
)


@app.exception_handler(Exception)
async def unhandled_exception_handler(_request: Request, exc: Exception):
    logger.exception("Unhandled server exception: %s", exc)
    return JSONResponse(
        status_code=500,
        content={"detail": "Internal server error. Check server logs for details."},
    )


app.include_router(topology_routes.router, prefix="/api")
app.include_router(analysis_routes.router, prefix="/api")
app.include_router(simulation_routes.router, prefix="/api")
app.include_router(optimization_routes.router, prefix="/api")
app.include_router(experiment_routes.router, prefix="/api")
app.include_router(agent_routes.router, prefix="/api")


@app.get("/api/health", tags=["Health"])
def health_check():
    return {
        "status": "healthy",
        "service": settings.app_name,
        "platform": platform.system(),
        "python_version": platform.python_version(),
        "mininet_mode": "optional_wsl2_only",
        "simulation_mode": "deterministic_graph_flow_model",
    }
