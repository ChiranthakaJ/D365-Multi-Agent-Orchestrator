# D365 Multi-Agent Orchestrator

A **Hexagonal (Ports & Adapters)** multi-agent orchestration service for **Dynamics 365 / Dataverse** case management, built with Python 3.14, FastAPI, and Pydantic v2.

> **Status:** `Phase 1 Complete` — Core orchestration loop, composition root (`container.py`), settings validation (`config.py`), standalone `TriageAgent` & `ResolutionAgent`, deterministic SLA guardrails, FastAPI API layer, and offline unit verification for both Phase 1 mocks and Phase 2 live adapters (**32/32 unit tests passing**).

---

## Table of Contents

- [D365 Multi-Agent Orchestrator](#d365-multi-agent-orchestrator)
  - [Table of Contents](#table-of-contents)
  - [Architecture Overview](#architecture-overview)
    - [Adapter Matrix (Phase 1 vs. Phase 2)](#adapter-matrix-phase-1-vs-phase-2)
  - [Documentation](#documentation)
      - [Architecture Documentation (`docs/`)](#architecture-documentation-docs)
      - [Diagrams (`diagrams/`)](#diagrams-diagrams)
      - [Deep Dives (`architecture-deep-dives/`)](#deep-dives-architecture-deep-dives)
      - [Guides (`guides/`)](#guides-guides)
  - [Verification \& Live Demos](#verification--live-demos)
    - [Local API Verification (Phase 1)](#local-api-verification-phase-1)
    - [Live Verification - `LIVE-001` (Phase 2)](#live-verification---live-001-phase-2)
  - [Project Structure](#project-structure)
  - [Testing \& Architecture Verification](#testing--architecture-verification)
    - [Test Suite Breakdown](#test-suite-breakdown)
    - [Run Locally \& Export Logs](#run-locally--export-logs)
  - [Quickstart](#quickstart)
    - [Phase 1: Local Development (No Azure Required)](#phase-1-local-development-no-azure-required)
    - [Phase 2: Cloud Integration (Upcoming)](#phase-2-cloud-integration-upcoming)
  - [License](#license)

---

## Architecture Overview

The orchestrator strictly separates **pure domain logic** from **external cloud/LLM adapters** using narrow Python `Protocol` ports. This enables a **Local-First, Cloud-Second** workflow:

* **Phase 1 (Current):** Runs 100% locally using in-memory adapters—zero Azure credentials or LLM spend required to develop and verify the full triage-to-resolution workflow.
* **Phase 2 (Ready to Wire):** Swaps in **Microsoft Foundry Agents**, **Copilot Studio**, **Dataverse**, **Microsoft Teams**, and **OpenTelemetry / Azure Monitor** adapters behind the exact same `Protocol` contracts via the composition root (`container.py`)—no changes to `coordinator.py` or domain schemas required.

### Adapter Matrix (Phase 1 vs. Phase 2)

| Protocol Port | Responsibility | Phase 1 (Local / Mock) | Phase 2 (Cloud / Agentic) |
| :--- | :--- | :--- | :--- |
| `CaseReader` | Fetch `CaseRecord` entities | `InMemoryDataverse` | Dataverse Web API Adapter (`dataverse.py`) |
| `CaseWriter` | Save resolution notes & update status | `InMemoryDataverse` | Dataverse Web API Adapter (`dataverse.py`) |
| `TriageClassifier` | Classify intent, priority & confidence | `InMemoryTriageClassifier` / `mock_llm.py` | Microsoft Foundry Triage Agent (`foundry_llm.py`) |
| `ResolutionDrafter` | Draft customer replies & escalations | `InMemoryResolutionDrafter` / `mock_llm.py` | Microsoft Foundry Resolution Agent (`foundry_llm.py`) |
| `SLAPolicyEngine` | Enforce VIP & low-confidence guardrails | Deterministic Python Engine | Deterministic Python Engine (unchanged) |
| `ApprovalNotifier` | Route human-in-the-loop (HITL) approvals | `InMemoryApprovalNotifier` | Teams Webhook / Copilot Studio |
| `AuditTracer` | Emit structured observability events | `InMemoryAuditTracer` | Azure Monitor / OpenTelemetry |

---

## Documentation

#### Architecture Documentation (`docs/`)

* [01 — Hexagonal Architecture](docs/01-hexagonal-architecture.md)
* [02 — Domain Model and Contracts](docs/02-domain-model-and-contracts.md)
* [03 — Agent Orchestration and Routing](docs/03-agent-orchestration-and-routing.md)
* [04 — Testing and Local-First Strategy](docs/04-testing-and-local-first-strategy.md)
* [05 — Phase 2 Cloud Migration Guide](docs/05-phase2-cloud-migration-guide.md)
* [06 — Composition Root Architecture](docs/06-composition-root-architecture.md)

#### Diagrams (`diagrams/`)

* [01 — Hexagonal Architecture Diagram](diagrams/01-hexagonal-architecture-diagram.md)
* [02 — Orchestration Sequence Diagram](diagrams/02-orchestration-sequence-diagram.md)
* [03 — Local-First, Cloud-Second Strategy Diagram](diagrams/03-local-first-cloud-second-strategy-diagram.md)
* [04 — Composition Root Architecture Diagram](diagrams/04-composition-root-architecture-diagram.md)

#### Deep Dives (`architecture-deep-dives/`)

* [01 — Domain Policies OOP/SOLID Breakdown](architecture-deep-dives/01-domain-policies-oop-solid-breakdown.md)
* [02 — Agent Coordinator OOP/SOLID Breakdown](architecture-deep-dives/02-agent-coordinator-oop-solid-breakdown.md)
* [03 — In-Memory Dataverse OOP/SOLID Breakdown](architecture-deep-dives/03-in-memory-dataverse-oop-solid-breakdown.md)
* [04 — In-Memory LLM OOP/SOLID Breakdown](architecture-deep-dives/04-in-memory-llm-oop-solid-breakdown.md)
* [05 — Unit Test Coordinator Breakdown](architecture-deep-dives/05-unit-test-coordinator-breakdown.md)
* [06 — Domain Protocols OOP/SOLID Breakdown](architecture-deep-dives/06-domain-protocols-oop-solid-breakdown.md)
* [07 — Domain Schemas OOP/SOLID Breakdown](architecture-deep-dives/07-domain-schemas-oop-solid-breakdown.md)
* [08 — `pyproject.toml` Configuration](architecture-deep-dives/08-pyproject-toml-config.md)
* [09 — API Delivery Layer OOP/SOLID Breakdown](architecture-deep-dives/09-api-delivery-layer-oop-solid-breakdown.md)
* [10 — API Tests OOP/SOLID Breakdown](architecture-deep-dives/10-api-tests-oop-solid-breakdown.md)

#### Guides (`guides/`)

| Guide | Description |
| :--- | :--- |
| [01 — Local Testing & Tooling Guide (`pytest` & `uvicorn`)](guides/01-local-testing-and-tooling-guide.md) | Environment setup, running the `pytest` unit suite, and starting the local FastAPI server. |
| [02 — Local Troubleshooting Guide](guides/02-local-troubleshooting-guide.md) | Fixes for `ModuleNotFoundError` (`src/` layout), VS Code virtual environment warnings, and log capture. |
| [03 — API Verification & Endpoints Guide](guides/03-api-verification-and-endpoints-guide.md) | Visual verification of Swagger UI, ReDoc, health check, and OpenAPI schema endpoints. |
| [04 — Phase 1 E2E Verification Guide](guides/04-phase1-e2e-verification-guide.md) | Step-by-step Swagger UI walkthrough covering health check, auto-resolve (`CASE-1001`), VIP/HITL escalation (`CASE-2002`), idempotency, and `404` handling (`CASE-3003`). |

---

## Verification & Live Demos

### Local API Verification (Phase 1)

Once `uvicorn orchestrator.api.app:app --reload` is running, the hexagonal delivery layer exposes interactive documentation and health monitoring at `http://127.0.0.1:8000`:

| View | Endpoint | Preview |
| :--- | :--- | :--- |
| **Swagger UI (Interactive)** | [`/docs`](http://127.0.0.1:8000/docs) | ![Swagger UI](screenshots/guides/Swagger-UI-Interactive-Testing.png) |
| **ReDoc (Read-Only)** | [`/redoc`](http://127.0.0.1:8000/redoc) | ![ReDoc Documentation](screenshots/guides/ReDoc-Read-Only-Documentation.png) |
| **Health Check** | [`/health`](http://127.0.0.1:8000/health) | ![Health Check](screenshots/guides/Health-Check.png) |
| **OpenAPI Schema** | [`/openapi.json`](http://127.0.0.1:8000/openapi.json) | ![OpenAPI Schema JSON](screenshots/guides/OpenAPI-Schema-JSON.png) |

For full endpoint details and request/response walkthroughs, see the [API Verification & Endpoints Guide](guides/03-api-verification-and-endpoints-guide.md).

---

### Live Verification - `LIVE-001` (Phase 2)

End-to-end verification of an enterprise critical outage case (`LIVE-001`) through the FastAPI delivery layer and live adapters:

| Step | Endpoint / Source | Status | Preview |
| :--- | :--- | :---: | :--- |
| **1. Server Traffic** | `uvicorn` live console | `200 / 201` | ![Uvicorn Live Output](screenshots/testing/01-uvicorn-live-output.png) |
| **2. Health Probe** | `GET /health` | `200 OK` | ![Swagger Health 200](screenshots/testing/02-swagger-operations-200.png) |
| **3. Create Case** | `POST /cases` (`LIVE-001`) | `201 Created` | ![Swagger Create Case 201](screenshots/testing/03-swagger-cases-201.png) |
| **4. Orchestrate Case** | `POST /cases/LIVE-001/orchestrate` | `200 OK` | ![Swagger Orchestrate 200](screenshots/testing/04-swagger-orchestrate-200.png) |

---

## Project Structure

```text
D365-Multi-Agent-Orchestrator/
├── src/
│   └── orchestrator/
│       ├── __init__.py
│       ├── config.py                                     # Pydantic Settings & environment validation
│       ├── container.py                                  # Composition root (DI wiring for mocks & live adapters)
│       ├── adapters/                                     # Cloud & mock adapters
│       │   ├── __init__.py
│       │   ├── dataverse.py                              # Dataverse Web API OData v4 client
│       │   ├── foundry_llm.py                            # Microsoft Foundry LLM adapter
│       │   └── mock_llm.py                               # Deterministic mock LLM adapter
│       ├── agents/                                       # Coordinator & standalone specialist agents
│       │   ├── __init__.py
│       │   ├── coordinator.py
│       │   ├── resolution_agent.py
│       │   └── triage_agent.py
│       ├── api/                                          # FastAPI delivery layer
│       │   ├── __init__.py
│       │   └── app.py
│       └── domain/                                       # Immutable Pydantic v2 schemas, policies & Protocol ports
│           ├── __init__.py
│           ├── policies.py
│           ├── protocols.py
│           └── schemas.py
|
├── tests/
│   ├── evals/                                            # Reserved for Phase 2 agent evaluations
│   ├── in_memory/                                        # Phase 1 in-memory fake adapters
│   │   ├── in_memory_dataverse.py
│   │   └── in_memory_llm.py
│   └── unit/                                             # Offline unit test suite (32/32 passing)
│       ├── test_api.py
│       ├── test_container.py
│       ├── test_coordinator.py
│       ├── test_dataverse.py
│       └── test_foundry_llm.py
|
├── architecture-deep-dives/                              # Numbered OOP/SOLID & config deep-dive guides (01–10)
│   ├── 01-domain-policies-oop-solid-breakdown.md
│   ├── 02-agent-coordinator-oop-solid-breakdown.md
│   ├── 03-in-memory-dataverse-oop-solid-breakdown.md
│   ├── 04-in-memory-llm-oop-solid-breakdown.md
│   ├── 05-unit-test-coordinator-breakdown.md
│   ├── 06-domain-protocols-oop-solid-breakdown.md
│   ├── 07-domain-schemas-oop-solid-breakdown.md
│   ├── 08-pyproject-toml-config.md
│   ├── 09-api-delivery-layer-oop-solid-breakdown.md
│   └── 10-api-tests-oop-solid-breakdown.md
|
├── diagrams/                                             # Mermaid architecture & sequence diagrams (01–04)
│   ├── 01-hexagonal-architecture-diagram.md
│   ├── 02-orchestration-sequence-diagram.md
│   ├── 03-local-first-cloud-second-strategy-diagram.md
│   └── 04-composition-root-architecture-diagram.md
|
├── docs/                                                 # High-level architecture documentation (01–06)
│   ├── 01-hexagonal-architecture.md
│   ├── 02-domain-model-and-contracts.md
│   ├── 03-agent-orchestration-and-routing.md
│   ├── 04-testing-and-local-first-strategy.md
│   ├── 05-phase2-cloud-migration-guide.md
│   ├── 06-composition-root-architecture.md
│   └── tree.txt
|
├── guides/                                               # Developer & local tooling guides (01–04)
│   ├── 01-local-testing-and-tooling-guide.md
│   ├── 02-local-troubleshooting-guide.md
│   ├── 03-api-verification-and-endpoints-guide.md
│   └── 04-phase1-e2e-verification-guide.md
|
├── logs/  
|                                               # Captured pytest & uvicorn verification logs
├── samples/                                              # Reference scripts & listings
│   └── Python Scripts List.txt
|
├── screenshots/
│   ├── guides/                                           # Swagger UI, ReDoc, E2E verification & tooling captures
│   │   ├── Health-Check.png
│   │   ├── OpenAPI-Schema-JSON.png
│   │   ├── Phase1-TestA-Create-CASE-1001.png
│   │   ├── Phase1-TestA-Orchestrate-CASE-1001.png
│   │   ├── Phase1-TestB-Create-CASE-2002.png
│   │   ├── Phase1-TestB-Orchestrate-CASE-2002.png
│   │   ├── Phase1-TestC-Idempotency-CASE-2002.png
│   │   ├── Phase1-TestD-Missing-Case-404.png
│   │   ├── ReDoc-Read-Only-Documentation.png
│   │   ├── Swagger-UI-Health-Check.png
│   │   ├── Swagger-UI-Interactive-Testing.png
│   │   └── You-may-have-installed-Python-packages-into-your-global-environment.png
|
│   └── testing/                                          # Test suite verification screenshots
│       ├── All-32-Unit Test-Results.png
│       ├── 01-uvicorn-live-output.png
│       ├── 02-swagger-operations-200.png
│       ├── 03-swagger-cases-201.png
│       └── 04-swagger-orchestrate-200.png
|
├── .env.example
├── .gitignore
├── LICENSE
├── pyproject.toml
└── README.md
```

---

## Testing & Architecture Verification

All **32 offline unit tests** across the delivery layer, composition root, orchestration coordinator, Dataverse adapter, and Microsoft Foundry LLM adapter pass cleanly with zero external cloud calls required (`32 passed, 1 warning in 2.92s`).

![All 32 Unit Test Results](screenshots/testing/All-32-Unit%20Test-Results.png)

### Test Suite Breakdown

| Test Module | Tests | Status | What Is Verified |
| :--- | :---: | :---: | :--- |
| `tests/unit/test_api.py` | 6 | PASSED | `/health` probe, `POST /cases` (201/422), VIP escalation routing, HTTP idempotency, and `CaseNotFoundError` → HTTP 404 translation via `_container` |
| `tests/unit/test_container.py` | 5 | PASSED | Zero-config Phase 1 mock defaults, custom mock overrides, Phase 2 live adapter wiring, and credential fail-fast `ValueError` guards |
| `tests/unit/test_coordinator.py` | 6 | PASSED | Standard auto-resolve, VIP/critical HITL routing, low-confidence guardrail, idempotency skip, missing case errors, and write-failure propagation |
| `tests/unit/test_dataverse.py` | 10 | PASSED | `InMemoryDataverse` CRUD/idempotency, `DataverseClient` OData v4 mapping, 404 handling, `PATCH` idempotency headers, annotation binding, and live-mode fail-fast guards |
| `tests/unit/test_foundry_llm.py` | 5 | PASSED | JSON schema parsing, invalid confidence rejection, HITL `approved=False` enforcement, credential fail-fast guards, and live adapter factory wiring |
| **Total** | **32** | **PASSED** | **100% offline verification across Phase 1 mocks and Phase 2 live wiring** |

> **Note:** The single `StarletteDeprecationWarning` (`Using httpx with starlette.testclient is deprecated`) originates inside `fastapi/testclient.py`, not application code, and does not affect test execution or runtime behavior.

### Run Locally & Export Logs

```powershell
pytest tests/unit/ -v *>&1 | Tee-Object -FilePath "logs\all_unit_tests.txt"
```

---

## Quickstart

### Phase 1: Local Development (No Azure Required)

1. **Create and activate a virtual environment**

   ```powershell
   python -m venv .venv
   .\.venv\Scripts\Activate.ps1
   ```

2. **Install dependencies (editable mode with dev tools)**

   ```powershell
   pip install -e ".[dev]"
   ```

3. **Run the unit test suite**

   ```powershell
   pytest -v
   ```

   Expected output: `32 passed` across API, composition root, coordinator, Dataverse adapter, and Foundry LLM adapter unit suites.

4. **Start the FastAPI server**

   ```powershell
   uvicorn orchestrator.api.app:app --reload
   ```

   Interactive OpenAPI docs are available at `http://127.0.0.1:8000/docs`.

---

### Phase 2: Cloud Integration (Upcoming)

Phase 2 wires the existing `Protocol` ports in `container.py` to live Azure and Power Platform services:

* **Microsoft Foundry Agents** via `src/orchestrator/adapters/foundry_llm.py` (`TriageClassifier` and `ResolutionDrafter`)
* **Copilot Studio & Microsoft Teams** for human-in-the-loop approval flows
* **Dynamics 365 / Dataverse** via `src/orchestrator/adapters/dataverse.py` (`CaseReader` and `CaseWriter`)
* **Environment template:** Copy `.env.example` to `.env` (already ignored by `.gitignore`) and populate your live tenant/endpoint credentials.

---

## License

MIT — see [LICENSE](LICENSE) for details.