### Quick breakdown of the OOP / SOLID concepts in this file

* **Liskov Substitution Principle (LSP):** `InMemoryDataverse` implements the exact same `async` method signatures as the real Dataverse Web API adapter, so `CaseOrchestratorCoordinator` can swap between them without changing a single line of orchestration logic.
* **Interface Segregation Principle (ISP):** Even though one class implements both `CaseReader` and `CaseWriter` for testing convenience, the coordinator still receives them through separate, narrow `Protocol` ports.
* **Immutability:** Because `CaseRecord` is frozen, `update_status()` uses Pydantic's `model_copy(update=...)` to replace the record cleanly instead of mutating state in place.
* **Idempotency & Failure-Mode Testing (ADLC):** Tracking `_processed_keys` simulates real Dataverse duplicate-write protection, while the `fail_on_write` flag lets `pytest` suites verify how the orchestrator handles cloud outages.
* **Encapsulation via Properties:** Read-only `@property` methods (`cases`, `resolution_notes`) return shallow copies so test assertions can inspect state without corrupting the adapter's internal dictionaries.
