"""All configuration. Every value can be overridden with a CARD_AGENT_* variable."""

from datetime import date
from pathlib import Path

from pydantic import AliasChoices, Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_ROOT = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="CARD_AGENT_", env_file=BACKEND_ROOT / ".env", extra="ignore"
    )

    anthropic_api_key: SecretStr | None = Field(
        default=None, validation_alias=AliasChoices("ANTHROPIC_API_KEY", "anthropic_api_key")
    )
    primary_model: str = "claude-opus-5-5"
    fallback_models: list[str] = ["claude-sonnet-5-5"]
    effort: str = "low"
    max_output_tokens: int = 8000
    model_timeout_s: float = 30.0
    max_concurrent_model_calls: int = 8
    prompt_version: str = "v2"

    # The supplied accounts are a snapshot: statements fall due on 2026-09-08. Policy windows
    # ("6 months since the last increase") must be measured from the snapshot, not from today,
    # or the same evaluation case changes its answer as the calendar moves.
    as_of_date: date = date(2026, 9, 1)

    retrieval_top_k: int = 6
    max_agent_steps: int = 6
    max_repairs: int = 1
    turn_timeout_s: float = 90.0

    account_attempts: int = 2
    account_failure_rate: float = 1 / 12
    account_latency_s: float = 0.4

    # Enables failure simulation and the staff-only trace endpoints. Off in production.
    demo_mode: bool = True

    data_dir: Path = BACKEND_ROOT / "data"
    evals_dir: Path = BACKEND_ROOT / "evals"
    var_dir: Path = BACKEND_ROOT / "var"
    frontend_dist: Path = BACKEND_ROOT.parent / "frontend" / "dist"
