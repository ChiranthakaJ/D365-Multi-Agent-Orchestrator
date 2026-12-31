# tests/unit/test_approval.py
# Offline unit test suite for the HITL ApprovalNotifier adapters.
# Covers both Phase 1 (InMemoryApprovalNotifier) and Phase 2 (TeamsWebhookApprovalNotifier)
# plus the composition-root factory toggles in `build_approval_notifier()`.
# Uses `httpx.MockTransport` so zero live HTTP calls or Teams webhooks are required.

# Enable postponed evaluation of type annotations for clean Python typing
from __future__ import annotations

from datetime import datetime, timezone

# Standard-library JSON module used to decode and assert outgoing webhook request bodies
import json

# HTTP client library used to intercept outbound POST calls via MockTransport
import httpx

# Test runner and async marker / exception assertion helpers
import pytest

# SecretStr matches the masked field type declared on Settings.teams_approval_webhook_url
from pydantic import SecretStr

# Concrete adapters and factory function under test
from orchestrator.adapters.approval import (
    InMemoryApprovalNotifier,
    TeamsWebhookApprovalNotifier,
    build_approval_notifier,
)

# Runtime settings schema used to exercise Phase 1 mock vs. Phase 2 live toggles
from orchestrator.config import Settings

# Immutable Pydantic v2 domain models passed into `request_approval()`
from orchestrator.domain.schemas import CaseRecord, ResolutionProposal


# ---------------------------------------------------------------------------
# TEST FIXTURES / HELPERS (Immutable Domain Objects)
# ---------------------------------------------------------------------------
def _sample_case() -> CaseRecord:
    """Build a reusable enterprise outage CaseRecord matching the LIVE-001 scenario."""
    return CaseRecord(
        case_id="LIVE-001",
        title="Checkout API returning 502 Bad Gateway",
        description="All enterprise customers in EU affected.",
        customer_tier="enterprise",
        created_at=datetime.now(timezone.utc),
        idempotency_key="idem-LIVE-001",
    )


def _sample_proposal() -> ResolutionProposal:
    """Build a reusable ResolutionProposal representing an SRE escalation draft."""
    return ResolutionProposal(
        case_id="LIVE-001",
        action_type="escalate_to_payments_SRE_on_call",
        summary="Critical enterprise outage requiring immediate approval.",
        draft_response="We have escalated this issue to our SRE on-call team.",
    )


# ---------------------------------------------------------------------------
# 1. PHASE 1: IN-MEMORY STUB VERIFICATION
# ---------------------------------------------------------------------------
@pytest.mark.asyncio
async def test_in_memory_approval_notifier_records_request() -> None:
    """Verify InMemoryApprovalNotifier captures (case, proposal) pairs without I/O."""
    # Instantiate the local Phase 1 stub adapter
    notifier = InMemoryApprovalNotifier()
    # Create deterministic domain inputs for the approval call
    case = _sample_case()
    proposal = _sample_proposal()

    # Dispatch the approval request asynchronously against the in-memory list
    await notifier.request_approval(case, proposal)

    # Confirm exactly one approval tuple was stored and matches our inputs
    assert len(notifier.requests) == 1
    assert notifier.requests[0] == (case, proposal)


# ---------------------------------------------------------------------------
# 2. PHASE 2: TEAMS / POWER AUTOMATE WEBHOOK VERIFICATION (OFFLINE)
# ---------------------------------------------------------------------------
@pytest.mark.asyncio
async def test_teams_webhook_notifier_posts_expected_payload() -> None:
    """Verify TeamsWebhookApprovalNotifier sends the expected JSON payload over HTTP POST."""
    # Capture outgoing httpx.Request objects so we can inspect URL and body offline
    captured: list[httpx.Request] = []

    # Mock transport handler simulating a 202 Accepted response from Power Automate / Teams
    def handler(request: httpx.Request) -> httpx.Response:
        # Store the intercepted request for assertions after the call completes
        captured.append(request)
        # Return a realistic async-webhook acceptance response
        return httpx.Response(202, json={"status": "accepted"})

    # Wrap the handler in MockTransport so no real network socket is opened
    transport = httpx.MockTransport(handler)
    # Inject the mock-backed AsyncClient directly into the adapter constructor
    async with httpx.AsyncClient(transport=transport) as client:
        notifier = TeamsWebhookApprovalNotifier(
            webhook_url="https://example.com/webhook/approvals",
            client=client,
        )
        # Trigger the outbound HITL notification against the intercepted client
        await notifier.request_approval(_sample_case(), _sample_proposal())

    # Confirm a single HTTP POST reached the exact configured webhook endpoint
    assert len(captured) == 1
    assert str(captured[0].url) == "https://example.com/webhook/approvals"
    # Decode raw UTF-8 request bytes back into a Python dict for field-level checks
    body = json.loads(captured[0].content.decode("utf-8"))
    # Verify key domain fields were serialized cleanly into the webhook payload
    assert body["case_id"] == "LIVE-001"
    assert body["customer_tier"] == "enterprise"
    assert body["action_type"] == "escalate_to_payments_SRE_on_call"


def test_teams_webhook_notifier_rejects_invalid_url() -> None:
    """Fail fast when a non-HTTP(S) webhook URL is supplied to the adapter."""
    # Ensure invalid schemes (e.g., ftp://) raise a clear ValueError at construction time
    with pytest.raises(ValueError, match="HTTP\\(S\\) URL"):
        TeamsWebhookApprovalNotifier(webhook_url="ftp://invalid.local/hook")


# ---------------------------------------------------------------------------
# 3. COMPOSITION ROOT FACTORY TOGGLES (build_approval_notifier)
# ---------------------------------------------------------------------------
def test_build_approval_notifier_returns_mock_by_default() -> None:
    """Confirm USE_MOCK_APPROVAL=true returns the Phase 1 in-memory stub."""
    # Explicitly pass mock mode so test is independent of any local .env values
    settings = Settings(use_mock_approval=True)
    # Ask the factory to resolve the concrete ApprovalNotifier port
    notifier = build_approval_notifier(settings)
    # Verify the factory returned the in-memory stub
    assert isinstance(notifier, InMemoryApprovalNotifier)


def test_build_approval_notifier_fails_fast_without_webhook_url() -> None:
    """Ensure live mode refuses to start if TEAMS_APPROVAL_WEBHOOK_URL is missing."""
    # Configure live mode without providing the required webhook SecretStr
    settings = Settings(use_mock_approval=False, teams_approval_webhook_url=None)
    # Verify startup fails immediately with an actionable configuration error
    with pytest.raises(ValueError, match="TEAMS_APPROVAL_WEBHOOK_URL"):
        build_approval_notifier(settings)


def test_build_approval_notifier_wires_live_webhook() -> None:
    """Confirm USE_MOCK_APPROVAL=false with a valid URL wires TeamsWebhookApprovalNotifier."""
    # Supply a SecretStr-wrapped HTTPS webhook URL matching Settings validation
    settings = Settings(
        use_mock_approval=False,
        teams_approval_webhook_url=SecretStr("https://example.com/webhook/live"),
    )
    # Resolve the adapter through the factory
    notifier = build_approval_notifier(settings)
    # Verify the live webhook adapter was constructed
    assert isinstance(notifier, TeamsWebhookApprovalNotifier)
