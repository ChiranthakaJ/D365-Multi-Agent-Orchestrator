### Quick breakdown of the OOP / SOLID / ADLC concepts in this file

* **Zero-Cloud Composition Root (DIP + LSP):** `_build_coordinator()` wires the exact same `CaseOrchestratorCoordinator` used in production to `InMemoryDataverse` and `in_memory_llm.py` stubs—proving the orchestration layer has zero hidden cloud dependencies.
* **ADLC Guardrail Verification:** `test_low_confidence_triage_triggers_human_approval_guardrail` proves that uncertain LLM outputs (`confidence=0.42`) are deterministically caught by the SLA policy engine before any autonomous action occurs.
* **Idempotency Verification:** `test_already_resolved_case_is_skipped_idempotently` verifies that duplicate triggers never re-run LLM calls, duplicate resolution notes, or spam Teams/email approval notifications.
* **Failure-Mode Testing:** Using `CaseNotFoundError` and `dataverse.fail_on_write = True` verifies that missing records and simulated cloud outages fail loudly and predictably.
