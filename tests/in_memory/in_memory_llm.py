# Standard-library import used to generate unique, deterministic-format trace IDs
# for the in-memory AuditTracer without needing an external OpenTelemetry backend.
from uuid import uuid4

# Imports our immutable Pydantic v2 domain schemas from `domain/schemas.py`.
# - CasePriority: Enum of allowed priority levels (LOW, NORMAL, HIGH, CRITICAL).
# - CaseRecord: Immutable Dynamics 365 / Dataverse case entity.
# - ResolutionProposal: Immutable resolution note/action drafted by the Resolution Agent.
# - SLADecision: Deterministic output from the SLA policy engine.
# - TriageResult: Classification output from the Triage Agent.
from orchestrator.domain.schemas import (
    CasePriority,
    CaseRecord,
    ResolutionProposal,
    SLADecision,
    TriageResult,
)


# ---------------------------------------------------------------------------
# 1. IN-MEMORY TRIAGE CLASSIFIER (Satisfies `TriageClassifier` Protocol)
# ---------------------------------------------------------------------------
class InMemoryTriageClassifier:
    """
    Deterministic stand-in for the Azure AI Foundry Triage Agent.
    Uses simple keyword rules or an injected override map so unit tests and
    ADLC evals run instantaneously with zero token spend.
    """

    # Constructor method: Allows tests to pre-configure exact TriageResult objects
    # for specific `case_id` values, or fall back to keyword-based classification.
    def __init__(
        self,
        preset_results: dict[str, TriageResult] | None = None,
    ) -> None:
        # Dictionary mapping `case_id` -> preset TriageResult object.
        self._preset_results: dict[str, TriageResult] = preset_results or {}

        # Optional failure-injection flag for ADLC failure-mode testing.
        self.fail_on_classify: bool = False

    # Method satisfying `TriageClassifier.classify` (`async` to match the real LLM adapter).
    async def classify(self, case: CaseRecord) -> TriageResult:
        """Returns a deterministic TriageResult without calling a live LLM."""
        if self.fail_on_classify:
            raise RuntimeError("Simulated Azure AI Foundry triage timeout.")

        # If a test registered an explicit preset for this case_id, return it directly.
        if case.case_id in self._preset_results:
            return self._preset_results[case.case_id]

        # Otherwise, inspect lowercase title/description text for simple deterministic routing.
        combined_text = f"{case.title} {case.description}".lower()

        if "outage" in combined_text or "down" in combined_text:
            return TriageResult(
                category="service_outage",
                priority=CasePriority.CRITICAL,
                confidence=0.95,
                rationale="Detected outage keyword in in-memory classifier.",
            )

        if "billing" in combined_text or "invoice" in combined_text:
            return TriageResult(
                category="billing",
                priority=CasePriority.HIGH,
                confidence=0.88,
                rationale="Detected billing keyword in in-memory classifier.",
            )

        # Default fallback for standard inquiries.
        return TriageResult(
            category="general_inquiry",
            priority=CasePriority.NORMAL,
            confidence=0.90,
            rationale="Default classification from in-memory classifier.",
        )


# ---------------------------------------------------------------------------
# 2. IN-MEMORY RESOLUTION DRAFTER (Satisfies `ResolutionDrafter` Protocol)
# ---------------------------------------------------------------------------
class InMemoryResolutionDrafter:
    """
    Deterministic stand-in for the Azure AI Foundry Resolution Agent.
    Drafts a predictable ResolutionProposal based on the case, triage, and SLA decision.
    """

    # Method satisfying `ResolutionDrafter.draft`.
    async def draft(
        self, case: CaseRecord, triage: TriageResult, sla: SLADecision
    ) -> ResolutionProposal:
        """Builds a predictable ResolutionProposal object for test assertions."""
        # Chooses action type based on whether human-in-the-loop approval is required.
        action_type = (
            "escalate_for_approval" if sla.requires_human_approval else "auto_reply"
        )

        # Returns an immutable ResolutionProposal Pydantic v2 object.
        return ResolutionProposal(
            case_id=case.case_id,
            action_type=action_type,
            summary=f"[{triage.category}] {sla.rule_triggered} (SLA: {sla.target_response_minutes}m)",
            draft_response=(
                f"Hello, we have triaged case '{case.title}' as {triage.priority.value} "
                f"priority under category '{triage.category}'."
            ),
            approved=not sla.requires_human_approval,
        )


# ---------------------------------------------------------------------------
# 3. IN-MEMORY APPROVAL NOTIFIER (Satisfies `ApprovalNotifier` Protocol)
# ---------------------------------------------------------------------------
class InMemoryApprovalNotifier:
    """
    Captures human-in-the-loop (HITL) approval requests in memory instead of
    sending real Microsoft Teams messages, emails, or webhooks.
    """

    def __init__(self) -> None:
        # Internal list recording every (case_id, ResolutionProposal) tuple sent for approval.
        self._sent_requests: list[tuple[str, ResolutionProposal]] = []

    # Read-only `@property` returning a copy so tests can assert without mutating internal state.
    @property
    def sent_requests(self) -> list[tuple[str, ResolutionProposal]]:
        """Returns a copy of all captured HITL approval requests."""
        return list(self._sent_requests)

    # Method satisfying `ApprovalNotifier.request_approval`.
    async def request_approval(
        self, case: CaseRecord, proposal: ResolutionProposal
    ) -> None:
        """Appends the approval request to memory for test verification."""
        self._sent_requests.append((case.case_id, proposal))


# ---------------------------------------------------------------------------
# 4. IN-MEMORY AUDIT TRACER (Satisfies `AuditTracer` Protocol)
# ---------------------------------------------------------------------------
class InMemoryAuditTracer:
    """
    Lightweight stand-in for OpenTelemetry / structured audit logging.
    Records emitted event names and payloads in memory for assertion in pytest.
    """

    def __init__(self) -> None:
        # List of structured event dictionaries captured during orchestration.
        self._events: list[dict[str, object]] = []

    # Read-only `@property` exposing captured telemetry events safely.
    @property
    def events(self) -> list[dict[str, object]]:
        """Returns a copy of all recorded audit events."""
        return list(self._events)

    # Method satisfying `AuditTracer.record_event`.
    def record_event(self, event_name: str, payload: dict[str, object]) -> str:
        """Stores the event in memory and returns a synthetic trace_id string."""
        trace_id = f"trace-{uuid4().hex[:12]}"
        self._events.append(
            {
                "trace_id": trace_id,
                "event_name": event_name,
                "payload": payload,
            }
        )
        return trace_id
