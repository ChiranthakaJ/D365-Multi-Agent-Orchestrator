# Imports our immutable Pydantic v2 domain schemas from `domain/schemas.py`.
# - CaseRecord: Immutable representation of a Dynamics 365 / Dataverse case.
# - CaseStatus: Enum of valid lifecycle states (NEW, TRIAGED, PENDING_APPROVAL, RESOLVED, ESCALATED).
# - ResolutionProposal: Immutable resolution note/action drafted by the Resolution Agent.
from orchestrator.domain.schemas import (
    CaseRecord,
    CaseStatus,
    ResolutionProposal,
)


# ---------------------------------------------------------------------------
# IN-MEMORY ADAPTER (Liskov Substitution Principle & Interface Segregation)
# ---------------------------------------------------------------------------
# This class implements the exact same method signatures defined in the
# `CaseReader` and `CaseWriter` Protocols in `domain/protocols.py`.
# It requires ZERO network calls, ZERO Dataverse credentials, and runs in milliseconds.
class InMemoryDataverse:
    """
    Working in-memory stand-in for Dynamics 365 / Dataverse used in unit tests
    and ADLC evaluation suites.

    Satisfies:
      - `CaseReader` Protocol (`get_case`)
      - `CaseWriter` Protocol (`update_status`, `save_resolution_note`)
    """

    # Constructor method: Initializes the in-memory "tables" (Python dictionaries/sets).
    # Parameters:
    #   - seed_cases (list[CaseRecord] | None): Optional list of pre-populated case objects
    #     so tests can start with realistic Dataverse data already loaded.
    def __init__(self, seed_cases: list[CaseRecord] | None = None) -> None:
        # Dictionary acting as the Dataverse `incident` (Case) table, keyed by `case_id`.
        self._cases: dict[str, CaseRecord] = {
            case.case_id: case for case in (seed_cases or [])
        }

        # Dictionary acting as the Dataverse `annotation` (Notes) table,
        # mapping each `case_id` to a list of saved ResolutionProposal objects.
        self._resolution_notes: dict[str, list[ResolutionProposal]] = {}

        # Set tracking processed idempotency keys to simulate duplicate-write protection.
        self._processed_keys: set[str] = set()

        # Optional failure-injection flag for ADLC failure-mode testing.
        # When set to True, writes will raise a RuntimeError to verify error handling.
        self.fail_on_write: bool = False

    # Read-only `@property` exposing a shallow copy of stored cases for test assertions
    # without letting tests accidentally mutate the internal dictionary directly.
    @property
    def cases(self) -> dict[str, CaseRecord]:
        """Returns a copy of all cases currently stored in memory."""
        return dict(self._cases)

    # Read-only `@property` exposing saved resolution notes for test assertions.
    @property
    def resolution_notes(self) -> dict[str, list[ResolutionProposal]]:
        """Returns a copy of all resolution notes keyed by case_id."""
        return dict(self._resolution_notes)

    # Method satisfying `CaseReader.get_case`.
    # Declared `async` to match the Protocol signature used by the real async Dataverse adapter.
    async def get_case(self, case_id: str) -> CaseRecord | None:
        """Retrieves a CaseRecord by ID, or returns None if it does not exist."""
        return self._cases.get(case_id)

    # Method satisfying `CaseWriter.update_status`.
    # Enforces idempotency so retried calls with the same `idempotency_key` are safely ignored.
    async def update_status(
        self, case_id: str, status: CaseStatus, idempotency_key: str
    ) -> None:
        """Updates a case's lifecycle status idempotently."""
        # Simulates a Dataverse API outage when failure-mode testing is enabled.
        if self.fail_on_write:
            raise RuntimeError("Simulated Dataverse write failure.")

        # Idempotency check: skip if this exact write operation already succeeded.
        if idempotency_key in self._processed_keys:
            return

        # Raises KeyError if a caller attempts to update a non-existent case.
        if case_id not in self._cases:
            raise KeyError(f"Case '{case_id}' not found in InMemoryDataverse.")

        # Because CaseRecord is frozen (immutable), `model_copy(update=...)` creates
        # a new CaseRecord object with the updated status rather than mutating in place.
        current_case = self._cases[case_id]
        self._cases[case_id] = current_case.model_copy(update={"status": status})

        # Records the idempotency key so future retries become safe no-ops.
        self._processed_keys.add(idempotency_key)

    # Method satisfying `CaseWriter.save_resolution_note`.
    async def save_resolution_note(
        self, case_id: str, proposal: ResolutionProposal
    ) -> None:
        """Appends a ResolutionProposal note to the case's in-memory note history."""
        if self.fail_on_write:
            raise RuntimeError("Simulated Dataverse note write failure.")

        if case_id not in self._cases:
            raise KeyError(f"Case '{case_id}' not found in InMemoryDataverse.")

        # Uses `setdefault` to initialize the list on first write, then appends the proposal.
        self._resolution_notes.setdefault(case_id, []).append(proposal)
