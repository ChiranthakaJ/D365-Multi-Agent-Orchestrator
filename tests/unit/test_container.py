# tests/unit/test_container.py
# Offline unit tests for the composition root (`container.py`).
# Verifies that `build_container()` switches cleanly between Phase 1 mock
# defaults and Phase 2 live adapters based on validated Settings, while
# keeping the returned `OrchestratorContainer` typed against domain Protocols.

# Enable postponed evaluation of annotations for clean Python 3.10+ typing
from __future__ import annotations

# Pydantic SecretStr for masked API key injection and pytest for assertions
from pydantic import SecretStr
import pytest

# Concrete adapters imported solely to assert what the composition root wired
from orchestrator.adapters.dataverse import DataverseClient, InMemoryDataverse
from orchestrator.adapters.foundry_llm import (
    FoundryResolutionDrafter,
    FoundryTriageClassifier,
)
from orchestrator.adapters.mock_llm import (
    InMemoryResolutionDrafter,
    InMemoryTriageClassifier,
)

# Settings model and composition root under test
from orchestrator.config import Settings
from orchestrator.container import OrchestratorContainer, build_container


# ---------------------------------------------------------------------------
# 1. PHASE 1 DEFAULT WIRING (ZERO-CONFIG LOCAL MODE)
# ---------------------------------------------------------------------------
def test_build_container_defaults_to_in_memory_adapters() -> None:
    """Calling build_container() with mock toggles returns Phase 1 defaults."""
    settings = Settings(
        use_mock_store=True,
        use_mock_llm=True,
    )

    container = build_container(settings)

    assert isinstance(container, OrchestratorContainer)
    assert isinstance(container.case_reader, InMemoryDataverse)
    assert isinstance(container.case_writer, InMemoryDataverse)
    # Reader and writer should share the exact same in-memory store instance
    assert container.case_reader is container.case_writer
    assert isinstance(container.triage_classifier, InMemoryTriageClassifier)
    assert isinstance(container.resolution_drafter, InMemoryResolutionDrafter)


def test_build_container_respects_custom_mock_overrides() -> None:
    """Explicitly passed mock LLM adapters override the built-in defaults."""
    settings = Settings(use_mock_store=True, use_mock_llm=True)
    custom_triage = InMemoryTriageClassifier()
    custom_drafter = InMemoryResolutionDrafter()

    container = build_container(
        settings,
        mock_triage_classifier=custom_triage,
        mock_resolution_drafter=custom_drafter,
    )

    assert container.triage_classifier is custom_triage
    assert container.resolution_drafter is custom_drafter


# ---------------------------------------------------------------------------
# 2. PHASE 2 LIVE WIRING (CLOUD ADAPTERS)
# ---------------------------------------------------------------------------
def test_build_container_wires_live_adapters_when_mocks_disabled() -> None:
    """Flipping mock toggles to False wires DataverseClient and Foundry adapters."""
    settings = Settings(
        use_mock_store=False,
        use_mock_llm=False,
        foundry_project_endpoint="https://example.openai.azure.com",
        foundry_api_key=SecretStr("super-secret-key"),
        foundry_model_deployment="gpt-5-mini",
        agent_timeout_seconds=15.0,
    )

    container = build_container(
        settings,
        dataverse_base_url="https://contoso.crm.dynamics.com",
        dataverse_access_token="mock-dataverse-token",
    )

    assert isinstance(container.case_reader, DataverseClient)
    assert isinstance(container.case_writer, DataverseClient)
    assert container.case_reader is container.case_writer
    assert isinstance(container.triage_classifier, FoundryTriageClassifier)
    assert isinstance(container.resolution_drafter, FoundryResolutionDrafter)


# ---------------------------------------------------------------------------
# 3. FAIL-FAST GUARDRAILS
# ---------------------------------------------------------------------------
def test_build_container_fails_fast_without_foundry_credentials() -> None:
    """Raise ValueError immediately if USE_MOCK_LLM=false lacks Foundry creds."""
    settings = Settings(
        use_mock_store=True,
        use_mock_llm=False,
        foundry_project_endpoint=None,
        foundry_api_key=None,
    )

    with pytest.raises(ValueError, match="USE_MOCK_LLM=false"):
        build_container(settings)


def test_build_container_fails_fast_without_dataverse_credentials() -> None:
    """Raise ValueError immediately if USE_MOCK_STORE=false lacks Dataverse auth."""
    settings = Settings(
        use_mock_store=False,
        use_mock_llm=True,
    )

    with pytest.raises(ValueError, match="USE_MOCK_STORE=false"):
        build_container(
            settings,
            dataverse_base_url=None,
            dataverse_access_token=None,
        )
