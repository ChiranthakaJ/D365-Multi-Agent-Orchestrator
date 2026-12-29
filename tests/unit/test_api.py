# FastAPI's synchronous TestClient wraps the ASGI app using httpx under the hood,
# allowing us to send real HTTP requests (GET/POST) to our endpoints in pytest
# without starting a live Uvicorn server.
from fastapi.testclient import TestClient

# Pytest import used for fixtures and test discovery.
import pytest

# Imports the coordinator from the `agents` layer so our dependency override
# returns a properly typed CaseOrchestratorCoordinator instance.
from orchestrator.agents.coordinator import CaseOrchestratorCoordinator

# Imports the FastAPI app instance, the DI provider (`get_coordinator`), and the
# module-level store from our delivery layer.
# from orchestrator.api.app import _default_dataverse, app, get_coordinator --> This line is commented out because we no longer need to import the in-memory dataverse directly, as we are now using the container to build the adapters and inject them into the coordinator.

from orchestrator.api.app import _container, app, get_coordinator # This line imports the container, app, and get_coordinator from the delivery layer by replacing above statement.

# Imports the deterministic SLA policy engine from the `domain` layer.
from orchestrator.domain.policies import DefaultSLAPolicyEngine

# Imports our immutable Pydantic v2 enums for readable assertions.
from orchestrator.domain.schemas import CaseStatus

# Imports our working in-memory adapters so HTTP contract tests never hit
# live Dynamics 365 / Dataverse or Azure AI Foundry endpoints.
from tests.in_memory.in_memory_dataverse import InMemoryDataverse
from tests.in_memory.in_memory_llm import (
    InMemoryApprovalNotifier,
    InMemoryAuditTracer,
    InMemoryResolutionDrafter,
    InMemoryTriageClassifier,
)


# ---------------------------------------------------------------------------
# TEST FIXTURE (Isolated Composition Root per HTTP Test)
# ---------------------------------------------------------------------------
# Yields a fresh TestClient wired to an isolated InMemoryDataverse instance
# via FastAPI's `dependency_overrides`. Cleaning up after `yield` guarantees
# zero state leaks between tests.
@pytest.fixture
def client() -> tuple[TestClient, InMemoryDataverse]:
    """Provides an isolated TestClient and its backing InMemoryDataverse store."""
    # Grab the in-memory store instance that lives inside _container
    store: InMemoryDataverse = _container.case_reader  # type: ignore[assignment]

    # Clear the store before each test runs so zero state leaks between tests.
    store._cases.clear()
    if hasattr(store, "_resolution_notes"):
        store._resolution_notes.clear()
    if hasattr(store, "_processed_keys"):
        store._processed_keys.clear()

    # Factory override that injects our clean in-memory adapters into the API layer.
    def _override_get_coordinator() -> CaseOrchestratorCoordinator:
        return CaseOrchestratorCoordinator(
            case_reader=store,
            case_writer=store,
            triage_classifier=InMemoryTriageClassifier(),
            sla_policy=DefaultSLAPolicyEngine(confidence_threshold=0.75),
            resolution_drafter=InMemoryResolutionDrafter(),
            approval_notifier=InMemoryApprovalNotifier(),
            audit_tracer=InMemoryAuditTracer(),
        )

    # Replaces the production/default DI provider for the duration of this test.
    app.dependency_overrides[get_coordinator] = _override_get_coordinator

    # Yields the TestClient alongside the store for assertions.
    yield TestClient(app), store

    # Teardown: Always remove dependency overrides so subsequent tests start clean.
    app.dependency_overrides.clear()


# ---------------------------------------------------------------------------
# 1. HEALTH CHECK ENDPOINT (Readiness / Liveness Probe)
# ---------------------------------------------------------------------------
def test_health_check_returns_ok(client: tuple[TestClient, InMemoryDataverse]) -> None:
    """GET /health should return 200 OK with service status payload."""
    test_client, _store = client

    response = test_client.get("/health")

    assert response.status_code == 200
    assert response.json() == {
        "status": "ok",
        "service": "d365-multi-agent-orchestrator",
    }


# ---------------------------------------------------------------------------
# 2. CASE CREATION: VALID PAYLOAD RETURNS 201 CREATED
# ---------------------------------------------------------------------------
def test_create_case_returns_201_and_persists(
    client: tuple[TestClient, InMemoryDataverse],
) -> None:
    """POST /cases should validate input, default status to NEW, and return 201."""
    test_client, store = client
    payload = {
        "case_id": "API-100",
        "title": "Update mailing address",
        "description": "Please update our mailing street address.",
        "customer_tier": "standard",
    }

    response = test_client.post("/cases", json=payload)

    assert response.status_code == 201
    body = response.json()
    assert body["case_id"] == "API-100"
    assert body["status"] == CaseStatus.NEW.value
    assert "API-100" in store._cases


# ---------------------------------------------------------------------------
# 3. REQUEST VALIDATION: MISSING REQUIRED FIELDS RETURNS 422
# ---------------------------------------------------------------------------
def test_create_case_missing_required_fields_returns_422(
    client: tuple[TestClient, InMemoryDataverse],
) -> None:
    """POST /cases without required fields should fail fast with HTTP 422."""
    test_client, _store = client

    response = test_client.post("/cases", json={"case_id": "API-BAD"})

    assert response.status_code == 422


# ---------------------------------------------------------------------------
# 4. END-TO-END HTTP ORCHESTRATION: VIP OUTAGE -> PENDING_APPROVAL
# ---------------------------------------------------------------------------
def test_orchestrate_vip_outage_returns_pending_approval(
    client: tuple[TestClient, InMemoryDataverse],
) -> None:
    """Creating and orchestrating a VIP outage should return 200 with PENDING_APPROVAL."""
    test_client, _store = client
    test_client.post(
        "/cases",
        json={
            "case_id": "API-200",
            "title": "Production outage",
            "description": "Dynamics 365 instance is completely down.",
            "customer_tier": "vip",
        },
    )

    response = test_client.post("/cases/API-200/orchestrate")

    assert response.status_code == 200
    body = response.json()
    assert body["case_id"] == "API-200"
    assert body["final_status"] == CaseStatus.PENDING_APPROVAL.value
    assert body["sla"]["requires_human_approval"] is True
    assert body["sla"]["rule_triggered"] == "vip_enterprise_critical_escalation"


# ---------------------------------------------------------------------------
# 5. IDEMPOTENCY OVER HTTP: SECOND CALL SKIPS DUPLICATE EXECUTION
# ---------------------------------------------------------------------------
def test_orchestrate_is_idempotent_over_http(
    client: tuple[TestClient, InMemoryDataverse],
) -> None:
    """Calling POST /orchestrate twice should skip duplicate work on the second call."""
    test_client, _store = client
    test_client.post(
        "/cases",
        json={
            "case_id": "API-300",
            "title": "Update mailing address",
            "description": "Please update our mailing street address.",
            "customer_tier": "standard",
        },
    )

    first = test_client.post("/cases/API-300/orchestrate")
    second = test_client.post("/cases/API-300/orchestrate")

    assert first.status_code == 200
    assert first.json()["final_status"] == CaseStatus.RESOLVED.value

    assert second.status_code == 200
    assert second.json()["final_status"] == CaseStatus.RESOLVED.value
    assert second.json()["sla"]["rule_triggered"] == "idempotency_skip"
    assert second.json()["proposal"] is None


# ---------------------------------------------------------------------------
# 6. ERROR TRANSLATION: MISSING CASE RETURNS HTTP 404 NOT FOUND
# ---------------------------------------------------------------------------
def test_orchestrate_missing_case_returns_404(
    client: tuple[TestClient, InMemoryDataverse],
) -> None:
    """Domain CaseNotFoundError must be translated to HTTP 404 Not Found."""
    test_client, _store = client

    response = test_client.post("/cases/DOES-NOT-EXIST/orchestrate")

    assert response.status_code == 404
    assert "DOES-NOT-EXIST" in response.json()["detail"]
