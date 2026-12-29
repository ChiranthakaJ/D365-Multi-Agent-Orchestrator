# src/orchestrator/adapters/dataverse.py
# Persistence adapter layer for D365-Multi-Agent-Orchestrator.
# Both `InMemoryDataverse` (Phase 1) and `DataverseClient` (Phase 2) satisfy
# the `CaseReader` and `CaseWriter` structural Protocols defined in
# `domain/protocols.py` without needing to inherit from them explicitly.

# Enable postponed evaluation of annotations for clean Python 3.10+ typing
from __future__ import annotations

# Standard-library helpers for UTC timestamps and structured typing
from datetime import datetime, timezone
from typing import Any

# Async HTTP client for non-blocking OData v4 calls to the live Dataverse Web API
import httpx

# Pull validated runtime settings from our single source of truth
from orchestrator.config import Settings

# Import immutable domain models from `domain/schemas.py` — no SDK leakage
from orchestrator.domain.schemas import (
    CaseRecord,
    CaseStatus,
    ResolutionProposal,
)

# ---------------------------------------------------------------------------
# DATAVERSE STATUSCODE MAPPING (OData Integer <-> CaseStatus Enum)
# ---------------------------------------------------------------------------
# Adjust these integers to match the actual `statuscode` option set values
# configured on the `incident` table in your target D365 environment.
_STATUS_TO_DATAVERSE_CODE: dict[CaseStatus, int] = {
    CaseStatus.NEW: 1,               # Active / New
    CaseStatus.TRIAGED: 2,           # In Progress / Triaged
    CaseStatus.PENDING_APPROVAL: 3,  # On Hold / Waiting for HITL approval
    CaseStatus.RESOLVED: 5,          # Problem Solved
    CaseStatus.ESCALATED: 1000,      # Custom / Escalated
}

_DATAVERSE_CODE_TO_STATUS: dict[int, CaseStatus] = {
    code: status for status, code in _STATUS_TO_DATAVERSE_CODE.items()
}


# ---------------------------------------------------------------------------
# 1. PHASE 1: IN-MEMORY ADAPTER (USE_MOCK_STORE=true)
# ---------------------------------------------------------------------------
class InMemoryDataverse:
    """Deterministic in-memory store satisfying CaseReader and CaseWriter."""

    def __init__(self, seed_cases: list[CaseRecord] | None = None) -> None:
        # Store immutable CaseRecord instances keyed by case_id
        self._cases: dict[str, CaseRecord] = {
            case.case_id: case for case in (seed_cases or [])
        }
        # Track processed idempotency keys so retried writes become safe no-ops
        self._processed_keys: set[str] = set()
        # Store drafted resolution notes per case_id (mirrors Dataverse annotations)
        self._notes: dict[str, list[dict[str, Any]]] = {}

    async def get_case(self, case_id: str) -> CaseRecord | None:
        """Fetch a CaseRecord by ID, or None if it does not exist."""
        return self._cases.get(case_id)

    async def update_status(
        self, case_id: str, status: CaseStatus, idempotency_key: str
    ) -> None:
        """Idempotently transition a case to a new CaseStatus."""
        # Skip duplicate writes if this idempotency key was already applied
        if idempotency_key in self._processed_keys:
            return

        # Fail loudly if the caller attempts to update a non-existent case
        existing = self._cases.get(case_id)
        if existing is None:
            raise KeyError(f"Case '{case_id}' not found in InMemoryDataverse.")

        # Produce a new immutable CaseRecord copy with the updated status
        self._cases[case_id] = existing.model_copy(update={"status": status})
        self._processed_keys.add(idempotency_key)

    async def save_resolution_note(
        self, case_id: str, proposal: ResolutionProposal
    ) -> None:
        """Attach a drafted ResolutionProposal note to the case."""
        # Fail loudly if the target case is missing
        if case_id not in self._cases:
            raise KeyError(f"Case '{case_id}' not found in InMemoryDataverse.")

        # Mirror a Dataverse `annotation` record structure in memory
        note = {
            "case_id": case_id,
            "proposal": proposal,
            "createdon": datetime.now(timezone.utc).isoformat(),
        }
        self._notes.setdefault(case_id, []).append(note)


# ---------------------------------------------------------------------------
# 2. PHASE 2: LIVE DATAVERSE WEB API ADAPTER (USE_MOCK_STORE=false)
# ---------------------------------------------------------------------------
class DataverseClient:
    """Async Dataverse OData v4 adapter satisfying CaseReader and CaseWriter."""

    def __init__(
        self,
        base_url: str,
        access_token: str,
        timeout_seconds: float = 15.0,
        api_version: str = "v9.2",
    ) -> None:
        # Normalize base URL so endpoint concatenation stays predictable
        self._base_url = f"{base_url.rstrip('/')}/api/data/{api_version}"
        self._timeout = timeout_seconds

        # Standard OData v4 headers required by Microsoft Dataverse Web API
        self._headers = {
            "Authorization": f"Bearer {access_token}",
            "Accept": "application/json",
            "Content-Type": "application/json; charset=utf-8",
            "OData-MaxVersion": "4.0",
            "OData-Version": "4.0",
        }

    async def get_case(self, case_id: str) -> CaseRecord | None:
        """GET a single incident record from Dataverse and map it to CaseRecord."""
        url = f"{self._base_url}/incidents({case_id})"

        async with httpx.AsyncClient(timeout=self._timeout) as client:
            response = await client.get(url, headers=self._headers)
            # Treat 404 as a clean lookup miss instead of crashing the workflow
            if response.status_code == 404:
                return None
            response.raise_for_status()
            row = response.json()

        # Map Dataverse OData fields explicitly onto our immutable CaseRecord
        status_code = row.get("statuscode", 1)
        mapped_status = _DATAVERSE_CODE_TO_STATUS.get(status_code, CaseStatus.NEW)

        return CaseRecord(
            case_id=str(row["incidentid"]),
            title=row.get("title") or "",
            description=row.get("description") or "",
            customer_tier=row.get("cr_customer_tier") or "standard",
            created_at=datetime.fromisoformat(
                str(row["createdon"]).replace("Z", "+00:00")
            ),
            status=mapped_status,
            idempotency_key=f"{row['incidentid']}:{row.get('modifiedon', '')}",
        )

    async def update_status(
        self, case_id: str, status: CaseStatus, idempotency_key: str
    ) -> None:
        """PATCH the case statuscode in Dataverse with an idempotency trace header."""
        url = f"{self._base_url}/incidents({case_id})"
        headers = {
            **self._headers,
            # Pass idempotency key through for downstream middleware / retry tracing
            "X-Idempotency-Key": idempotency_key,
        }
        payload = {"statuscode": _STATUS_TO_DATAVERSE_CODE[status]}

        async with httpx.AsyncClient(timeout=self._timeout) as client:
            response = await client.patch(url, headers=headers, json=payload)
            response.raise_for_status()

    async def save_resolution_note(
        self, case_id: str, proposal: ResolutionProposal
    ) -> None:
        """POST a Dataverse `annotation` record linked to the target incident."""
        url = f"{self._base_url}/annotations"

        # Format a readable note body using the exact fields on ResolutionProposal
        approval_label = "Approved" if proposal.approved else "Pending Approval"
        note_body = (
            f"Action Type: {proposal.action_type}\n"
            f"Status: {approval_label}\n\n"
            f"Summary:\n{proposal.summary}\n\n"
            f"Draft Response:\n{proposal.draft_response}"
        )

        # Bind the note to the parent `incident` entity via OData @odata.bind
        payload = {
            "subject": f"AI Resolution Proposal ({proposal.action_type})",
            "notetext": note_body,
            "objectid_incident@odata.bind": f"/incidents({case_id})",
        }

        async with httpx.AsyncClient(timeout=self._timeout) as client:
            response = await client.post(url, headers=self._headers, json=payload)
            response.raise_for_status()


# ---------------------------------------------------------------------------
# 3. ADAPTER FACTORY
# ---------------------------------------------------------------------------
def build_store_adapter(
    settings: Settings,
    access_token: str | None = None,
    base_url: str | None = None,
    seed_cases: list[CaseRecord] | None = None,
) -> InMemoryDataverse | DataverseClient:
    """Select the mock or live Dataverse adapter based on Settings."""
    # Phase 1 default: stay local and deterministic
    if settings.use_mock_store:
        return InMemoryDataverse(seed_cases=seed_cases)

    # Phase 2 guard: fail fast if live mode is enabled without required auth/URL
    if not base_url or not access_token:
        raise ValueError(
            "USE_MOCK_STORE=false requires both base_url and access_token for Dataverse."
        )

    return DataverseClient(
        base_url=base_url,
        access_token=access_token,
        timeout_seconds=settings.agent_timeout_seconds,
    )
