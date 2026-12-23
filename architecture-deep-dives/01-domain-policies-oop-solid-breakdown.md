### Quick breakdown of the OOP / SOLID concepts in this file

* **Protocols (Interfaces):** `SLARule` acts as a structural interface—any class with an `evaluate(case, triage) -> SLADecision | None` method plugs right in without inheritance.
* **Classes vs. Objects:** `ThresholdSLARule` and `DefaultSLAPolicyEngine` are the classes (blueprints); each rule inside `_build_default_rules()` (like `low_triage_confidence_guardrail`) is an **object** (instance) of `ThresholdSLARule`.
* **Properties:** `name`, `predicate`, `sla_breach_risk`, `target_response_minutes`, and `requires_human_approval` are immutable dataclass attributes, while `confidence_threshold` is a read-only `@property` method.
* **Open/Closed Principle:** To add a new SLA rule later (e.g., for a specific Dynamics 365 product category), you simply pass a new `SLARule` object into `DefaultSLAPolicyEngine(rules=[...])` without touching the engine's `evaluate()` loop.
