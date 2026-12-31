# src/orchestrator/config.py
# Single source of truth for runtime configuration across Phase 1 (local mocks)
# and Phase 2 (live Microsoft Foundry & Dataverse adapters).
# Powered by pydantic-settings so env vars are typed and validated at startup.
# Centralized, validated runtime configuration using pydantic-settings.

# Cache the Settings instance in memory to avoid re-reading .env on every call
from functools import lru_cache

# Restrict environment names to an explicit, known set of values
from typing import Literal

# Field adds metadata/constraints; SecretStr masks sensitive keys in logs/repr
from pydantic import Field, SecretStr

# BaseSettings handles env var loading; SettingsConfigDict configures its behavior
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Validated runtime settings pulled from OS environment variables and .env."""

    # Point pydantic-settings to the local .env file (git-ignored) and ignore any
    # unrelated OS environment variables so startup doesn't fail on extra keys
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # Deployment stage — controls logging, behavior, and environment-specific rules
    environment: Literal["local", "dev", "prod"] = "local"

    # Toggle for the LLM adapter: True keeps Phase 1 deterministic in-memory mocks,
    # False routes requests to the live Microsoft Foundry deployment
    use_mock_llm: bool = Field(
        default=True,
        description="When True, use deterministic in-memory agents instead of Foundry.",
    )

    # Toggle for the persistence adapter: True uses InMemoryDataverse,
    # False switches over to the live Dataverse Web API
    use_mock_store: bool = Field(
        default=True,
        description="When True, use InMemoryDataverse instead of live Dataverse.",
    )

    # Microsoft Foundry connection details (left optional while running mock mode)
    foundry_project_endpoint: str | None = Field(default=None)
    # Wrapped in SecretStr so the API key never leaks into stack traces or logs
    foundry_api_key: SecretStr | None = Field(default=None)
    # Target model deployment name configured inside the Foundry project
    foundry_model_deployment: str = Field(default="gpt-5-mini")

    # Execution guardrail: hard timeout per agent call (must be strictly positive)
    agent_timeout_seconds: float = Field(default=15.0, gt=0.0)
    
     # Toggle for HITL approval notifications: True keeps InMemoryApprovalNotifier
    use_mock_approval: bool = Field(
        default=True,
        description="When True, use InMemoryApprovalNotifier instead of Teams webhook.",
    )
    teams_approval_webhook_url: SecretStr | None = Field(default=None)

    # Toggle for audit tracing: True keeps InMemoryAuditTracer
    use_mock_audit: bool = Field(
        default=True,
        description="When True, use InMemoryAuditTracer instead of structured/Azure Monitor tracer.",
    )
    applicationinsights_connection_string: SecretStr | None = Field(default=None)


@lru_cache
def get_settings() -> Settings:
    """Return a singleton Settings object so .env is parsed only once per process."""
    return Settings()
