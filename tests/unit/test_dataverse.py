# tests/unit/test_dataverse.py
# Offline unit tests for the Dataverse persistence adapters (`dataverse.py`).
# Covers `InMemoryDataverse` idempotency, `DataverseClient` OData v4 mapping
# (via mocked `httpx.AsyncClient` calls), and `build_store_adapter` guards
# without touching a live Dynamics 365 / Dataverse environment.

# Enable postponed evaluation of annotations for clean Python 3.10+ typing
from __future__ import annotations

# Standard-library helpers for UTC timestamps and capturing mock payloads
from datetime import datetime, timezone
from typing import Any

# Async HTTP client (patched during tests) and pytest framework
import httpx
import pytest

# Modules under test: adapter classes, factory, Settings, and domain schemas
from orchestrator.adapters.dataverse import (
    DataverseClient,
    InMemoryDataverse,
    build_store_adapter,
)
from orchestrator.config import Settings
from orchestrator.domain.schemas import (
    CaseRecord,
    CaseStatus,
    ResolutionProposal,
)


# ---------------------------------------------------------------------------
# SHARED TEST FIXTURES
# ---------------------------------------------------------------------------
@pytest.fixture
def sample_case() -> CaseRecord:
    """Reusable immutable CaseRecord for store adapter tests."""
    return CaseRecord(
        case_id="00000000-0000-0000-0000-000000001001",
        title="Production API returning 503",
        description="Checkout service has been timing out for 15 minutes.",
        customer_tier="enterprise",
        created_at=datetime(2026, 12, 27, 8, 30, tzinfo=timezone.utc),
        status=CaseStatus.NEW,
        idempotency_key="CASE-1001:v1",
    )


@pytest.fixture
def sample_proposal(sample_case: CaseRecord) -> ResolutionProposal:
    """Reusable immutable ResolutionProposal for annotation note tests."""
    return ResolutionProposal(
        case_id=sample_case.case_id,
        action_type="escalate_on_call",
        summary="Page platform on-call immediately.",
        draft_response="Our engineering team is investigating the 503 outage.",
        approved=False,
    )


# ---------------------------------------------------------------------------
# 1. IN-MEMORY DATAVERSE TESTS
# ---------------------------------------------------------------------------
@pytest.mark.asyncio
async def test_in_memory_get_case_hit_and_miss(sample_case: CaseRecord) -> None:
    """Return the CaseRecord when present, or None when missing."""
    store = InMemoryDataverse(seed_cases=[sample_case])

    assert await store.get_case(sample_case.case_id) == sample_case
    assert await store.get_case("non-existent-id") is None


@pytest.mark.asyncio
async def test_in_memory_update_status_is_idempotent(
    sample_case: CaseRecord,
) -> None:
    """Re-running update_status with the same idempotency_key is a safe no-op."""
    store = InMemoryDataverse(seed_cases=[sample_case])

    # First transition: NEW -> TRIAGED
    await store.update_status(
        sample_case.case_id, CaseStatus.TRIAGED, idempotency_key="idem-001"
    )
    # Duplicate key with a different status must be ignored
    await store.update_status(
        sample_case.case_id, CaseStatus.RESOLVED, idempotency_key="idem-001"
    )

    updated = await store.get_case(sample_case.case_id)
    assert updated is not None
    assert updated.status == CaseStatus.TRIAGED

    # New idempotency key transitions the case normally
    await store.update_status(
        sample_case.case_id, CaseStatus.ESCALATED, idempotency_key="idem-002"
    )
    escalated = await store.get_case(sample_case.case_id)
    assert escalated is not None
    assert escalated.status == CaseStatus.ESCALATED


@pytest.mark.asyncio
async def test_in_memory_missing_case_raises_key_error(
    sample_proposal: ResolutionProposal,
) -> None:
    """Fail loudly with KeyError when mutating a non-existent case."""
    store = InMemoryDataverse()

    with pytest.raises(KeyError):
        await store.update_status(
            "missing-id", CaseStatus.TRIAGED, idempotency_key="idem-missing"
        )

    with pytest.raises(KeyError):
        await store.save_resolution_note("missing-id", sample_proposal)


@pytest.mark.asyncio
async def test_in_memory_save_resolution_note(
    sample_case: CaseRecord, sample_proposal: ResolutionProposal
) -> None:
    """Persist drafted ResolutionProposal notes keyed by case_id."""
    store = InMemoryDataverse(seed_cases=[sample_case])

    await store.save_resolution_note(sample_case.case_id, sample_proposal)

    notes = store._notes.get(sample_case.case_id, [])
    assert len(notes) == 1
    assert notes[0]["proposal"] == sample_proposal


# ---------------------------------------------------------------------------
# 2. LIVE DATAVERSE CLIENT ODATA MAPPING TESTS
# ---------------------------------------------------------------------------
@pytest.mark.asyncio
async def test_dataverse_client_get_case_maps_odata_row(
    monkeypatch: pytest.MonkeyPatch, sample_case: CaseRecord
) -> None:
    """Map an OData incident JSON payload onto an immutable CaseRecord."""
    captured: dict[str, Any] = {}

    async def fake_get(
        self: httpx.AsyncClient, url: str, **kwargs: Any
    ) -> httpx.Response:
        captured["url"] = url
        captured["headers"] = kwargs.get("headers", {})
        odata_row = {
            "incidentid": sample_case.case_id,
            "title": sample_case.title,
            "description": sample_case.description,
            "cr_customer_tier": "enterprise",
            "createdon": "2026-12-27T08:30:00Z",
            "modifiedon": "2026-12-27T08:35:00Z",
            "statuscode": 2,  # Mapped to CaseStatus.TRIAGED
        }
        return httpx.Response(
            status_code=200,
            json=odata_row,
            request=httpx.Request("GET", url),
        )

    monkeypatch.setattr(httpx.AsyncClient, "get", fake_get)

    client = DataverseClient(
        base_url="https://contoso.crm.dynamics.com/",
        access_token="mock-token",
    )
    record = await client.get_case(sample_case.case_id)

    assert record is not None
    assert record.case_id == sample_case.case_id
    assert record.status == CaseStatus.TRIAGED
    assert record.customer_tier == "enterprise"
    assert (
        captured["url"]
        == f"https://contoso.crm.dynamics.com/api/data/v9.2/incidents({sample_case.case_id})"
    )
    assert captured["headers"]["Authorization"] == "Bearer mock-token"


@pytest.mark.asyncio
async def test_dataverse_client_get_case_returns_none_on_404(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Treat a 404 response from Dataverse as a clean lookup miss (None)."""

    async def fake_get(
        self: httpx.AsyncClient, url: str, **kwargs: Any
    ) -> httpx.Response:
        _ = kwargs
        return httpx.Response(
            status_code=404,
            request=httpx.Request("GET", url),
        )

    monkeypatch.setattr(httpx.AsyncClient, "get", fake_get)

    client = DataverseClient(
        base_url="https://contoso.crm.dynamics.com",
        access_token="mock-token",
    )
    assert await client.get_case("00000000-0000-0000-0000-000000009999") is None


@pytest.mark.asyncio
async def test_dataverse_client_update_status_sends_patch_and_idempotency_header(
    monkeypatch: pytest.MonkeyPatch, sample_case: CaseRecord
) -> None:
    """Verify statuscode integer mapping and X-Idempotency-Key header on PATCH."""
    captured: dict[str, Any] = {}

    async def fake_patch(
        self: httpx.AsyncClient, url: str, **kwargs: Any
    ) -> httpx.Response:
        captured["url"] = url
        captured["headers"] = kwargs.get("headers", {})
        captured["json"] = kwargs.get("json", {})
        return httpx.Response(
            status_code=204,
            request=httpx.Request("PATCH", url),
        )

    monkeypatch.setattr(httpx.AsyncClient, "patch", fake_patch)

    client = DataverseClient(
        base_url="https://contoso.crm.dynamics.com",
        access_token="mock-token",
    )
    await client.update_status(
        sample_case.case_id,
        CaseStatus.PENDING_APPROVAL,
        idempotency_key="idem-patch-001",
    )

    assert captured["headers"]["X-Idempotency-Key"] == "idem-patch-001"
    assert captured["json"] == {"statuscode": 3}


@pytest.mark.asyncio
async def test_dataverse_client_save_resolution_note_binds_annotation(
    monkeypatch: pytest.MonkeyPatch,
    sample_case: CaseRecord,
    sample_proposal: ResolutionProposal,
) -> None:
    """Verify POST /annotations binds to the incident and formats proposal text."""
    captured: dict[str, Any] = {}

    async def fake_post(
        self: httpx.AsyncClient, url: str, **kwargs: Any
    ) -> httpx.Response:
        captured["url"] = url
        captured["json"] = kwargs.get("json", {})
        return httpx.Response(
            status_code=204,
            request=httpx.Request("POST", url),
        )

    monkeypatch.setattr(httpx.AsyncClient, "post", fake_post)

    client = DataverseClient(
        base_url="https://contoso.crm.dynamics.com",
        access_token="mock-token",
    )
    await client.save_resolution_note(sample_case.case_id, sample_proposal)

    assert (
        captured["url"]
        == "https://contoso.crm.dynamics.com/api/data/v9.2/annotations"
    )
    payload = captured["json"]
    assert payload["objectid_incident@odata.bind"] == f"/incidents({sample_case.case_id})"
    assert sample_proposal.action_type in payload["subject"]
    assert "Pending Approval" in payload["notetext"]
    assert sample_proposal.summary in payload["notetext"]
    assert sample_proposal.draft_response in payload["notetext"]


# ---------------------------------------------------------------------------
# 3. ADAPTER FACTORY TESTS
# ---------------------------------------------------------------------------
def test_build_store_adapter_returns_mock_by_default() -> None:
    """USE_MOCK_STORE=true returns an InMemoryDataverse instance."""
    settings = Settings(use_mock_store=True)
    adapter = build_store_adapter(settings)
    assert isinstance(adapter, InMemoryDataverse)


def test_build_store_adapter_fails_fast_without_live_credentials() -> None:
    """USE_MOCK_STORE=false raises ValueError when base_url or token is missing."""
    settings = Settings(use_mock_store=False)
    with pytest.raises(ValueError, match="USE_MOCK_STORE=false"):
        build_store_adapter(settings, base_url=None, access_token=None)
