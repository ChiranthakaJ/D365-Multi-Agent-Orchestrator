# src/orchestrator/adapters/audit.py
# =============================================================================
# WHOLE-SCRIPT PURPOSE:
# This module provides a lightweight, local in-memory implementation of the
# `AuditTracer` observability port defined in `orchestrator.domain.protocols`.
#
# In Phase 1 (local mocks) and early Phase 2 (live Microsoft Foundry LLM with
# local state), it acts as the default audit tracer injected by `container.py`
# so `CaseOrchestratorCoordinator` and its specialist agents can emit structured
# lifecycle events (`orchestration_started`, `orchestration_completed`, etc.)
# without raising `AttributeError` on a `None` tracer and without coupling the
# domain or orchestrator layers to Azure Monitor or OpenTelemetry SDKs.
#
# Because it implements `record_event(event_name, payload)`, it satisfies the
# `AuditTracer` structural Protocol automatically (no explicit inheritance).
# Later in Phase 2, it can be swapped in `container.py` for a live telemetry
# adapter (e.g., OpenTelemetry / Application Insights) with zero changes to
# `coordinator.py` or the domain layer.
# =============================================================================

# Enable postponed evaluation of type annotations so modern Python type syntax
# (like `list[tuple[str, dict[str, Any]]]`) is evaluated cleanly as strings.
from __future__ import annotations

# Import `Any` to allow flexible structured payload values in audit events
# (strings, booleans, numbers, or nested JSON-like dicts).
from typing import Any


# Define the concrete in-memory adapter class matching the `AuditTracer` Protocol.
class InMemoryAuditTracer:
    """Records structured audit events in memory for local and dev execution."""

    # Initialize a new tracer instance with an empty event store.
    def __init__(self) -> None:
        # Store each captured audit entry in insertion order as an
        # `(event_name, payload)` tuple for easy inspection in tests or debugging.
        self.events: list[tuple[str, dict[str, Any]]] = []

    # Define the method required by `AuditTracer` and invoked by `coordinator.py`
    # and specialist agents (`TriageAgent`, `ResolutionAgent`).
    def record_event(self, event_name: str, payload: dict[str, Any]) -> None:
        """Append an audit event matching the coordinator's AuditTracer contract."""
        # Record the event name and its associated metadata dictionary in memory.
        self.events.append((event_name, payload))
