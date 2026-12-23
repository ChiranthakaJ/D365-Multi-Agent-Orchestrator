### Quick breakdown of the OOP / SOLID / Testing concepts in `test_api.py`

* **Hexagonal Test Pyramid Separation:** `test_coordinator.py` verifies domain orchestration logic directly, while `test_api.py` verifies the *HTTP driving adapter*—routing, status codes (`200`, `201`, `404`, `422`), JSON serialization, and error translation—without duplicating business-rule unit tests.
* **Dependency Inversion Principle (DIP) via `dependency_overrides`:** Using FastAPI's `app.dependency_overrides[get_coordinator]`, the test suite swaps out the coordinator's dependencies cleanly at the API boundary. Even after live **M365/Dataverse** and **Azure AI Foundry (`gpt-5-mini`)** adapters are wired into `app.py`, `test_api.py` stays 100% deterministic, instant, and zero-cost.
* **Isolated Test Fixtures (`yield` + Teardown):** Clearing `_default_dataverse` before each test and calling `app.dependency_overrides.clear()` after `yield` guarantees zero cross-test state pollution.
* **Contract & Guardrail Verification:**
  * `test_create_case_missing_required_fields_returns_422` proves Pydantic v2 rejects malformed inbound JSON before it reaches the domain layer.
  * `test_orchestrate_missing_case_returns_404` proves domain exceptions (`CaseNotFoundError`) translate cleanly into standard HTTP semantics (`404 Not Found`).
  * `test_orchestrate_is_idempotent_over_http` verifies duplicate HTTP POST requests safely trigger `idempotency_skip`.
