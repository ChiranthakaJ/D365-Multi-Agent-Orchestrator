# src/orchestrator/adapters/audit.py
# Observability / audit tracing adapters.
# Implements the `AuditTracer` Protocol defined in `domain/protocols.py`:
#   - Phase 1 (Local / Mock): `InMemoryAuditTracer` stores event envelopes in memory.
#   - Phase 2 (Cloud / Live): `StructuredAuditTracer` emits structured JSON logs
#     and tags the sink as `azure_monitor` when a connection string is configured.
#   - Factory: `build_audit_tracer()` switches between them based on `Settings`.

# Enable postponed evaluation of type annotations for clean Python 3.10+ typing
from __future__ import annotations

# Standard-library JSON module used to serialize structured audit envelopes
import json

# Standard-library logging module used to emit structured JSON records
import logging

# UTC timestamp generation for audit event envelopes
from datetime import datetime, timezone

# Generates unique 32-character hex correlation / trace IDs
from uuid import uuid4

# Single source of truth for validated runtime configuration
from orchestrator.config import Settings

# Structural Protocol port so the factory return type stays decoupled from adapters
from orchestrator.domain.protocols import AuditTracer

# Dedicated logger namespace captured by `caplog` in unit tests
logger = logging.getLogger("orchestrator.audit")


# ---------------------------------------------------------------------------
# 1. PHASE 1 ADAPTER: IN-MEMORY AUDIT TRACER
# ---------------------------------------------------------------------------
class InMemoryAuditTracer:
    """Phase 1 local stub capturing structured audit events in memory."""

    def __init__(self) -> None:
        # Stores every emitted event envelope so tests can inspect them offline
        self.events: list[dict[str, object]] = []

    def record_event(self, event_name: str, payload: dict[str, object]) -> str:
        # Generate a 32-character hex UUID linking orchestration steps together
        trace_id = uuid4().hex
        self.events.append(
            {
                "trace_id": trace_id,
                "event_name": event_name,
                "payload": payload,
                "timestamp": datetime.now(timezone.utc).isoformat(),
            }
        )
        return trace_id


# ---------------------------------------------------------------------------
# 2. PHASE 2 ADAPTER: STRUCTURED JSON AUDIT TRACER
# ---------------------------------------------------------------------------
class StructuredAuditTracer:
    """Phase 2 structured JSON audit tracer with optional Azure Monitor connection string."""

    def __init__(self, connection_string: str | None = None) -> None:
        # Optional Application Insights / Azure Monitor connection string
        self._connection_string = connection_string

    def record_event(self, event_name: str, payload: dict[str, object]) -> str:
        # Generate a 32-character hex UUID for correlation across logs
        trace_id = uuid4().hex
        envelope = {
            "trace_id": trace_id,
            "event_name": event_name,
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "payload": payload,
            # Tag sink explicitly so telemetry routing is observable without network calls
            "telemetry_sink": "azure_monitor" if self._connection_string else "stdout",
        }
        # Serialize as structured JSON (default=str safely handles dates/enums/UUIDs)
        logger.info(json.dumps(envelope, default=str))
        return trace_id


# ---------------------------------------------------------------------------
# 3. COMPOSITION ROOT FACTORY
# ---------------------------------------------------------------------------
def build_audit_tracer(settings: Settings) -> AuditTracer:
    """Factory switching between Phase 1 in-memory tracer and Phase 2 structured tracer."""
    # Keep Phase 1 deterministic local mode when USE_MOCK_AUDIT=true
    if settings.use_mock_audit:
        return InMemoryAuditTracer()

    # Unwrap SecretStr only at the adapter construction boundary
    conn = (
        settings.applicationinsights_connection_string.get_secret_value()
        if settings.applicationinsights_connection_string
        else None
    )
    return StructuredAuditTracer(connection_string=conn)
