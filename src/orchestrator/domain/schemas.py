# Standard-library imports:
# - datetime: Type annotation for UTC timestamps on CaseRecord objects.
# - Enum: Base class for creating strongly-typed enumerations (valid lifecycle states & priorities).
from datetime import datetime
from enum import Enum

# Pydantic v2 imports:
# - BaseModel: Core class for immutable, runtime-validated domain data structures.
# - ConfigDict: Used to enforce `frozen=True` (immutability) on every domain model.
# - Field: Adds declarative validation constraints (e.g., confidence between 0.0 and 1.0).
from pydantic import BaseModel, ConfigDict, Field


# ---------------------------------------------------------------------------
# 1. DOMAIN ENUMS (Strongly-Typed Constants)
# ---------------------------------------------------------------------------
class CasePriority(str, Enum):
    """Allowed priority levels for a triaged Dynamics 365 / Dataverse case."""

    LOW = "low"
    NORMAL = "normal"
    HIGH = "high"
    CRITICAL = "critical"


class CaseStatus(str, Enum):
    """Allowed lifecycle states for a Dynamics 365 / Dataverse case."""

    NEW = "new"
    TRIAGED = "triaged"
    PENDING_APPROVAL = "pending_approval"
    RESOLVED = "resolved"
    ESCALATED = "escalated"


# ---------------------------------------------------------------------------
# 2. IMMUTABLE DOMAIN MODELS (Pydantic v2 Value Objects)
# ---------------------------------------------------------------------------
class CaseRecord(BaseModel):
    """Immutable representation of a Dynamics 365 / Dataverse case entity."""

    # `frozen=True` makes instances read-only after creation (prevents accidental mutation).
    model_config = ConfigDict(frozen=True)

    case_id: str
    title: str
    description: str
    customer_tier: str = "standard"
    created_at: datetime
    status: CaseStatus = CaseStatus.NEW
    idempotency_key: str


class TriageResult(BaseModel):
    """Structured output returned by the Triage Agent (or InMemoryTriageClassifier)."""

    model_config = ConfigDict(frozen=True)

    category: str
    priority: CasePriority
    # `ge=0.0, le=1.0` enforces that confidence is always a valid probability score.
    confidence: float = Field(ge=0.0, le=1.0)
    rationale: str


class SLADecision(BaseModel):
    """Deterministic output returned by the SLA policy engine (zero LLM calls)."""

    model_config = ConfigDict(frozen=True)

    sla_breach_risk: bool
    target_response_minutes: int
    requires_human_approval: bool
    rule_triggered: str


class ResolutionProposal(BaseModel):
    """Drafted resolution note/action produced by the Resolution Agent."""

    model_config = ConfigDict(frozen=True)

    case_id: str
    action_type: str
    summary: str
    draft_response: str
    approved: bool = False


class OrchestrationOutcome(BaseModel):
    model_config = ConfigDict(frozen=True)

    case_id: str
    final_status: CaseStatus
    triage: TriageResult
    sla: SLADecision
    proposal: ResolutionProposal | None = None
    trace_id: str
