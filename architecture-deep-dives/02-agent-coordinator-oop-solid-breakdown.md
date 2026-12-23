### Quick breakdown of the OOP / SOLID concepts in this file

* **Dependency Inversion Principle (DIP):** `CaseOrchestratorCoordinator` depends strictly on narrow `typing.Protocol` interfaces (`CaseReader`, `CaseWriter`, `TriageClassifier`, `SLAPolicyEngine`, `ResolutionDrafter`, `ApprovalNotifier`, `AuditTracer`) rather than concrete Dataverse or Azure AI Foundry SDKs.
* **Interface Segregation Principle (ISP):** Reading (`CaseReader`) and writing (`CaseWriter`) are separated into distinct ports, and each collaborator exposes only the exact method the coordinator needs.
* **Constructor Dependency Injection (DI):** All seven collaborator objects are passed into `__init__`, making it trivial to swap production `adapters/` for `tests/in_memory/` stubs during `pytest` runs.
* **Deterministic-First & Idempotency (ADLC):** The coordinator checks `case.status` before calling the LLM to prevent duplicate work, and delegates approval/SLA gating exclusively to the deterministic `SLAPolicyEngine`.
* **Fail Fast:** Missing cases immediately raise a domain-specific `CaseNotFoundError` rather than letting `None` propagate through downstream agent calls.
