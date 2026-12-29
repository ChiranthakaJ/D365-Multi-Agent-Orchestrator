# tests/test_foundry_llm.py
# Offline unit tests for the Microsoft Foundry LLM adapters (`foundry_llm.py`).
# Intercepts outbound `httpx.AsyncClient.post` calls so we can verify request
# payloads, Pydantic v2 validation, and HITL safety guardrails without hitting
# a live Azure endpoint or incurring token costs.

# Enable postponed evaluation of annotations for clean Python 3.10+ typing
from __future__ import annotations

# Standard-library helpers for UTC timestamps and building mock JSON payloads
from datetime import datetime, timezone
import json
from typing import Any

# Async HTTP client (patched during tests) and Pydantic validation error type
import httpx
from pydantic import SecretStr, ValidationError
import pytest

# Modules under test: adapter classes, factory, Settings, and domain schemas
from orchestrator.adapters.foundry_llm import (
    FoundryResolutionDrafter,
    FoundryTriageClassifier,
    build_foundry_adapters,
)
from orchestrator.config import Settings
from orchestrator.domain.schemas import (
    CasePriority,
    CaseRecord,
    SLADecision,
)


# ---------------------------------------------------------------------------
# SHARED TEST FIXTURES
# ---------------------------------------------------------------------------
@pytest.fixture
def sample_case() -> CaseRecord:
    """Reusable immutable CaseRecord for triage and resolution tests."""
    return CaseRecord(
        case_id="CASE-1001",
        title="Production API returning 503",
        description="Checkout service has been timing out for 15 minutes.",
        customer_tier="enterprise",
        created_at=datetime(2026, 12, 27, 8, 30, tzinfo=timezone.utc),
        idempotency_key="CASE-1001:v1",
    )


@pytest.fixture
def sample_sla() -> SLADecision:
    """Reusable deterministic SLADecision representing a high-risk case."""
    return SLADecision(
        sla_breach_risk=True,
        target_response_minutes=30,
        requires_human_approval=True,
        rule_triggered="ENTERPRISE_CRITICAL_30M",
    )


def _mock_foundry_response(content_dict: dict[str, Any]) -> httpx.Response:
    """Build a synthetic 200 OK chat completions response from a JSON dict."""
    envelope = {
        "choices": [
            {
                "message": {
                    # Mirror the stringified JSON payload Foundry returns
                    "content": json.dumps(content_dict),
                }
            }
        ]
    }
    return httpx.Response(
        status_code=200,
        json=envelope,
        request=httpx.Request("POST", "https://mock.foundry.local/chat/completions"),
    )


# ---------------------------------------------------------------------------
# 1. TRIAGE CLASSIFIER TESTS
# ---------------------------------------------------------------------------
@pytest.mark.asyncio
async def test_triage_classifier_parses_valid_json(
    monkeypatch: pytest.MonkeyPatch, sample_case: CaseRecord
) -> None:
    """Verify valid JSON from Foundry maps cleanly into a TriageResult."""
    captured: dict[str, Any] = {}

    async def fake_post(
        self: httpx.AsyncClient, url: str, **kwargs: Any
    ) -> httpx.Response:
        # Capture URL, headers, and JSON body so we can assert request wiring
        captured["url"] = url
        captured["headers"] = kwargs.get("headers", {})
        captured["json"] = kwargs.get("json", {})
        return _mock_foundry_response(
            {
                "category": "outage",
                "priority": "critical",
                "confidence": 0.94,
                "rationale": "Enterprise checkout API returning 503 errors.",
            }
        )

    # Intercept every AsyncClient.post call for the duration of this test
    monkeypatch.setattr(httpx.AsyncClient, "post", fake_post)

    classifier = FoundryTriageClassifier(
        endpoint="https://example.openai.azure.com/",
        api_key="test-key",
        deployment="gpt-5-mini",
    )
    result = await classifier.classify(sample_case)

    # Verify domain schema mapping
    assert result.category == "outage"
    assert result.priority == CasePriority.CRITICAL
    assert result.confidence == 0.94

    # Verify trailing slash normalization and JSON-object response format
    assert (
        captured["url"]
        == "https://example.openai.azure.com/openai/deployments/gpt-5-mini/chat/completions?api-version=2024-10-21"
    )
    assert captured["headers"]["api-key"] == "test-key"
    assert captured["json"]["response_format"] == {"type": "json_object"}


@pytest.mark.asyncio
async def test_triage_classifier_rejects_invalid_confidence(
    monkeypatch: pytest.MonkeyPatch, sample_case: CaseRecord
) -> None:
    """Ensure Pydantic v2 blocks out-of-range confidence scores (> 1.0)."""

    async def fake_post(
        self: httpx.AsyncClient, url: str, **kwargs: Any
    ) -> httpx.Response:
        _ = (url, kwargs)
        return _mock_foundry_response(
            {
                "category": "outage",
                "priority": "high",
                "confidence": 1.5,  # Invalid: violates Field(ge=0.0, le=1.0)
                "rationale": "Overconfident model output.",
            }
        )

    monkeypatch.setattr(httpx.AsyncClient, "post", fake_post)

    classifier = FoundryTriageClassifier(
        endpoint="https://example.openai.azure.com",
        api_key="test-key",
        deployment="gpt-5-mini",
    )
    with pytest.raises(ValidationError):
        await classifier.classify(sample_case)


# ---------------------------------------------------------------------------
# 2. RESOLUTION DRAFTER TESTS
# ---------------------------------------------------------------------------
@pytest.mark.asyncio
async def test_resolution_drafter_enforces_hitl_guardrail(
    monkeypatch: pytest.MonkeyPatch,
    sample_case: CaseRecord,
    sample_sla: SLADecision,
) -> None:
    """Force approved=False and anchor case_id even if the LLM tries to override."""

    async def fake_post(
        self: httpx.AsyncClient, url: str, **kwargs: Any
    ) -> httpx.Response:
        _ = (url, kwargs)
        return _mock_foundry_response(
            {
                "case_id": "WRONG-ID",
                "action_type": "escalate_on_call",
                "summary": "Page platform on-call immediately.",
                "draft_response": "Our engineering team is investigating the 503 outage.",
                "approved": True,  # Attempted LLM self-approval — must be ignored
            }
        )

    monkeypatch.setattr(httpx.AsyncClient, "post", fake_post)

    # First construct a valid TriageResult input for the drafter
    from orchestrator.domain.schemas import TriageResult

    triage = TriageResult(
        category="outage",
        priority=CasePriority.CRITICAL,
        confidence=0.95,
        rationale="Production checkout down.",
    )

    drafter = FoundryResolutionDrafter(
        endpoint="https://example.openai.azure.com",
        api_key="test-key",
        deployment="gpt-5-mini",
    )
    proposal = await drafter.draft(sample_case, triage, sample_sla)

    assert proposal.case_id == sample_case.case_id
    assert proposal.action_type == "escalate_on_call"
    assert proposal.approved is False


# ---------------------------------------------------------------------------
# 3. FACTORY GUARD TESTS
# ---------------------------------------------------------------------------
def test_build_foundry_adapters_fails_fast_without_credentials() -> None:
    """Raise ValueError immediately if Foundry endpoint or API key is missing."""
    settings = Settings(
        use_mock_llm=False,
        foundry_project_endpoint=None,
        foundry_api_key=None,
    )
    with pytest.raises(ValueError, match="USE_MOCK_LLM=false"):
        build_foundry_adapters(settings)


def test_build_foundry_adapters_returns_live_instances() -> None:
    """Unwrap SecretStr cleanly and return both typed adapter instances."""
    settings = Settings(
        use_mock_llm=False,
        foundry_project_endpoint="https://example.openai.azure.com",
        foundry_api_key=SecretStr("super-secret-key"),
        foundry_model_deployment="gpt-5-mini",
        agent_timeout_seconds=10.0,
    )

    triage, drafter = build_foundry_adapters(settings)

    assert isinstance(triage, FoundryTriageClassifier)
    assert isinstance(drafter, FoundryResolutionDrafter)
