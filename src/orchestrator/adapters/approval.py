# src/orchestrator/adapters/approval.py
# Outbound HITL (Human-in-the-Loop) approval notification adapters.
# Implements the `ApprovalNotifier` Protocol defined in `domain/protocols.py`:
#   - Phase 1 (Local / Mock): `InMemoryApprovalNotifier` stores requests in memory.
#   - Phase 2 (Cloud / Live): `TeamsWebhookApprovalNotifier` POSTs structured JSON
#     to a Microsoft Teams or Power Automate HTTP webhook.
#   - Factory: `build_approval_notifier()` switches between them based on `Settings`.

# Enable postponed evaluation of type annotations for clean Python 3.10+ typing
from __future__ import annotations

# Async HTTP client used by the Phase 2 webhook adapter
import httpx

# Single source of truth for validated runtime configuration
from orchestrator.config import Settings

# Structural Protocol port so the factory return type stays decoupled from adapters
from orchestrator.domain.protocols import ApprovalNotifier

# Immutable Pydantic v2 domain models passed into `request_approval()`
from orchestrator.domain.schemas import CaseRecord, ResolutionProposal


# ---------------------------------------------------------------------------
# 1. PHASE 1 ADAPTER: IN-MEMORY APPROVAL NOTIFIER
# ---------------------------------------------------------------------------
class InMemoryApprovalNotifier:
    """Phase 1 local stub capturing HITL approval requests in memory."""

    def __init__(self) -> None:
        # Stores every (case, proposal) pair sent for approval so tests can inspect them
        self.requests: list[tuple[CaseRecord, ResolutionProposal]] = []

    async def request_approval(
        self, case: CaseRecord, proposal: ResolutionProposal
    ) -> None:
        # Append the request tuple in memory with zero external network I/O
        self.requests.append((case, proposal))


# ---------------------------------------------------------------------------
# 2. PHASE 2 ADAPTER: TEAMS / POWER AUTOMATE WEBHOOK NOTIFIER
# ---------------------------------------------------------------------------
class TeamsWebhookApprovalNotifier:
    """Phase 2 adapter dispatching HITL approval cards to a Teams / Power Automate webhook."""

    def __init__(
        self,
        webhook_url: str,
        *,
        timeout_seconds: float = 15.0,
        client: httpx.AsyncClient | None = None,
    ) -> None:
        # Fail fast if the configured webhook URL is empty or not HTTP(S)
        if not webhook_url or not webhook_url.startswith(("http://", "https://")):
            raise ValueError("TEAMS_APPROVAL_WEBHOOK_URL must be a valid HTTP(S) URL.")
        self._webhook_url = webhook_url
        self._timeout_seconds = timeout_seconds
        # Optional injected client (used by unit tests with httpx.MockTransport)
        self._client = client

    async def request_approval(
        self, case: CaseRecord, proposal: ResolutionProposal
    ) -> None:
        # Build the structured JSON payload sent to Teams / Power Automate
        payload = {
            "case_id": case.case_id,
            "customer_tier": case.customer_tier,
            "title": case.title,
            "action_type": proposal.action_type,
            "summary": proposal.summary,
            "draft_response": proposal.draft_response,
        }

        # Reuse the injected client when provided (keeps offline tests isolated)
        if self._client is not None:
            response = await self._client.post(
                self._webhook_url, json=payload, timeout=self._timeout_seconds
            )
            response.raise_for_status()
            return

        # Otherwise open a short-lived AsyncClient for the outbound webhook POST
        async with httpx.AsyncClient(timeout=self._timeout_seconds) as client:
            response = await client.post(self._webhook_url, json=payload)
            response.raise_for_status()


# ---------------------------------------------------------------------------
# 3. COMPOSITION ROOT FACTORY
# ---------------------------------------------------------------------------
def build_approval_notifier(settings: Settings) -> ApprovalNotifier:
    """Factory switching between Phase 1 in-memory stub and Phase 2 Teams webhook."""
    # Keep Phase 1 deterministic local mode when USE_MOCK_APPROVAL=true
    if settings.use_mock_approval:
        return InMemoryApprovalNotifier()

    # Fail fast in live mode if the webhook URL SecretStr was not provided
    if not settings.teams_approval_webhook_url:
        raise ValueError(
            "USE_MOCK_APPROVAL=false requires TEAMS_APPROVAL_WEBHOOK_URL to be set."
        )

    # Unwrap SecretStr only at the adapter construction boundary
    return TeamsWebhookApprovalNotifier(
        webhook_url=settings.teams_approval_webhook_url.get_secret_value(),
        timeout_seconds=settings.agent_timeout_seconds,
    )
