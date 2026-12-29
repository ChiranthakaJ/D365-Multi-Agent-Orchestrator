# src/orchestrator/adapters/mock_llm.py
# Deterministic Phase 1 mock LLM adapters for D365-Multi-Agent-Orchestrator.
# Satisfies both `TriageClassifier` and `ResolutionDrafter` structural Protocols
# defined in `domain/protocols.py` so `build_container()` can boot with zero
# arguments when `USE_MOCK_LLM=true` without calling Azure or burning tokens.

# Enable postponed evaluation of annotations for clean Python 3.10+ typing
from __future__ import annotations

# Import immutable domain models used across triage and resolution contracts
from orchestrator.domain.schemas import (
    CasePriority,
    CaseRecord,
    ResolutionProposal,
    SLADecision,
    TriageResult,
)


# ---------------------------------------------------------------------------
# 1. MOCK TRIAGE CLASSIFIER (Satisfies `TriageClassifier` Protocol)
# ---------------------------------------------------------------------------
class InMemoryTriageClassifier:
    """Deterministic keyword-based triage classifier for local Phase 1 runs."""

    async def classify(self, case: CaseRecord) -> TriageResult:
        """Classify a CaseRecord into a TriageResult using simple rule heuristics."""
        text = f"{case.title} {case.description}".lower()

        if any(word in text for word in ("outage", "down", "503", "timeout")):
            return TriageResult(
                category="outage",
                priority=CasePriority.CRITICAL,
                confidence=0.95,
                rationale="Mock rule matched service outage keywords.",
            )

        if any(word in text for word in ("invoice", "billing", "refund")):
            return TriageResult(
                category="billing",
                priority=CasePriority.NORMAL,
                confidence=0.90,
                rationale="Mock rule matched billing/invoice keywords.",
            )

        return TriageResult(
            category="general",
            priority=CasePriority.LOW,
            confidence=0.85,
            rationale="Mock default classification (no specific keywords matched).",
        )


# ---------------------------------------------------------------------------
# 2. MOCK RESOLUTION DRAFTER (Satisfies `ResolutionDrafter` Protocol)
# ---------------------------------------------------------------------------
class InMemoryResolutionDrafter:
    """Deterministic resolution drafter for local Phase 1 runs."""

    async def draft(
        self, case: CaseRecord, triage: TriageResult, sla: SLADecision
    ) -> ResolutionProposal:
        """Draft a ResolutionProposal while enforcing approved=False (HITL)."""
        action_type = (
            "escalate_on_call" if sla.sla_breach_risk else "standard_response"
        )
        summary = (
            f"[MOCK] Category={triage.category}, "
            f"Priority={triage.priority.value}, "
            f"Rule={sla.rule_triggered}."
        )
        draft_response = (
            f"Hello, we received your case '{case.title}' ({case.case_id}). "
            f"Our team is reviewing it with a target response of "
            f"{sla.target_response_minutes} minutes."
        )

        # Enforce HITL guardrail deterministically, matching FoundryResolutionDrafter
        return ResolutionProposal(
            case_id=case.case_id,
            action_type=action_type,
            summary=summary,
            draft_response=draft_response,
            approved=False,
        )
