# Standard-library import for optional structured logging inside the specialist agent.
import logging

# Domain contracts & immutable Pydantic v2 schemas.
from orchestrator.domain.protocols import AuditTracer, TriageClassifier
from orchestrator.domain.schemas import CaseRecord, TriageResult

logger = logging.getLogger("orchestrator.agents.triage")


# ---------------------------------------------------------------------------
# STANDALONE TRIAGE AGENT
# ---------------------------------------------------------------------------
# Encapsulates the Triage specialist role behind a clean agent interface.
# It delegates actual classification (local stub or Azure AI Foundry gpt-5-mini)
# to the injected `TriageClassifier` port, keeping zero cloud dependencies here.
class TriageAgent:
    """Specialist agent responsible for classifying incoming D365 support cases."""

    def __init__(
        self,
        classifier: TriageClassifier,
        audit_tracer: AuditTracer | None = None,
    ) -> None:
        self._classifier = classifier
        self._audit_tracer = audit_tracer

    async def run(self, case: CaseRecord) -> TriageResult:
        """Executes triage classification on a single `CaseRecord`."""
        logger.debug("TriageAgent classifying case_id=%s", case.case_id)
        result = await self._classifier.classify(case)

        if self._audit_tracer is not None:
            self._audit_tracer.record_event(
                "triage_agent_completed",
                {
                    "case_id": case.case_id,
                    "category": result.category,
                    "priority": result.priority.value,
                    "confidence": result.confidence,
                },
            )

        return result