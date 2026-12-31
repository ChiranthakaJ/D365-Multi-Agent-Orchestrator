# src/orchestrator/adapters/approval.py
# =============================================================================
# WHOLE-SCRIPT PURPOSE:
# This module provides a lightweight, local in-memory implementation of the
# `ApprovalNotifier` port defined in `orchestrator.domain.protocols`.
#
# In Phase 1 (local mocks) and early Phase 2 (live Microsoft Foundry LLM with
# local state), it acts as the default notifier injected by `container.py` so
# `CaseOrchestratorCoordinator` can route human-in-the-loop (HITL) approval
# requests without raising `AttributeError` on a `None` notifier and without
# coupling the domain or orchestrator layers to Teams, email, or webhook SDKs.
#
# Because it implements `async def request_approval(case, proposal)`, it
# satisfies the `ApprovalNotifier` structural Protocol automatically (no
# explicit inheritance). Later in Phase 2, it can be swapped in `container.py`
# for a live Teams/webhook notifier with zero changes to `coordinator.py`.
# =============================================================================

# Enable postponed evaluation of type annotations for clean Python 3.10+ typing.
from __future__ import annotations

# Import the immutable domain models passed into `request_approval`.
from orchestrator.domain.schemas import CaseRecord, ResolutionProposal


# Define the concrete in-memory adapter matching the `ApprovalNotifier` Protocol.
class InMemoryApprovalNotifier:
    """Stores HITL approval requests in memory for local and dev execution."""

    # Initialize a new notifier instance with an empty approval-request log.
    def __init__(self) -> None:
        # Store each approval request in insertion order as a `(case, proposal)`
        # tuple for easy inspection during local testing or debugging.
        self.requests: list[tuple[CaseRecord, ResolutionProposal]] = []

    # Define the async method required by `ApprovalNotifier` and invoked by
    # `coordinator.py` when `sla_decision.requires_human_approval` is True.
    async def request_approval(
        self, case: CaseRecord, proposal: ResolutionProposal
    ) -> None:
        """Record a pending human-approval request in memory."""
        # Append the case and its unapproved resolution proposal to the list.
        self.requests.append((case, proposal))
