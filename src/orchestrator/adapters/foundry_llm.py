# src/orchestrator/adapters/foundry_llm.py
# Probabilistic LLM adapter layer for D365-Multi-Agent-Orchestrator.
# Satisfies both `TriageClassifier` and `ResolutionDrafter` structural Protocols
# defined in `domain/protocols.py` without inheriting from them explicitly.
# Uses `httpx` directly so the domain and adapter layers stay lightweight and
# free of heavy vendor SDK lock-in.

# Enable postponed evaluation of annotations for clean Python 3.10+ typing
from __future__ import annotations

# Standard-library JSON parsing for strict structured-output deserialization
import json
from typing import Any

# Async HTTP client already installed in the venv for non-blocking Foundry calls
import httpx

# Pull validated runtime settings (including SecretStr API key and timeout)
from orchestrator.config import Settings

# Import immutable domain models — zero external SDK types leak past this boundary
from orchestrator.domain.schemas import (
    CaseRecord,
    ResolutionProposal,
    SLADecision,
    TriageResult,
)


# ---------------------------------------------------------------------------
# SHARED FOUNDRY HTTP CLIENT BASE
# ---------------------------------------------------------------------------
class _FoundryBaseClient:
    """Shared async HTTP plumbing for calling a Microsoft Foundry deployment."""

    def __init__(
        self,
        endpoint: str,
        api_key: str,
        deployment: str,
        timeout_seconds: float = 15.0,
        api_version: str = "2024-10-21",
    ) -> None:
        # Normalize base endpoint so URL construction stays predictable
        self._endpoint = endpoint.rstrip("/")
        self._deployment = deployment
        self._timeout = timeout_seconds
        self._api_version = api_version

        # Standard Foundry / Azure OpenAI authentication and JSON headers
        self._headers = {
            "api-key": api_key,
            "Content-Type": "application/json",
        }

    async def _complete_json(
        self, system_prompt: str, user_prompt: str
    ) -> dict[str, Any]:
        """POST a chat completion request expecting a strict JSON object back."""
        url = (
            f"{self._endpoint}/openai/deployments/{self._deployment}"
            f"/chat/completions?api-version={self._api_version}"
        )

        # Force JSON-object mode so Pydantic validation receives structured fields
        payload: dict[str, Any] = {
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            "response_format": {"type": "json_object"},
        }

        # Open a scoped async client bounded by AGENT_TIMEOUT_SECONDS
        async with httpx.AsyncClient(timeout=self._timeout) as client:
            response = await client.post(url, headers=self._headers, json=payload)
            # Fail loudly on 4xx/5xx so the orchestrator can retry or fallback
            response.raise_for_status()
            data = response.json()

        # Extract the assistant message text and parse it into a Python dict
        raw_content = data["choices"][0]["message"]["content"]
        return json.loads(raw_content)


# ---------------------------------------------------------------------------
# 1. TRIAGE CLASSIFIER ADAPTER (Satisfies `TriageClassifier` Protocol)
# ---------------------------------------------------------------------------
class FoundryTriageClassifier(_FoundryBaseClient):
    """Calls Microsoft Foundry to classify a CaseRecord into a TriageResult."""

    async def classify(self, case: CaseRecord) -> TriageResult:
        """Classify case category, priority, confidence, and rationale."""
        system_prompt = (
            "You are a Dynamics 365 Case Triage Agent. "
            "Respond ONLY with a valid JSON object matching these exact keys:\n"
            '{"category": string, "priority": "low"|"normal"|"high"|"critical", '
            '"confidence": float between 0.0 and 1.0, "rationale": string}'
        )

        user_prompt = (
            f"Case ID: {case.case_id}\n"
            f"Customer Tier: {case.customer_tier}\n"
            f"Title: {case.title}\n"
            f"Description: {case.description}"
        )

        parsed = await self._complete_json(system_prompt, user_prompt)
        # Enforce runtime Pydantic v2 validation (checks enum values & 0.0–1.0 bounds)
        return TriageResult.model_validate(parsed)


# ---------------------------------------------------------------------------
# 2. RESOLUTION DRAFTER ADAPTER (Satisfies `ResolutionDrafter` Protocol)
# ---------------------------------------------------------------------------
class FoundryResolutionDrafter(_FoundryBaseClient):
    """Calls Microsoft Foundry to draft a ResolutionProposal for a triaged case."""

    async def draft(
        self, case: CaseRecord, triage: TriageResult, sla: SLADecision
    ) -> ResolutionProposal:
        """Draft a proposed action type, summary, and customer-facing response."""
        system_prompt = (
            "You are a Dynamics 365 Case Resolution Agent. "
            "Respond ONLY with a valid JSON object matching these exact keys:\n"
            '{"action_type": string, "summary": string, "draft_response": string}'
        )

        user_prompt = (
            f"Case ID: {case.case_id}\n"
            f"Customer Tier: {case.customer_tier}\n"
            f"Title: {case.title}\n"
            f"Description: {case.description}\n\n"
            f"Triage Result: category={triage.category}, priority={triage.priority.value}, "
            f"confidence={triage.confidence:.2f}, rationale={triage.rationale}\n"
            f"SLA Decision: breach_risk={sla.sla_breach_risk}, "
            f"target_minutes={sla.target_response_minutes}, "
            f"requires_human_approval={sla.requires_human_approval}, "
            f"rule={sla.rule_triggered}"
        )

        parsed = await self._complete_json(system_prompt, user_prompt)
        
        # Inserted on 30-12-2026 by CSJ
        
        # Anchor case_id and approved=False deterministically in code —
        # never let the LLM self-approve its own proposal.
        # Using model_validate() gives clear Pydantic ValidationError diagnostics
        # instead of a raw KeyError if the model omits or renames a field.
        return ResolutionProposal.model_validate(
            {
                **parsed,
                "case_id": case.case_id,
                "approved": False,
            }
        )
        
        # End of insertion 30-12-2026 by CSJ

        # Anchor case_id and approved=False deterministically in code —
        # never let the LLM self-approve its own proposal.
        return ResolutionProposal(
            case_id=case.case_id,
            action_type=str(parsed["action_type"]),
            summary=str(parsed["summary"]),
            draft_response=str(parsed["draft_response"]),
            approved=False,
        )


# ---------------------------------------------------------------------------
# 3. ADAPTER FACTORY
# ---------------------------------------------------------------------------
def build_foundry_adapters(
    settings: Settings,
) -> tuple[FoundryTriageClassifier, FoundryResolutionDrafter]:
    """Construct live Foundry adapters from validated Settings (fail-fast guard)."""
    # Verify required credentials exist before returning live adapters
    if not settings.foundry_project_endpoint or not settings.foundry_api_key:
        raise ValueError(
            "USE_MOCK_LLM=false requires both FOUNDRY_PROJECT_ENDPOINT and FOUNDRY_API_KEY."
        )

    # Explicitly unwrap SecretStr only at the outbound HTTP adapter boundary
    api_key = settings.foundry_api_key.get_secret_value()
    common_kwargs = {
        "endpoint": settings.foundry_project_endpoint,
        "api_key": api_key,
        "deployment": settings.foundry_model_deployment,
        "timeout_seconds": settings.agent_timeout_seconds,
    }

    return (
        FoundryTriageClassifier(**common_kwargs),
        FoundryResolutionDrafter(**common_kwargs),
    )
