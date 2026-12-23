# Standard-library imports for constructing UTC timestamps on test CaseRecord objects.
from datetime import datetime, timezone

# Pytest is our test runner; `@pytest.mark.asyncio` enables testing `async def` methods
# such as `coordinator.run(case_id)`.
import pytest

# Imports the coordinator and its domain-specific exception from the `agents` layer.
from orchestrator.agents.coordinator import (
    CaseNotFoundError,
    CaseOrchestratorCoordinator,
)

# Imports the deterministic SLA policy engine from the `domain` layer.
from orchestrator.domain.policies import DefaultSLAPolicyEngine

# Imports our immutable Pydantic v2 domain schemas.
from orchestrator.domain.schemas import (
    CasePriority,
    CaseRecord,
    CaseStatus,
    TriageResult,
)

# Imports our working in-memory adapters (substitutes for Dataverse, Azure AI Foundry,
# Teams/Webhook notifications, and OpenTelemetry).
from tests.in_memory.in_memory_dataverse import InMemoryDataverse
from tests.in_memory.in_memory_llm import (
    InMemoryApprovalNotifier,
    InMemoryAuditTracer,
    InMemoryResolutionDrafter,
    InMemoryTriageClassifier,
)


# ---------------------------------------------------------------------------
# TEST HELPER FACTORY (DRY Principle)
# ---------------------------------------------------------------------------
# Centralizes wiring of the coordinator with in-memory adapters so each test
# stays short, readable, and focused on a single behavior/scenario.
def _build_coordinator(
    seed_cases: list[CaseRecord],
    preset_triage: dict[str, TriageResult] | None = None,
) -> tuple[
    CaseOrchestratorCoordinator,
    InMemoryDataverse,
    InMemoryTriageClassifier,
    InMemoryApprovalNotifier,
    InMemoryAuditTracer,
]:
    """Builds a CaseOrchestratorCoordinator wired entirely to in-memory adapters."""
    dataverse = InMemoryDataverse(seed_cases=seed_cases)
    classifier = InMemoryTriageClassifier(preset_results=preset_triage)
    sla_policy = DefaultSLAPolicyEngine(confidence_threshold=0.75)
    drafter = InMemoryResolutionDrafter()
    notifier = InMemoryApprovalNotifier()
    tracer = InMemoryAuditTracer()

    coordinator = CaseOrchestratorCoordinator(
        case_reader=dataverse,
        case_writer=dataverse,
        triage_classifier=classifier,
        sla_policy=sla_policy,
        resolution_drafter=drafter,
        approval_notifier=notifier,
        audit_tracer=tracer,
    )
    return coordinator, dataverse, classifier, notifier, tracer


# Helper function to create realistic CaseRecord objects with minimal boilerplate.
def _make_case(
    case_id: str,
    title: str,
    description: str,
    customer_tier: str = "standard",
    status: CaseStatus = CaseStatus.NEW,
) -> CaseRecord:
    """Creates a frozen CaseRecord instance for unit tests."""
    return CaseRecord(
        case_id=case_id,
        title=title,
        description=description,
        customer_tier=customer_tier,
        created_at=datetime(2026, 12, 21, 10, 0, tzinfo=timezone.utc),
        status=status,
        idempotency_key=f"idem-{case_id}",
    )


# ---------------------------------------------------------------------------
# 1. HAPPY PATH: STANDARD CASE AUTO-RESOLVES (No HITL Approval Needed)
# ---------------------------------------------------------------------------
@pytest.mark.asyncio
async def test_standard_normal_case_auto_resolves() -> None:
    """High-confidence NORMAL standard case should resolve without human approval."""
    case = _make_case(
        case_id="CASE-100",
        title="Update mailing address",
        description="Please update our mailing street address.",
        customer_tier="standard",
    )
    coordinator, dataverse, _classifier, notifier, tracer = _build_coordinator([case])

    outcome = await coordinator.run(case.case_id)

    assert outcome.final_status == CaseStatus.RESOLVED
    assert outcome.sla.requires_human_approval is False
    assert outcome.sla.rule_triggered == "default_standard_sla"
    assert outcome.proposal is not None
    assert outcome.proposal.action_type == "auto_reply"

    # Verify persistence and side effects inside in-memory adapters.
    assert dataverse.cases[case.case_id].status == CaseStatus.RESOLVED
    assert len(dataverse.resolution_notes[case.case_id]) == 1
    assert len(notifier.sent_requests) == 0
    assert any(e["event_name"] == "orchestration_completed" for e in tracer.events)


# ---------------------------------------------------------------------------
# 2. ESCALATION PATH: VIP CRITICAL OUTAGE REQUIRES HITL APPROVAL
# ---------------------------------------------------------------------------
@pytest.mark.asyncio
async def test_vip_critical_case_routes_to_pending_approval() -> None:
    """VIP customer outage should trigger 15-min SLA risk and human approval."""
    case = _make_case(
        case_id="CASE-200",
        title="Production outage",
        description="Entire Dynamics 365 instance is down.",
        customer_tier="vip",
    )
    coordinator, dataverse, _classifier, notifier, _tracer = _build_coordinator([case])

    outcome = await coordinator.run(case.case_id)

    assert outcome.final_status == CaseStatus.PENDING_APPROVAL
    assert outcome.sla.sla_breach_risk is True
    assert outcome.sla.target_response_minutes == 15
    assert outcome.sla.rule_triggered == "vip_enterprise_critical_escalation"
    assert outcome.proposal is not None
    assert outcome.proposal.action_type == "escalate_for_approval"

    # Verify approval notification was sent and Dataverse status updated.
    assert dataverse.cases[case.case_id].status == CaseStatus.PENDING_APPROVAL
    assert len(notifier.sent_requests) == 1
    assert notifier.sent_requests[0][0] == case.case_id


# ---------------------------------------------------------------------------
# 3. ADLC SAFETY GUARDRAIL: LOW-CONFIDENCE TRIAGE FORCES HUMAN REVIEW
# ---------------------------------------------------------------------------
@pytest.mark.asyncio
async def test_low_confidence_triage_triggers_human_approval_guardrail() -> None:
    """Confidence below 0.75 must force PENDING_APPROVAL even for standard tier."""
    case = _make_case(
        case_id="CASE-300",
        title="Ambiguous request",
        description="Something feels off in the portal.",
        customer_tier="standard",
    )
    low_confidence = TriageResult(
        category="unknown",
        priority=CasePriority.LOW,
        confidence=0.42,
        rationale="Model is uncertain about intent.",
    )
    coordinator, dataverse, _classifier, notifier, _tracer = _build_coordinator(
        seed_cases=[case],
        preset_triage={case.case_id: low_confidence},
    )

    outcome = await coordinator.run(case.case_id)

    assert outcome.final_status == CaseStatus.PENDING_APPROVAL
    assert outcome.sla.rule_triggered == "low_triage_confidence_guardrail"
    assert dataverse.cases[case.case_id].status == CaseStatus.PENDING_APPROVAL
    assert len(notifier.sent_requests) == 1


# ---------------------------------------------------------------------------
# 4. IDEMPOTENCY GUARD: ALREADY-PROCESSED CASE SKIPS DUPLICATE EXECUTION
# ---------------------------------------------------------------------------
@pytest.mark.asyncio
async def test_already_resolved_case_is_skipped_idempotently() -> None:
    """Re-running an already RESOLVED case should skip LLM and notification calls."""
    case = _make_case(
        case_id="CASE-400",
        title="Closed inquiry",
        description="Already handled.",
        status=CaseStatus.RESOLVED,
    )
    coordinator, dataverse, _classifier, notifier, tracer = _build_coordinator([case])

    outcome = await coordinator.run(case.case_id)

    assert outcome.final_status == CaseStatus.RESOLVED
    assert outcome.proposal is None
    assert outcome.sla.rule_triggered == "idempotency_skip"
    assert len(notifier.sent_requests) == 0
    assert case.case_id not in dataverse.resolution_notes
    assert any(
        e["event_name"] == "orchestration_skipped_idempotent" for e in tracer.events
    )


# ---------------------------------------------------------------------------
# 5. FAIL FAST: MISSING CASE RAISES DOMAIN EXCEPTION
# ---------------------------------------------------------------------------
@pytest.mark.asyncio
async def test_missing_case_raises_case_not_found_error() -> None:
    """Coordinator must fail fast with CaseNotFoundError when case_id is missing."""
    coordinator, _dataverse, _classifier, _notifier, _tracer = _build_coordinator([])

    with pytest.raises(CaseNotFoundError):
        await coordinator.run("CASE-DOES-NOT-EXIST")


# ---------------------------------------------------------------------------
# 6. FAILURE-MODE TEST (ADLC): SIMULATED DATAVERSE WRITE OUTAGE
# ---------------------------------------------------------------------------
@pytest.mark.asyncio
async def test_dataverse_write_failure_surfaces_runtime_error() -> None:
    """Simulated Dataverse outage should propagate a RuntimeError cleanly."""
    case = _make_case(
        case_id="CASE-500",
        title="Standard question",
        description="Need documentation link.",
    )
    coordinator, dataverse, _classifier, _notifier, _tracer = _build_coordinator([case])
    dataverse.fail_on_write = True

    with pytest.raises(RuntimeError, match="Simulated Dataverse"):
        await coordinator.run(case.case_id)
