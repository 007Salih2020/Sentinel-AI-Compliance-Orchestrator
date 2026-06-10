"""Application configuration."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import List

from pydantic import Field, computed_field
from pydantic_settings import BaseSettings, SettingsConfigDict


ROOT_DIR = Path(__file__).resolve().parent.parent


class Settings(BaseSettings):
    """Runtime settings loaded from environment variables."""

    model_config = SettingsConfigDict(
        env_file=ROOT_DIR / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
        populate_by_name=True,
    )

    app_name: str = Field(default="Sentinel AI Compliance Orchestrator", alias="APP_NAME")
    app_env: str = Field(default="development", alias="APP_ENV")
    mock_mode: bool = Field(default=True, alias="MOCK_MODE")
    log_level: str = Field(default="INFO", alias="LOG_LEVEL")

    api_host: str = Field(default="0.0.0.0", alias="API_HOST")
    api_port: int = Field(default=8000, alias="API_PORT")
    ui_port: int = Field(default=8501, alias="UI_PORT")
    saco_api_base_url: str = Field(default="http://127.0.0.1:8000", alias="SACO_API_BASE_URL")

    azure_openai_endpoint: str | None = Field(default=None, alias="AZURE_OPENAI_ENDPOINT")
    azure_openai_key: str | None = Field(default=None, alias="AZURE_OPENAI_KEY")
    azure_openai_deployment: str = Field(default="gpt-4o", alias="AZURE_OPENAI_DEPLOYMENT")
    azure_openai_api_version: str = Field(default="2024-10-21", alias="AZURE_OPENAI_API_VERSION")

    sentinel_workspace_id: str | None = Field(default=None, alias="SENTINEL_WORKSPACE_ID")
    key_vault_url: str | None = Field(default=None, alias="KEY_VAULT_URL")
    reports_dir: Path = Field(default=ROOT_DIR / "reports", alias="REPORTS_DIR")
    control_mapping_dir: Path = Field(default=ROOT_DIR / "data" / "control_mappings")
    mock_data_file: Path = Field(default=ROOT_DIR / "data" / "seed" / "mock_sentinel.json")
    ai_policy_file: Path = Field(default=ROOT_DIR / "data" / "policies" / "ai_policy.json")

    default_frameworks: List[str] = Field(
        default_factory=lambda: ["ISO27001", "HITRUST", "NIST"],
        alias="DEFAULT_FRAMEWORKS",
    )
    required_tables: List[str] = Field(
        default_factory=lambda: [
            "SigninLogs",
            "SecurityEvent",
            "CommonSecurityLog",
            "AzureActivity",
            "SecurityAlert",
            "SecurityIncident",
        ],
        alias="REQUIRED_TABLES",
    )
    stale_ingestion_threshold_hours: int = Field(default=24, alias="STALE_INGESTION_THRESHOLD_HOURS")
    policy_review_threshold_days: int = Field(default=365, alias="POLICY_REVIEW_THRESHOLD_DAYS")
    max_assessment_history: int = Field(default=20, alias="MAX_ASSESSMENT_HISTORY")

    @computed_field
    @property
    def prompts_dir(self) -> Path:
        return ROOT_DIR / "src" / "ai" / "prompts"

    @computed_field
    @property
    def run_history_file(self) -> Path:
        return self.reports_dir / "assessment_history.json"

    @computed_field
    @property
    def audit_log_file(self) -> Path:
        return self.reports_dir / "audit.log"

    @computed_field
    @property
    def latest_report_file(self) -> Path:
        return self.reports_dir / "latest_assessment.json"


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return cached settings."""

    return Settings()
