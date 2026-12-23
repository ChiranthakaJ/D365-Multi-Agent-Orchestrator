# Standard-library imports:
# - json: Parses structured JSON returned by the LLM endpoint.
# - logging: Structured Python logging for the audit tracer fallback.
# - uuid: Generates unique trace IDs linking orchestration steps together.
import json
import logging
import uuid

import httpx

# Immutable Pydantic v2 domain schemas.
from orchestrator.domain.schemas import (
    CasePriority,
    CaseRecord,
    ResolutionProposal,
    SLADecision,
    TriageResult,
)

logger = logging.getLogger("orchestrator.audit")


# ---------------------------------------------------------------------------
# 1. FOUNDRY TRIAGE CLASSIFIER (Implements TriageClassifier Port)
# ---------------------------------------------------------------------------
class FoundryTriageClassifier:
    """Calls an Azure AI Foundry / Azure OpenAI chat completions endpoint for triage."""

    def __init__(
        self,
        endpoint_url: str,
        api_key: str,
        model_deployment: str = "gpt-5-mini",
        timeout_seconds: float = 20.0,
    ) -> None:
        self._endpoint_url = endpoint_url.rstrip("/")
        self._api_key = api_key
        self._model = model_deployment
        self._timeout = timeout_seconds

    async def classify(self, case: CaseRecord) -> TriageResult:
        """Sends case details to the LLM and validates the JSON into `TriageResult`."""
        system_prompt = (
            "You are a Dynamics 365 support triage agent. Return STRICT JSON with keys: "
            "category (str), priority (low|normal|high|critical), confidence (float 0.0-1.0), "
            "and rationale (str)."
        )
        payload = {
            "model": self._model,
            "response_format": {"type": "json_object"},
            "messages": [
                {"role": "system", "content": system_prompt},
                {
                    "role": "user",
                    "content": (
                        f"Case ID: {case.case_id}\n"
                        f"Tier: {case.customer_tier}\n"
                        f"Title: {case.title}\n"
                        f"Description: {case.description}"
                    ),
                },
            ],
        }
        headers = {
            "api-key": self._api_key,
            "Content-Type": "application/json",
        }

        async with httpx.AsyncClient(timeout=self._timeout) as client:
            response = await client.post(
                f"{self._endpoint_url}/chat/completions",
                headers=headers,
                json=payload,
            )
        response.raise_for_status()

        raw_content = response.json()["choices"][0]["message"]["content"]
        parsed = json.loads(raw_content)

        # Pydantic v2 validates `priority` enum and `confidence` bounds [0.0, 1.0] fail-fast.
        return TriageResult(
            category=parsed["category"],
            priority=CasePriority(parsed["priority"].lower()),
            confidence=float(parsed["confidence"]),
            rationale=parsed["rationale"],
        )


# ---------------------------------------------------------------------------
# 2. FOUNDRY RESOLUTION DRAFTER (Implements ResolutionDrafter Port)
# ---------------------------------------------------------------------------
class FoundryResolutionDrafter:
    """Drafts a customer-facing response or escalation note via Azure AI Foundry."""

    def __init__(
        self,
        endpoint_url: str,
        api_key: str,
        model_deployment: str = "gpt-5-mini",
        timeout_seconds: float = 20.0,
    ) -> None:
        self._endpoint_url = endpoint_url.rstrip("/")
        self._api_key = api_key
        self._model = model_deployment
        self._timeout = timeout_seconds

    async def draft(
        self, case: CaseRecord, triage: TriageResult, sla: SLADecision
    ) -> ResolutionProposal:
        """Generates a structured `ResolutionProposal` tailored to the SLA decision."""
        system_prompt = (
            "You are a Dynamics 365 resolution specialist. Return STRICT JSON with keys: "
            "action_type (str), summary (str), and draft_response (str)."
        )
        payload = {
            "model": self._model,
            "response_format": {"type": "json_object"},
            "messages": [
                {"role": "system", "content": system_prompt},
                {
                    "role": "user",
                    "content": (
                        f"Title: {case.title}\n"
                        f"Description: {case.description}\n"
                        f"Priority: {triage.priority.value} ({triage.confidence:.2f})\n"
                        f"Requires Human Approval: {sla.requires_human_approval}\n"
                        f"SLA Rule: {sla.rule_triggered}"
                    ),
                },
            ],
        }
        headers = {
            "api-key": self._api_key,
            "Content-Type": "application/json",
        }

        async with httpx.AsyncClient(timeout=self._timeout) as client:
            response = await client.post(
                f"{self._endpoint_url}/chat/completions",
                headers=headers,
                json=payload,
            )
        response.raise_for_status()

        raw_content = response.json()["choices"][0]["message"]["content"]
        parsed = json.loads(raw_content)

        return ResolutionProposal(
            case_id=case.case_id,
            action_type=parsed["action_type"],
            summary=parsed["summary"],
            draft_response=parsed["draft_response"],
            approved=not sla.requires_human_approval,
        )


# ---------------------------------------------------------------------------
# 3. TEAMS / WEBHOOK APPROVAL NOTIFIER (Implements ApprovalNotifier Port)
# ---------------------------------------------------------------------------
class WebhookApprovalNotifier:
    """Dispatches human-in-the-loop (HITL) approval alerts to a Teams / Logic App webhook."""

    def __init__(self, webhook_url: str, timeout_seconds: float = 10.0) -> None:
        self._webhook_url = webhook_url
        self._timeout = timeout_seconds

    async def request_approval(
        self, case: CaseRecord, proposal: ResolutionProposal
    ) -> None:
        """Posts a structured JSON payload to the approval webhook."""
        payload = {
            "case_id": case.case_id,
            "title": case.title,
            "customer_tier": case.customer_tier,
            "action_type": proposal.action_type,
            "summary": proposal.summary,
            "draft_response": proposal.draft_response,
        }
        async with httpx.AsyncClient(timeout=self._timeout) as client:
            response = await client.post(self._webhook_url, json=payload)
        response.raise_for_status()


# ---------------------------------------------------------------------------
# 4. STRUCTURED AUDIT TRACER (Implements AuditTracer Port)
# ---------------------------------------------------------------------------
class StructuredAuditTracer:
    """Emits structured JSON audit logs (ready for Azure Monitor / OpenTelemetry pickup)."""

    def record_event(self, event_name: str, payload: dict[str, object]) -> str:
        """Logs the structured event and returns a generated trace ID."""
        trace_id = str(uuid.uuid4())
        logger.info(
            json.dumps(
                {
                    "trace_id": trace_id,
                    "event": event_name,
                    "payload": payload,
                }
            )
        )
        return trace_id
