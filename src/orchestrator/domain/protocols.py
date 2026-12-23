# Standard-library import for `Protocol`, which defines structural interfaces
# (Python's equivalent of C# / TypeScript interfaces). Any class that implements
# the exact method signatures declared here satisfies the Protocol automatically
# without needing to inherit from it explicitly.
# This is the foundation of Dependency Inversion (DIP) and Interface Segregation (ISP).
from typing import Protocol

# Imports our immutable Pydantic v2 domain schemas from `domain/schemas.py`.
# Notice there are ZERO external SDK imports here (no Dataverse, no Azure AI Foundry,
# no OpenTelemetry, no FastAPI)—keeping the core domain layer completely isolated.
# - CaseRecord: Immutable representation of a Dynamics 365 / Dataverse case.
# - CaseStatus: Enum of valid lifecycle states (NEW, TRIAGED, PENDING_APPROVAL, RESOLVED, ESCALATED).
# - ResolutionProposal: Immutable output drafted by the Resolution Agent.
# - SLADecision: Deterministic output produced by the SLA policy engine.
# - TriageResult: Classification output produced by the Triage Agent.
from orchestrator.domain.schemas import (
    CaseRecord,
    CaseStatus,
    ResolutionProposal,
    SLADecision,
    TriageResult,
)


# ---------------------------------------------------------------------------
# 1. CASE READER PORT (Interface Segregation Principle — Read Side)
# ---------------------------------------------------------------------------
# Separated from `CaseWriter` so components that only need to read case data
# (like a reporting endpoint or read-only agent) never receive write permissions.
class CaseReader(Protocol):
    """Contract for fetching Dynamics 365 / Dataverse case records."""

    # Asynchronous method signature: takes a `case_id` string and returns either
    # a populated `CaseRecord` object or `None` if the case does not exist.
    # The ellipsis (`...`) indicates an interface contract with no implementation body.
    async def get_case(self, case_id: str) -> CaseRecord | None: ...


# ---------------------------------------------------------------------------
# 2. CASE WRITER PORT (Interface Segregation Principle — Write Side)
# ---------------------------------------------------------------------------
# Holds only state-mutating operations against the backing case store.
# Implemented by both the real Dataverse Web API adapter and `InMemoryDataverse`.
class CaseWriter(Protocol):
    """Contract for persisting case status transitions and resolution notes."""

    # Asynchronous method signature for idempotent status updates.
    # Parameters:
    #   - case_id (str): Unique identifier of the case to update.
    #   - status (CaseStatus): Target lifecycle state enum value.
    #   - idempotency_key (str): Unique key preventing duplicate state writes on retry.
    async def update_status(
        self, case_id: str, status: CaseStatus, idempotency_key: str
    ) -> None: ...

    # Asynchronous method signature for attaching a drafted resolution note
    # (e.g., a Dataverse `annotation` record) to a case.
    async def save_resolution_note(
        self, case_id: str, proposal: ResolutionProposal
    ) -> None: ...


# ---------------------------------------------------------------------------
# 3. TRIAGE CLASSIFIER PORT (Probabilistic AI Layer Boundary)
# ---------------------------------------------------------------------------
# Abstracts the LLM-backed Triage Agent so the coordinator never couples to
# Azure AI Foundry, OpenAI, or any specific model SDK.
class TriageClassifier(Protocol):
    """Contract for classifying a case's category, priority, and confidence score."""

    # Asynchronous method signature taking a `CaseRecord` and returning a `TriageResult`.
    async def classify(self, case: CaseRecord) -> TriageResult: ...


# ---------------------------------------------------------------------------
# 4. SLA POLICY ENGINE PORT (Deterministic Rules Layer Boundary)
# ---------------------------------------------------------------------------
# Intentionally synchronous (`def`, not `async def`) because SLA evaluation is
# pure in-memory business logic with ZERO network or LLM calls.
class SLAPolicyEngine(Protocol):
    """Contract for deterministic SLA breach risk and human-approval evaluation."""

    # Synchronous method signature taking the case and triage result and returning
    # an immutable `SLADecision` object.
    def evaluate(self, case: CaseRecord, triage: TriageResult) -> SLADecision: ...


# ---------------------------------------------------------------------------
# 5. RESOLUTION DRAFTER PORT (Probabilistic AI Layer Boundary)
# ---------------------------------------------------------------------------
# Abstracts the Resolution Agent responsible for generating a customer-facing
# reply or escalation summary based on the case, triage result, and SLA decision.
class ResolutionDrafter(Protocol):
    """Contract for drafting a proposed resolution action and response text."""

    # Asynchronous method signature returning an immutable `ResolutionProposal` object.
    async def draft(
        self, case: CaseRecord, triage: TriageResult, sla: SLADecision
    ) -> ResolutionProposal: ...


# ---------------------------------------------------------------------------
# 6. APPROVAL NOTIFIER PORT (Human-in-the-Loop Boundary)
# ---------------------------------------------------------------------------
# Abstracts outbound notification channels (Microsoft Teams, Email, Webhook, etc.)
# so HITL routing stays decoupled from any messaging vendor.
class ApprovalNotifier(Protocol):
    """Contract for requesting human-in-the-loop (HITL) approval on a proposal."""

    # Asynchronous method signature dispatching the case and drafted proposal for review.
    async def request_approval(
        self, case: CaseRecord, proposal: ResolutionProposal
    ) -> None: ...


# ---------------------------------------------------------------------------
# 7. AUDIT TRACER PORT (Observability / Telemetry Boundary)
# ---------------------------------------------------------------------------
# Abstracts OpenTelemetry or structured audit logging. Declared synchronous so
# lightweight event emission does not add unnecessary async overhead to every step.
class AuditTracer(Protocol):
    """Contract for recording structured audit events and returning a trace ID."""

    # Synchronous method signature: accepts an event name and key-value payload dictionary,
    # and returns a `trace_id` string linking orchestration steps together.
    def record_event(self, event_name: str, payload: dict[str, object]) -> str: ...
