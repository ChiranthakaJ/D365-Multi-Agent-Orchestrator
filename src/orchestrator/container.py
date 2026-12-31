# src/orchestrator/container.py
# Composition root for D365-Multi-Agent-Orchestrator.
# This is the ONLY layer allowed to know which concrete adapters are active
# for a given runtime configuration. Everything inside `domain/` and the
# core orchestrator depends strictly on the structural Protocols in `protocols.py`.

# Enable postponed evaluation of annotations for clean Python 3.10+ typing
from __future__ import annotations

# Immutable dataclass container holding the wired adapter graph
from dataclasses import dataclass

# Factory functions for Phase 1 mock vs. Phase 2 live adapters
from orchestrator.adapters.dataverse import build_store_adapter
from orchestrator.adapters.foundry_llm import build_foundry_adapters

# Replace with your actual adapter module/class name
from orchestrator.adapters.audit import InMemoryAuditTracer  # or ConsoleAuditTracer

from orchestrator.adapters.approval import InMemoryApprovalNotifier

from orchestrator.adapters.mock_llm import (
    InMemoryResolutionDrafter,
    InMemoryTriageClassifier,
)


# Single source of truth for validated runtime configuration
from orchestrator.config import Settings, get_settings

# Structural Protocols (ports) — no concrete adapter leakage past this point
from orchestrator.domain.protocols import (
    ApprovalNotifier,
    AuditTracer,
    CaseReader,
    CaseWriter,
    ResolutionDrafter,
    SLAPolicyEngine,
    TriageClassifier,
)

# Immutable domain model used when seeding Phase 1 local mock cases
from orchestrator.domain.schemas import CaseRecord


# ---------------------------------------------------------------------------
# 1. WIRED ADAPTER BUNDLE (Typed Against Domain Protocols)
# ---------------------------------------------------------------------------
@dataclass(frozen=True)
class OrchestratorContainer:
    """Immutable bundle of Protocol-typed ports injected into the orchestrator."""

    case_reader: CaseReader
    case_writer: CaseWriter
    triage_classifier: TriageClassifier
    resolution_drafter: ResolutionDrafter
    sla_engine: SLAPolicyEngine | None = None
    approval_notifier: ApprovalNotifier | None = None
    audit_tracer: AuditTracer | None = None


# ---------------------------------------------------------------------------
# 2. COMPOSITION ROOT FACTORY
# ---------------------------------------------------------------------------
def build_container(
    settings: Settings | None = None,
    *,
    # Optional Phase 1 local overrides (mock LLM agents & seed records)
    mock_triage_classifier: TriageClassifier | None = None,
    mock_resolution_drafter: ResolutionDrafter | None = None,
    seed_cases: list[CaseRecord] | None = None,
    # Optional Phase 2 Dataverse live auth parameters (until token fetcher is wired)
    dataverse_base_url: str | None = None,
    dataverse_access_token: str | None = None,
    # Optional deterministic / observability ports
    sla_engine: SLAPolicyEngine | None = None,
    approval_notifier: ApprovalNotifier | None = None,
    audit_tracer: AuditTracer | None = None,
) -> OrchestratorContainer:
    """Assemble and return all wired ports based on validated Settings."""
    # Fall back to the cached process singleton if no explicit Settings were passed
    cfg = settings or get_settings()
    
    resolved_audit_tracer = audit_tracer or InMemoryAuditTracer()
    
    resolved_approval_notifier = approval_notifier or InMemoryApprovalNotifier()


    # 1. Persistence port: switches between InMemoryDataverse and DataverseClient
    store = build_store_adapter(
        settings=cfg,
        base_url=dataverse_base_url,
        access_token=dataverse_access_token,
        seed_cases=seed_cases,
    )

    # 2. Probabilistic AI ports: switch between Phase 1 mocks and live Foundry
    triage_classifier: TriageClassifier
    resolution_drafter: ResolutionDrafter

    if cfg.use_mock_llm:
        # Fail fast if mock mode is active without supplying mock LLM adapters
        # if mock_triage_classifier is None or mock_resolution_drafter is None:
            # raise ValueError(
                # "USE_MOCK_LLM=true requires both mock_triage_classifier and "
                # "mock_resolution_drafter to be provided to build_container()."
            # )
        triage_classifier = mock_triage_classifier or InMemoryTriageClassifier()
        resolution_drafter = mock_resolution_drafter or InMemoryResolutionDrafter()
    else:
        # Unwraps SecretStr inside build_foundry_adapters() and enforces credentials
        triage_classifier, resolution_drafter = build_foundry_adapters(cfg)

    # 3. Return the immutable Protocol-typed bundle for the orchestrator / FastAPI app
    return OrchestratorContainer(
        case_reader=store,
        case_writer=store,
        triage_classifier=triage_classifier,
        resolution_drafter=resolution_drafter,
        sla_engine=sla_engine,
        audit_tracer=resolved_audit_tracer,
        approval_notifier=resolved_approval_notifier,
    )
