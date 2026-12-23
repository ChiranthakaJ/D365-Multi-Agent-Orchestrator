### Quick breakdown of the OOP / SOLID concepts in this file

* **Interface Segregation Principle (ISP):** Rather than one monolithic `FakeServices` class, each port gets its own focused class (`InMemoryTriageClassifier`, `InMemoryResolutionDrafter`, `InMemoryApprovalNotifier`, `InMemoryAuditTracer`) with a single responsibility.
* **Liskov Substitution Principle (LSP):** Every class matches the exact `async`/`sync` method signatures of its corresponding `Protocol` in `domain/protocols.py`, making them drop-in replacements for Azure AI Foundry, Teams webhooks, and OpenTelemetry.
* **Controlled Non-Determinism (ADLC):** `preset_results` lets tests inject exact edge-case outputs (such as low-confidence triage scores) while `fail_on_classify` lets you simulate LLM outages deterministically without spending tokens.
* **Encapsulation via Properties:** Read-only `@property` accessors (`sent_requests`, `events`) return shallow copies so test assertions can inspect captured notifications and audit traces without mutating internal lists.
