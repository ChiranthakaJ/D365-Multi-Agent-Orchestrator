# 04 — Testing and Local-First Strategy

This document explains the **Local-First, Cloud-Second** testing strategy used in `D365-Multi-Agent-Orchestrator`. Because the domain and orchestration layers depend only on `typing.Protocol` ports, the entire multi-agent workflow can be executed, verified, and debugged locally in milliseconds—with zero Azure credentials, zero Dataverse API calls, and zero LLM token spend.

---

## 1. Test Directory Structure

```text
tests/
├── in_memory/                   # Phase 1 in-memory fake adapters
│   ├── in_memory_dataverse.py   # Fake CaseReader, CaseWriter, ApprovalNotifier & AuditTracer
│   └── in_memory_llm.py         # Fake TriageClassifier & ResolutionDrafter
├── unit/                        # Deterministic unit tests (12/12 passing)
│   ├── test_api.py              # FastAPI endpoint & HTTP contract tests
│   └── test_coordinator.py      # Coordinator routing, policy, idempotency & error tests
└── evals/                       # Reserved for Phase 2 live agent quality evaluations
```

---

## 2. Why Local-First?

| Dimension | Local-First (Phase 1) | Cloud-Only Testing |
| :--- | :--- | :--- |
| **Execution Speed** | Sub-second (`pytest` runs 12 tests instantly) | Seconds to minutes per run (network + LLM latency) |
| **Cost** | \$0.00 (no token usage) | Ongoing Azure AI Foundry / OpenAI charges |
| **Determinism** | 100% repeatable outcomes for CI/CD | Non-deterministic LLM outputs cause flaky tests |
| **Failure Isolation** | Bugs point directly to domain or coordinator logic | Hard to separate prompt drift, auth issues, or code bugs |

By locking down business logic with fast, deterministic fakes in Phase 1, Phase 2 integration testing can focus exclusively on adapter contracts, authentication, OData queries, and prompt quality.

---

## 3. In-Memory Fake Adapters (`tests/in_memory/`)

Rather than scattering fragile `unittest.mock` patches across every test, the repository provides lightweight, stateful in-memory implementations of each domain port.

### `in_memory_dataverse.py`

Implements the Dataverse and observability ports using plain Python collections:

* **`CaseReader` / `CaseWriter`:** Stores case records and saved outcomes in an in-memory dictionary so tests can seed cases before a run and inspect final persisted state afterward.
* **`ApprovalNotifier`:** Records dispatched human-in-the-loop (HITL) notifications for assertions.
* **`AuditTracer`:** Captures structured trace events emitted during orchestration.
* **Fault Injection:** Supports simulating missing cases or write failures to verify explicit error handling.

### `in_memory_llm.py`

Implements the AI reasoning ports deterministically:

* **`TriageClassifier`:** Returns configurable category, priority, and confidence scores without calling an LLM.
* **`ResolutionDrafter`:** Returns deterministic draft replies or escalation summaries matching the active routing branch.

---

## 4. Unit Test Coverage (`tests/unit/`)

The Phase 1 suite (**12 passing tests**) validates both the HTTP boundary and core orchestration logic:

### `test_coordinator.py`

* Standard case auto-resolution happy path (high confidence, non-VIP).
* Mandatory escalation for **VIP accounts** regardless of model confidence.
* **Low-confidence HITL routing** triggering `ApprovalNotifier`.
* **Idempotency** check ensuring already-processed cases are not reprocessed.
* **Missing case** handling (returns clean failure without crashing).
* **Write failure** handling (`CaseWriter` errors are surfaced and traced, never swallowed).
* Verification of structured **audit events** across execution paths.

### `test_api.py`

* Health/readiness endpoint verification.
* `POST /cases/{case_id}/orchestrate` happy path response schema.
* Proper HTTP error mapping (e.g., `404` for unknown cases).
* Request/response contract validation via Pydantic v2.

---

## 5. Running Tests & the Local API

From the repository root with your virtual environment activated:

### Run the Unit Test Suite

```bash
pytest -v
```

### Run the FastAPI Server Locally

```bash
uvicorn orchestrator.api.app:app --reload
```

Once running, open the interactive Swagger UI at `http://127.0.0.1:8000/docs` to trigger orchestration endpoints against the in-memory adapters.

---

## 6. Preparing for Phase 2 Evaluations (`tests/evals/`)

The `tests/evals/` directory is intentionally reserved for **Phase 2 Cloud Integration**, where deterministic unit tests will be complemented by LLM evaluation suites:

* **Triage accuracy & calibration** against labeled D365 case datasets.
* **Groundedness & tone checks** on drafted customer responses.
* **Policy compliance checks** confirming live model outputs never bypass `SLAPolicyEngine`.

---

## Related Documentation

* [01 — Hexagonal Architecture](01-hexagonal-architecture.md)
* [02 — Domain Model and Contracts](02-domain-model-and-contracts.md)
* [03 — Agent Orchestration and Routing](03-agent-orchestration-and-routing.md)
* [Local-First, Cloud-Second Strategy Diagram](../diagrams/03-local-first-cloud-second-strategy-diagram.md)

## Next Document

* [05 — Phase 2 Cloud Migration Guide](05-phase2-cloud-migration-guide.md)