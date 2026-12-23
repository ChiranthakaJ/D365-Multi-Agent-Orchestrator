# Standard-library import for creating immutable, lightweight data-holding classes if needed
# and for defining a clean, extensible rule structure without external dependencies.
from dataclasses import dataclass

# Imports Callable for type-hinting functions and Protocol for defining a structural interface
# (Python's equivalent of a C# interface, used to satisfy ISP and DIP from SOLID).
from typing import Callable, Protocol

# Imports our immutable Pydantic v2 domain schemas from the same `domain` package.
# - CasePriority: Enum representing allowed priority levels (LOW, NORMAL, HIGH, CRITICAL).
# - CaseRecord: Immutable domain object representing a Dynamics 365 / Dataverse case.
# - SLADecision: Immutable output object containing the deterministic SLA evaluation result.
# - TriageResult: Immutable output object produced by the Triage Agent (category, priority, confidence).
from orchestrator.domain.schemas import (
    CasePriority,
    CaseRecord,
    SLADecision,
    TriageResult,
)


# ---------------------------------------------------------------------------
# INTERFACE / PROTOCOL (Open/Closed Principle & Interface Segregation)
# ---------------------------------------------------------------------------
# A Protocol defines a structural contract (interface): any class that implements
# a matching `evaluate` method satisfies this interface automatically without
# needing to inherit from it explicitly.
class SLARule(Protocol):
    """Contract for a single, composable SLA or escalation rule."""

    # Method signature required on every rule implementation.
    # Parameters:
    #   - case (CaseRecord): The incoming case object with tier, status, title, etc.
    #   - triage (TriageResult): The classification output from the Triage Agent.
    # Return type:
    #   - SLADecision | None: Returns an SLADecision object if this rule matches,
    #     or None if the rule does not apply (allowing the engine to check the next rule).
    def evaluate(self, case: CaseRecord, triage: TriageResult) -> SLADecision | None: ...


# ---------------------------------------------------------------------------
# IMMUTABLE RULE IMPLEMENTATION (Single Responsibility Principle)
# ---------------------------------------------------------------------------
# `@dataclass(frozen=True)` automatically generates `__init__`, `__repr__`, and `__eq__`,
# while making instances immutable (read-only properties) so rules cannot be accidentally
# mutated at runtime.
@dataclass(frozen=True)
class ThresholdSLARule:
    """
    A reusable, data-driven rule implementation that satisfies the SLARule Protocol.
    Each instance represents one specific policy condition (e.g., VIP + Critical).
    """

    # Property (read-only attribute): Human-readable identifier for audit logs and telemetry.
    name: str

    # Property: A predicate function (object) that takes (CaseRecord, TriageResult)
    # and returns True if this rule should fire, or False otherwise.
    predicate: Callable[[CaseRecord, TriageResult], bool]

    # Property: Whether this rule flags the case as being at risk of breaching its SLA.
    sla_breach_risk: bool

    # Property: Target response time in minutes guaranteed by this rule.
    target_response_minutes: int

    # Property: Whether a human-in-the-loop (HITL) approval is required before executing resolution.
    requires_human_approval: bool

    # Method implementing the `SLARule.evaluate` contract.
    # `self` refers to the specific ThresholdSLARule instance (object).
    def evaluate(self, case: CaseRecord, triage: TriageResult) -> SLADecision | None:
        # Calls the predicate function object with the current case and triage objects.
        if self.predicate(case, triage):
            # Instantiates and returns an immutable SLADecision Pydantic v2 object.
            return SLADecision(
                sla_breach_risk=self.sla_breach_risk,
                target_response_minutes=self.target_response_minutes,
                requires_human_approval=self.requires_human_approval,
                rule_triggered=self.name,
            )
        # Returns None to signal the engine to continue evaluating remaining rules.
        return None


# ---------------------------------------------------------------------------
# DETERMINISTIC POLICY ENGINE (Satisfies `SLAPolicyEngine` Protocol)
# ---------------------------------------------------------------------------
class DefaultSLAPolicyEngine:
    """
    Evaluates an ordered sequence of `SLARule` objects against a case and triage result.
    Satisfies the `SLAPolicyEngine` Protocol defined in `domain/protocols.py`.
    Because rules are injected via `__init__`, new policies can be added without
    modifying this class (Open/Closed Principle).
    """

    # Constructor method: Runs when a new DefaultSLAPolicyEngine object is created.
    # Parameters:
    #   - rules (list[SLARule] | None): Optional custom list of rule objects.
    #     If omitted (None), the engine loads the default enterprise ruleset.
    #   - confidence_threshold (float): Minimum triage confidence (0.0 to 1.0) required
    #     before allowing automated resolution without human review.
    def __init__(
        self,
        rules: list[SLARule] | None = None,
        confidence_threshold: float = 0.75,
    ) -> None:
        # Private-by-convention instance attribute (`_confidence_threshold`) storing the float.
        self._confidence_threshold: float = confidence_threshold

        # Stores either the caller-supplied rule list (useful for unit testing)
        # or falls back to the factory method `_default_rules()`.
        self._rules: list[SLARule] = (
            rules if rules is not None else self._build_default_rules()
        )

    # Read-only `@property`: Exposes the configured confidence threshold safely
    # without allowing external code to overwrite `_confidence_threshold` directly.
    @property
    def confidence_threshold(self) -> float:
        """Returns the minimum confidence required for autonomous resolution."""
        return self._confidence_threshold

    # Helper method (private by convention via leading underscore) that constructs
    # and returns the default ordered list of ThresholdSLARule objects.
    # Order matters: highest-severity rules are evaluated first.
    def _build_default_rules(self) -> list[SLARule]:
        # Returns a list of concrete ThresholdSLARule instances.
        return [
            # Rule 1: Low-confidence triage output MUST go to human review (ADLC safety guardrail).
            ThresholdSLARule(
                name="low_triage_confidence_guardrail",
                predicate=lambda _case, triage: triage.confidence < self._confidence_threshold,
                sla_breach_risk=False,
                target_response_minutes=120,
                requires_human_approval=True,
            ),
            # Rule 2: VIP or Enterprise customers with CRITICAL priority get fastest response + HITL.
            ThresholdSLARule(
                name="vip_enterprise_critical_escalation",
                predicate=lambda case, triage: (
                    case.customer_tier.lower() in {"vip", "enterprise"}
                    and triage.priority == CasePriority.CRITICAL
                ),
                sla_breach_risk=True,
                target_response_minutes=15,
                requires_human_approval=True,
            ),
            # Rule 3: Any CRITICAL priority case (even standard tier) carries breach risk & requires approval.
            ThresholdSLARule(
                name="standard_critical_priority",
                predicate=lambda _case, triage: triage.priority == CasePriority.CRITICAL,
                sla_breach_risk=True,
                target_response_minutes=30,
                requires_human_approval=True,
            ),
            # Rule 4: HIGH priority cases for Enterprise/VIP require 60-min SLA and human approval.
            ThresholdSLARule(
                name="enterprise_high_priority",
                predicate=lambda case, triage: (
                    case.customer_tier.lower() in {"vip", "enterprise"}
                    and triage.priority == CasePriority.HIGH
                ),
                sla_breach_risk=True,
                target_response_minutes=60,
                requires_human_approval=True,
            ),
            # Rule 5: Standard HIGH priority cases get a 2-hour target without blocking on HITL.
            ThresholdSLARule(
                name="standard_high_priority",
                predicate=lambda _case, triage: triage.priority == CasePriority.HIGH,
                sla_breach_risk=False,
                target_response_minutes=120,
                requires_human_approval=False,
            ),
        ]

    # Public method satisfying `SLAPolicyEngine.evaluate` from `domain/protocols.py`.
    # Evaluates each rule in order and returns the first matching SLADecision object.
    def evaluate(self, case: CaseRecord, triage: TriageResult) -> SLADecision:
        """
        Deterministically evaluates SLA breach risk, target response time, and
        human-approval requirements for a triaged Dynamics 365 case.
        """
        # Iterates through each rule object implementing the SLARule Protocol.
        for rule in self._rules:
            # Calls the rule's `evaluate` method.
            decision = rule.evaluate(case, triage)
            # If the rule matched (returned an SLADecision instead of None), return it immediately.
            if decision is not None:
                return decision

        # Fallback default SLADecision object returned when no specific rule matches
        # (e.g., NORMAL or LOW priority standard-tier cases with high confidence).
        return SLADecision(
            sla_breach_risk=False,
            target_response_minutes=480,  # 8 business hours
            requires_human_approval=False,
            rule_triggered="default_standard_sla",
        )
