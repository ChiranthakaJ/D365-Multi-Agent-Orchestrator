# tests/unit/test_audit.py
# Offline unit test suite for the AuditTracer observability adapters.
# Covers Phase 1 (InMemoryAuditTracer) and Phase 2 (StructuredAuditTracer)
# plus the composition-root factory toggles in `build_audit_tracer()`.
# Uses pytest's `caplog` fixture to verify structured JSON log output without
# requiring a live Azure Monitor / Application Insights endpoint.

# Enable postponed evaluation of type annotations for clean Python typing
from __future__ import annotations

# Standard-library JSON module used to parse and validate emitted audit envelopes
import json

# Standard-library logging module used to set the capture threshold in caplog
import logging

# SecretStr matches the masked field type declared on Settings.applicationinsights_connection_string
from pydantic import SecretStr

# Concrete audit tracer adapters and factory function under test
from orchestrator.adapters.audit import (
    InMemoryAuditTracer,
    StructuredAuditTracer,
    build_audit_tracer,
)

# Runtime settings schema used to exercise Phase 1 mock vs. Phase 2 structured toggles
from orchestrator.config import Settings


# ---------------------------------------------------------------------------
# 1. PHASE 1: IN-MEMORY AUDIT TRACER VERIFICATION
# ---------------------------------------------------------------------------
def test_in_memory_audit_tracer_records_event_and_returns_trace_id() -> None:
    """Verify InMemoryAuditTracer generates a 32-char trace ID and stores the event."""
    # Instantiate the local Phase 1 in-memory tracer stub
    tracer = InMemoryAuditTracer()
    # Emit a single synchronous audit event and capture the generated trace_id
    trace_id = tracer.record_event("case.triaged", {"case_id": "CASE-1001"})

    # Confirm the returned trace ID is a 32-character hex UUID string
    assert isinstance(trace_id, str)
    assert len(trace_id) == 32
    # Confirm exactly one event envelope was appended in memory
    assert len(tracer.events) == 1
    # Verify the stored trace_id, event_name, and payload match what was emitted
    assert tracer.events[0]["trace_id"] == trace_id
    assert tracer.events[0]["event_name"] == "case.triaged"
    assert tracer.events[0]["payload"] == {"case_id": "CASE-1001"}


# ---------------------------------------------------------------------------
# 2. PHASE 2: STRUCTURED JSON AUDIT TRACER VERIFICATION
# ---------------------------------------------------------------------------
def test_structured_audit_tracer_logs_json_stdout_sink(caplog) -> None:
    """Verify StructuredAuditTracer falls back to stdout sink when no connection string is set."""
    # Instantiate the Phase 2 tracer with no Azure Monitor connection string
    tracer = StructuredAuditTracer(connection_string=None)
    # Capture INFO-level logs emitted specifically by the `orchestrator.audit` logger
    with caplog.at_level(logging.INFO, logger="orchestrator.audit"):
        trace_id = tracer.record_event("sla.evaluated", {"case_id": "LIVE-001"})

    # Confirm exactly one structured log record was written
    assert len(caplog.records) == 1
    # Parse the JSON log message back into a dictionary for schema assertions
    envelope = json.loads(caplog.records[0].message)
    # Verify correlation ID, event name, fallback sink marker, and payload
    assert envelope["trace_id"] == trace_id
    assert envelope["event_name"] == "sla.evaluated"
    assert envelope["telemetry_sink"] == "stdout"
    assert envelope["payload"] == {"case_id": "LIVE-001"}


def test_structured_audit_tracer_marks_azure_monitor_sink(caplog) -> None:
    """Verify StructuredAuditTracer tags events for azure_monitor when configured."""
    # Provide a synthetic Application Insights connection string (no real network call)
    tracer = StructuredAuditTracer(connection_string="InstrumentationKey=fake-key")
    # Capture the emitted INFO log record from `orchestrator.audit`
    with caplog.at_level(logging.INFO, logger="orchestrator.audit"):
        tracer.record_event("case.escalated", {"case_id": "LIVE-001"})

    # Decode the JSON envelope and confirm the telemetry_sink reflects Azure Monitor
    envelope = json.loads(caplog.records[0].message)
    assert envelope["telemetry_sink"] == "azure_monitor"


# ---------------------------------------------------------------------------
# 3. COMPOSITION ROOT FACTORY TOGGLES (build_audit_tracer)
# ---------------------------------------------------------------------------
def test_build_audit_tracer_returns_mock_by_default() -> None:
    """Confirm USE_MOCK_AUDIT=true returns the Phase 1 in-memory tracer."""
    # Explicitly pass mock mode so the test is isolated from any local .env file
    settings = Settings(use_mock_audit=True)
    # Resolve the concrete AuditTracer port via the factory
    tracer = build_audit_tracer(settings)
    # Verify the in-memory stub is returned
    assert isinstance(tracer, InMemoryAuditTracer)


def test_build_audit_tracer_wires_structured_tracer() -> None:
    """Confirm USE_MOCK_AUDIT=false wires StructuredAuditTracer with the SecretStr value."""
    # Configure Phase 2 structured tracing with a masked test connection string
    settings = Settings(
        use_mock_audit=False,
        applicationinsights_connection_string=SecretStr(
            "InstrumentationKey=test-key"
        ),
    )
    # Resolve the adapter through the composition-root factory
    tracer = build_audit_tracer(settings)
    # Verify the Phase 2 structured tracer was constructed
    assert isinstance(tracer, StructuredAuditTracer)
