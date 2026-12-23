# Standard-library import for optional structured logging inside the specialist agent.
import logging

# Domain contracts & immutable Pydantic v2 schemas.
from orchestrator.domain.protocols import AuditTracer, ResolutionDrafter
from orchestrator.domain.schemas import (
    CaseRecord,
    ResolutionProposal,
    SLADecision,
    TriageResult,
)

logger = logging.getLogger("orchestrator.agents.resolution")


# ---------------------------------------------------------------------------
# STANDALONE RESOLUTION AGENT
# ---------------------------------------------------------------------------
# Encapsulates the Resolution Drafter specialist role behind a clean agent
# interface. It delegates drafting (local stub or Azure AI Foundry gpt-5-mini)
# to the injected `ResolutionDrafter` port, keeping zero cloud dependencies here.
class ResolutionAgent:
    """Specialist agent responsible for drafting customer replies or escalation notes."""

    def __init__(
        self,
        drafter: ResolutionDrafter,
        audit_tracer: AuditTracer | None = None,
    ) -> None:
        self._drafter = drafter
        self._audit_tracer = audit_tracer

    async def run(
        self,
        case: CaseRecord,
        triage: TriageResult,
        sla: SLADecision,
    ) -> ResolutionProposal:
        """Generates a `ResolutionProposal` tailored to triage and SLA gating results."""
        logger.debug(
            "ResolutionAgent drafting case_id=%s requires_human_approval=%s",
            case.case_id,
            sla.requires_human_approval,
        )
        proposal = await self._drafter.draft(case, triage, sla)

        if self._audit_tracer is not None:
            self._audit_tracer.record_event(
                "resolution_agent_completed",
                {
                    "case_id": case.case_id,
                    "action_type": proposal.action_type,
                    "approved": proposal.approved,
                },
            )

        return proposal