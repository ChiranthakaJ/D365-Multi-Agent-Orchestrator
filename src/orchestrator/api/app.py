# Standard-library imports:
# - datetime / timezone: Used to stamp newly submitted cases with UTC timestamps.
from datetime import datetime, timezone

# FastAPI imports:
# - Depends: Enables FastAPI's built-in Dependency Injection (DI) for routes.
# - FastAPI: Core ASGI web application framework.
# - HTTPException: Converts domain exceptions (like CaseNotFoundError) into clean HTTP status codes.
# - status: Readable HTTP status code constants (e.g., 200 OK, 404 Not Found).
from fastapi import Depends, FastAPI, HTTPException, status

# Pydantic v2 import for validating incoming HTTP request JSON bodies.
from pydantic import BaseModel, ConfigDict

# Imports the coordinator and its domain-specific exception from the `agents` layer.
# Notice this API layer does NOT contain any SLA logic, LLM prompts, or Dataverse queries.
from orchestrator.agents.coordinator import (
    CaseNotFoundError,
    CaseOrchestratorCoordinator,
)

from orchestrator.container import OrchestratorContainer, build_container


# Imports the deterministic SLA policy engine from the `domain` layer.
from orchestrator.domain.policies import DefaultSLAPolicyEngine

# Imports our immutable Pydantic v2 domain schemas.
from orchestrator.domain.schemas import (
    CaseRecord,
    CaseStatus,
    OrchestrationOutcome,
)

# Imports our in-memory adapters as the default local/demo composition root.
# In production, swap these in `get_coordinator()` with real Dataverse and Azure AI Foundry adapters.
# [OLD — REMOVED] Production API no longer imports test-folder mocks directly:
# from tests.in_memory.in_memory_dataverse import InMemoryDataverse
# from tests.in_memory.in_memory_llm import (
#     InMemoryApprovalNotifier,
#     InMemoryAuditTracer,
#     InMemoryResolutionDrafter,
#     InMemoryTriageClassifier,
# )


# ---------------------------------------------------------------------------
# 1. API REQUEST SCHEMA (Delivery Layer Boundary)
# ---------------------------------------------------------------------------
# Kept separate from `CaseRecord` so external HTTP callers only supply fields
# they own (e.g., title, description, tier) while the server controls `created_at`
# and initial `status`.
class CreateCaseRequest(BaseModel):
    """Inbound HTTP payload for submitting a new Dynamics 365 / Dataverse case."""

    model_config = ConfigDict(frozen=True)

    case_id: str
    title: str
    description: str
    customer_tier: str = "standard"


# ---------------------------------------------------------------------------
# 2. COMPOSITION ROOT & DEPENDENCY INJECTION (DIP)
# ---------------------------------------------------------------------------
# Module-level in-memory store so cases created via POST /cases can be retrieved
# and orchestrated via POST /cases/{case_id}/orchestrate during local testing.
#_default_dataverse = InMemoryDataverse() - No need anymore since we are using the container to build the adapters and inject them into the coordinator.

_container: OrchestratorContainer = build_container(
    sla_engine=DefaultSLAPolicyEngine(confidence_threshold=0.75),
)


# Factory function acting as FastAPI's Dependency Injection provider.
# Using `Depends(get_coordinator)` lets tests override the coordinator cleanly
# via `app.dependency_overrides[get_coordinator] = ...`.
def get_coordinator() -> CaseOrchestratorCoordinator:
    """Constructs and returns a wired CaseOrchestratorCoordinator instance."""
    return CaseOrchestratorCoordinator(
        case_reader=_container.case_reader,
        case_writer=_container.case_writer,
        triage_classifier=_container.triage_classifier,
        sla_policy=_container.sla_engine
        or DefaultSLAPolicyEngine(confidence_threshold=0.75),
        resolution_drafter=_container.resolution_drafter,
        approval_notifier=_container.approval_notifier,
        audit_tracer=_container.audit_tracer,
    )


# ---------------------------------------------------------------------------
# 3. FASTAPI APPLICATION INSTANCE
# ---------------------------------------------------------------------------
app = FastAPI(
    title="D365 Multi-Agent Orchestrator API",
    description=(
        "Hexagonal delivery layer exposing the idempotent Dynamics 365 / Dataverse "
        "multi-agent triage, deterministic SLA gating, and resolution workflow."
    ),
    version="0.1.0",
)


# ---------------------------------------------------------------------------
# 4. HEALTH CHECK ENDPOINT (Operations / Readiness Probe)
# ---------------------------------------------------------------------------
@app.get("/health", tags=["Operations"])
async def health_check() -> dict[str, str]:
    """Lightweight liveness/readiness endpoint for container and cloud probes."""
    return {"status": "ok", "service": "d365-multi-agent-orchestrator"}


# ---------------------------------------------------------------------------
# 5. SEED / SUBMIT A CASE (Local & Demo Convenience Endpoint)
# ---------------------------------------------------------------------------
@app.post(
    "/cases",
    response_model=CaseRecord,
    status_code=status.HTTP_201_CREATED,
    tags=["Cases"],
)
async def create_case(payload: CreateCaseRequest) -> CaseRecord:
    """Creates a new CaseRecord in the backing store and returns it."""
    case = CaseRecord(
        case_id=payload.case_id,
        title=payload.title,
        description=payload.description,
        customer_tier=payload.customer_tier,
        created_at=datetime.now(timezone.utc),
        status=CaseStatus.NEW,
        idempotency_key=f"idem-{payload.case_id}",
    )
     # Inserts the newly created frozen CaseRecord into the container's store
    # (InMemoryDataverse in Phase 1 mock mode).
    _container.case_reader._cases[case.case_id] = case  # type: ignore[attr-defined]
    return case


# ---------------------------------------------------------------------------
# 6. ORCHESTRATION ENDPOINT (Thin Controller Pattern)
# ---------------------------------------------------------------------------
@app.post(
    "/cases/{case_id}/orchestrate",
    response_model=OrchestrationOutcome,
    status_code=status.HTTP_200_OK,
    tags=["Orchestration"],
)
async def orchestrate_case(
    case_id: str,
    coordinator: CaseOrchestratorCoordinator = Depends(get_coordinator),
) -> OrchestrationOutcome:
    """
    Triggers the full idempotent triage-to-resolution loop for a single case.
    Translates domain exceptions cleanly into HTTP responses.
    """
    try:
        return await coordinator.run(case_id)
    except CaseNotFoundError as exc:
        # Translates our domain-specific `CaseNotFoundError` into HTTP 404 Not Found.
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(exc),
        ) from exc
