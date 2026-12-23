# Standard-library imports:
# - datetime: Parses ISO-8601 UTC timestamps returned by the Dataverse Web API.
from datetime import datetime, timezone

# Third-party async HTTP client (already installed in your .venv for FastAPI tests).
import httpx

# Immutable Pydantic v2 domain schemas—no Dataverse SDK objects ever leak into the core.
from orchestrator.domain.schemas import CaseRecord, CaseStatus, ResolutionProposal

# Maps our domain CaseStatus enum values to Dataverse `statuscode` / `statecode` integers.
# Update these option-set integers to match your specific Dynamics 365 / Dataverse schema.
_STATUS_TO_DATAVERSE: dict[CaseStatus, dict[str, int]] = {
    CaseStatus.NEW: {"statecode": 0, "statuscode": 1},
    CaseStatus.TRIAGED: {"statecode": 0, "statuscode": 2},
    CaseStatus.PENDING_APPROVAL: {"statecode": 0, "statuscode": 3},
    CaseStatus.RESOLVED: {"statecode": 1, "statuscode": 5},
    CaseStatus.ESCALATED: {"statecode": 0, "statuscode": 4},
}

_DATAVERSE_TO_STATUS: dict[int, CaseStatus] = {
    1: CaseStatus.NEW,
    2: CaseStatus.TRIAGED,
    3: CaseStatus.PENDING_APPROVAL,
    5: CaseStatus.RESOLVED,
    4: CaseStatus.ESCALATED,
}


# ---------------------------------------------------------------------------
# DATAVERSE WEB API ADAPTER (Implements CaseReader & CaseWriter Ports)
# ---------------------------------------------------------------------------
# Structural typing (`typing.Protocol`) means no explicit base class is needed—
# matching the exact method signatures satisfies both Protocols automatically.
class DataverseCaseAdapter:
    """Production adapter for Dynamics 365 / Dataverse Web API v9.2."""

    def __init__(
        self,
        environment_url: str,
        access_token: str,
        timeout_seconds: float = 15.0,
    ) -> None:
        # Strips any trailing slash so URL concatenation stays predictable.
        self._base_url = f"{environment_url.rstrip('/')}/api/data/v9.2"
        self._headers = {
            "Authorization": f"Bearer {access_token}",
            "OData-MaxVersion": "4.0",
            "OData-Version": "4.0",
            "Accept": "application/json",
            "Content-Type": "application/json; charset=utf-8",
        }
        self._timeout = timeout_seconds

    async def get_case(self, case_id: str) -> CaseRecord | None:
        """Fetches a single `incident` (Case) record from Dataverse by primary ID."""
        url = (
            f"{self._base_url}/incidents({case_id})"
            "?$select=incidentid,title,description,prioritycode,statuscode,createdon"
        )
        async with httpx.AsyncClient(timeout=self._timeout) as client:
            response = await client.get(url, headers=self._headers)

        # Dataverse returns 404 when the GUID does not exist—map cleanly to `None`.
        if response.status_code == 404:
            return None
        response.raise_for_status()

        row = response.json()
        created_raw = row.get("createdon")
        created_at = (
            datetime.fromisoformat(created_raw.replace("Z", "+00:00"))
            if created_raw
            else datetime.now(timezone.utc)
        )

        # Translates Dataverse JSON into our frozen domain `CaseRecord`.
        return CaseRecord(
            case_id=row["incidentid"],
            title=row.get("title") or "",
            description=row.get("description") or "",
            customer_tier="vip" if row.get("prioritycode") == 1 else "standard",
            created_at=created_at,
            status=_DATAVERSE_TO_STATUS.get(row.get("statuscode", 1), CaseStatus.NEW),
            idempotency_key=f"idem-{row['incidentid']}",
        )

    async def update_status(
        self, case_id: str, status: CaseStatus, idempotency_key: str
    ) -> None:
        """Patches the Dataverse `incident` status with an idempotency correlation header."""
        url = f"{self._base_url}/incidents({case_id})"
        payload = _STATUS_TO_DATAVERSE[status]
        # Passes the idempotency key as a correlation header for downstream auditability.
        headers = {**self._headers, "x-ms-client-request-id": idempotency_key}

        async with httpx.AsyncClient(timeout=self._timeout) as client:
            response = await client.patch(url, headers=headers, json=payload)
        response.raise_for_status()

    async def save_resolution_note(
        self, case_id: str, proposal: ResolutionProposal
    ) -> None:
        """Creates a Dataverse `annotation` (Note) linked to the parent `incident`."""
        url = f"{self._base_url}/annotations"
        payload = {
            "subject": f"AI Resolution Proposal: {proposal.action_type}",
            "notetext": f"{proposal.summary}\n\n---\n\n{proposal.draft_response}",
            "objectid_incident@odata.bind": f"/incidents({case_id})",
        }

        async with httpx.AsyncClient(timeout=self._timeout) as client:
            response = await client.post(url, headers=self._headers, json=payload)
        response.raise_for_status()
