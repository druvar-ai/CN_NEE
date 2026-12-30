"""Application configuration settings for Network Evolution Engine."""

from functools import lru_cache
from pathlib import Path
from typing import List
from pydantic_settings import BaseSettings, SettingsConfigDict


ROOT_DIR = Path(__file__).resolve().parents[2]
DEFAULT_DB_PATH = ROOT_DIR / "data" / "nee.db"


class Settings(BaseSettings):
    """Runtime settings loaded from environment variables or .env file."""

    model_config = SettingsConfigDict(
        env_prefix="NEE_",
        env_file=str(ROOT_DIR / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "Network Evolution Engine"
    env: str = "development"
    host: str = "127.0.0.1"
    port: int = 8000
    database_url: str = f"sqlite:///{DEFAULT_DB_PATH.as_posix()}"
    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173"
    log_level: str = "INFO"

    # Input-size and safety limits
    max_nodes: int = 200
    max_links: int = 1000
    max_demands: int = 500
    max_optimization_evaluations: int = 10000
    max_failure_scenarios: int = 100

    # Bounded single-process job execution limits
    max_concurrent_jobs: int = 2
    max_queued_jobs: int = 8
    job_shutdown_timeout_seconds: float = 5.0
    max_sync_compare_budget: int = 120
    max_sync_compare_repeats: int = 3

    # Phase 5: Optional LLM provider configuration (100% offline by default)
    llm_provider: str = "none"  # none, local, openai_compatible
    llm_base_url: str = ""
    llm_model: str = ""
    llm_api_key: str = ""
    llm_timeout_seconds: float = 10.0
    llm_max_response_bytes: int = 32768
    llm_allow_external_data: bool = False

    # Phase 6: Deployment, authentication, and request protection
    deployment_mode: str = "local"  # local | authenticated
    auth_required: bool = False
    session_ttl_hours: int = 12
    session_cookie_secure: bool = False
    rate_limit_requests_per_minute: int = 600
    login_rate_limit_per_minute: int = 15
    max_request_body_bytes: int = 2_097_152  # 2 MiB
    allowed_hosts: str = "127.0.0.1,localhost,testserver"
    bootstrap_admin_username: str = ""
    bootstrap_admin_password: str = ""

    @property
    def allowed_hosts_list(self) -> List[str]:
        return [h.strip() for h in self.allowed_hosts.split(",") if h.strip()]

    @property
    def effective_auth_required(self) -> bool:
        return bool(self.auth_required or self.deployment_mode.lower() == "authenticated")

    @property
    def cors_origins_list(self) -> List[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return cached application settings instance."""
    return Settings()
