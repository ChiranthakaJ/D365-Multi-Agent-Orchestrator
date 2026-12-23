# src/orchestrator/agents/coordinator.py
# Import annotations so forward references in type hints work cleanly at runtime.
from __future__ import annotations

# Import Optional for nullable parameters (e.g., optional agent overrides or tracers).
from typing import Optional

from uuid import uuid4

# Import the immutable domain schemas used across the orchestration workflow.
from orchestrator.domain.schemas import (
    CasePriority,
    CaseRecord,
    CaseStatus,
    OrchestrationOutcome,
    ResolutionProposal,
    SLADecision,
    TriageResult,
)

# Import the narrow Protocol ports that keep the coordinator decoupled from cloud SDKs.
from orchestrator.domain.protocols import (
    ApprovalNotifier,
    AuditTracer,
    CaseReader,
    CaseWriter,
    ResolutionDrafter,
    SLAPolicyEngine,
    TriageClassifier,
)

# Import the standalone specialist agent classes wired into this coordinator.
from orchestrator.agents.triage_agent import TriageAgent
from orchestrator.agents.resolution_agent import ResolutionAgent


# Custom domain exception raised when a requested case_id does not exist in storage.
class CaseNotFoundError(LookupError):
    """Raised when the requested Dynamics 365 case cannot be found."""


# Supervisor agent that coordinates TriageAgent, SLA policy evaluation,
# ResolutionAgent, persistence, approval routing, and audit tracing.
class CaseOrchestratorCoordinator:
    """Coordinates end-to-end Dynamics 365 case orchestration."""

    # Initialize the coordinator with Protocol ports and optional specialist agents.
    def __init__(
        self,
        # Port for reading CaseRecord entities (InMemoryDataverse or DataverseCaseAdapter).
        case_reader: CaseReader,
        # Port for writing notes and status updates back to Dataverse.
        case_writer: CaseWriter,
        # Port for classifying case intent, priority, and confidence.
        triage_classifier: TriageClassifier,
        # Deterministic policy engine enforcing VIP and low-confidence SLA guardrails.
        sla_policy: SLAPolicyEngine,
        # Port for drafting customer replies or escalation summaries.
        resolution_drafter: ResolutionDrafter,
        # Port for routing human-in-the-loop (HITL) approval notifications.
        approval_notifier: ApprovalNotifier,
        # Port for emitting structured audit trail events.
        audit_tracer: AuditTracer,
        # Optional pre-built TriageAgent; if omitted, one is constructed automatically.
        triage_agent: Optional[TriageAgent] = None,
        # Optional pre-built ResolutionAgent; if omitted, one is constructed automatically.
        resolution_agent: Optional[ResolutionAgent] = None,
    ) -> None:
        # Store the case reader port for fetching cases.
        self._case_reader = case_reader
        # Store the case writer port for saving notes and updating statuses.
        self._case_writer = case_writer
        # Store the deterministic SLA policy engine.
        self._sla_policy = sla_policy
        # Store the approval notifier port for HITL escalations.
        self._approval_notifier = approval_notifier
        # Store the audit tracer port for observability.
        self._audit_tracer = audit_tracer

        # Wire the standalone TriageAgent, reusing an injected instance or wrapping the classifier port.
        self._triage_agent = triage_agent or TriageAgent(
            classifier=triage_classifier,
            audit_tracer=audit_tracer,
        )
        # Wire the standalone ResolutionAgent, reusing an injected instance or wrapping the drafter port.
        self._resolution_agent = resolution_agent or ResolutionAgent(
            drafter=resolution_drafter,
            audit_tracer=audit_tracer,
        )

    # Execute the full idempotent orchestration workflow for a single case_id.
    async def run(self, case_id: str) -> OrchestrationOutcome:
        trace_id = str(uuid4())
        """Orchestrate triage, SLA gating, resolution drafting, and routing."""
        # Fetch the target case from the reader port.
        case: Optional[CaseRecord] = await self._case_reader.get_case(case_id)

        # Fail fast with a domain-specific exception if the case does not exist.
        if case is None:
            raise CaseNotFoundError(f"Case '{case_id}' was not found.")

        # Idempotency guard: skip re-processing if the case is already resolved.
        if case.status == CaseStatus.RESOLVED:
            # Record an audit event documenting the idempotency skip.
            self._audit_tracer.record_event(
                "orchestration_skipped_idempotent",
                {"case_id": case.case_id, "status": str(case.status)},
            )
            # Return a deterministic outcome without mutating state or calling LLMs.
            return OrchestrationOutcome(
                case_id=case.case_id,
                final_status=case.status,
                triage=TriageResult(
                    category="already_resolved",
                    priority=CasePriority.LOW,
                    confidence=1.0,
                    rationale="Skipped idempotently because case is already resolved.",
                ),
                sla=SLADecision(
                    sla_breach_risk=False,
                    target_response_minutes=0,
                    requires_human_approval=False,
                    rule_triggered="idempotency_skip",
                ),
                proposal=None,
                trace_id=trace_id,
            )

        # Emit an audit event marking the start of active orchestration.
        self._audit_tracer.record_event(
            "orchestration_started",
            {"case_id": case.case_id, "status": str(case.status)},
        )

        # Step 1: Delegate case classification to the standalone TriageAgent.
        triage: TriageResult = await self._triage_agent.run(case)

        # Step 2: Evaluate deterministic SLA rules against the case and triage result.
        sla_decision: SLADecision = self._sla_policy.evaluate(case, triage)

        # Step 3: Delegate resolution drafting to the standalone ResolutionAgent.
        proposal: ResolutionProposal = await self._resolution_agent.run(
            case,
            triage,
            sla_decision,
        )

        # Step 4: Persist the drafted resolution note via the CaseWriter port.
        await self._case_writer.save_resolution_note(case.case_id, proposal)

        # Build a deterministic idempotency key tied to the case and SLA outcome.
        idempotency_key = f"{case.case_id}:{sla_decision.rule_triggered}"

        # Step 5: Route either to human approval or automatic resolution.
        if sla_decision.requires_human_approval:
            # Notify the human approver (e.g., in-memory notifier or Teams webhook).
            await self._approval_notifier.request_approval(case, proposal)
            # Mark the case as awaiting human sign-off.
            final_status = CaseStatus.PENDING_APPROVAL
        else:
            # Mark standard, high-confidence cases as resolved automatically.
            final_status = CaseStatus.RESOLVED

        # Persist the final status and idempotency key to Dataverse / in-memory store.
        await self._case_writer.update_status(
            case.case_id,
            final_status,
            idempotency_key=idempotency_key,
        )

        # Emit the completion audit event with final routing details.
        self._audit_tracer.record_event(
            "orchestration_completed",
            {
                "case_id": case.case_id,
                "final_status": str(final_status),
                "requires_human_approval": sla_decision.requires_human_approval,
                "rule_triggered": sla_decision.rule_triggered,
            },
        )

        # Return the immutable OrchestrationOutcome contract to the caller (API / tests).
        return OrchestrationOutcome(
            case_id=case.case_id,
            final_status=final_status,
            triage=triage,
            sla=sla_decision,
            proposal=proposal,
            trace_id=trace_id,
        )
