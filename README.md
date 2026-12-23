# D365 Multi-Agent Orchestrator

A **Hexagonal (Ports & Adapters)** multi-agent orchestration service for **Dynamics 365 / Dataverse** case management, built with Python, FastAPI, and Pydantic v2.

> **Status:** `Phase 1 Complete` — Core orchestration loop, standalone `TriageAgent` & `ResolutionAgent`, deterministic SLA guardrails, FastAPI API layer, and in-memory adapters verified (**12/12 unit tests passing**).

---

## Architecture Overview

The orchestrator strictly separates **pure domain logic** from **external cloud/LLM adapters** using narrow Python `Protocol` ports. This enables a **Local-First, Cloud-Second** workflow:

* **Phase 1 (Current):** Runs 100% locally using in-memory adapters—zero Azure credentials or LLM spend required to develop and verify the full triage-to-resolution workflow.
* **Phase 2 (Planned):** Swaps in **Microsoft Foundry Agents**, **Copilot Studio**, **Dataverse**, **Microsoft Teams**, and **OpenTelemetry / Azure Monitor** adapters behind the exact same `Protocol` contracts—no changes to `coordinator.py` or domain schemas required.

### Adapter Matrix (Phase 1 vs. Phase 2)

| Protocol Port | Responsibility | Phase 1 (Implemented — Local) | Phase 2 (Planned — Cloud / Agentic) |
| :--- | :--- | :--- | :--- |
| `CaseReader` | Fetch `CaseRecord` entities | `InMemoryDataverse` | Dataverse Web API Adapter |
| `CaseWriter` | Save resolution notes & update status | `InMemoryDataverse` | Dataverse Web API Adapter |
| `TriageClassifier` | Classify intent, priority & confidence | `InMemoryTriageClassifier` | Microsoft Foundry Triage Agent |
| `ResolutionDrafter` | Draft customer replies & escalations | `InMemoryResolutionDrafter` | Microsoft Foundry Resolution Agent |
| `SLAPolicyEngine` | Enforce VIP & low-confidence guardrails | Deterministic Python Engine | Deterministic Python Engine (unchanged) |
| `ApprovalNotifier` | Route human-in-the-loop (HITL) approvals | `InMemoryApprovalNotifier` | Teams Webhook / Copilot Studio |
| `AuditTracer` | Emit structured observability events | `InMemoryAuditTracer` | Azure Monitor / OpenTelemetry |

### Diagrams & Deep Dives

* [Hexagonal Architecture Diagram](diagrams/01-hexagonal-architecture-diagram.md)
* [Orchestration Sequence Diagram](diagrams/02-orchestration-sequence-diagram.md)
* [Local-First, Cloud-Second Strategy Diagram](diagrams/03-local-first-cloud-second-strategy-diagram.md)
* Detailed breakdowns in `docs/` and `architecture-deep-dives/`

---

## Project Structure

## Project Structure

```text
D365-Multi-Agent-Orchestrator/
├── src/
│   └── orchestrator/
│       ├── domain/                  # Immutable Pydantic v2 schemas, policies & Protocol ports
│       │   ├── policies.py
│       │   ├── protocols.py
│       │   └── schemas.py
│       ├── agents/                  # Coordinator & standalone specialist agents
│       │   ├── coordinator.py
│       │   ├── resolution_agent.py
│       │   └── triage_agent.py
│       ├── adapters/                # Phase 2 cloud adapter placeholders (Dataverse & Foundry)
│       │   ├── dataverse.py
│       │   └── foundry_llm.py
│       └── api/                     # FastAPI delivery layer
│           └── app.py
├── tests/
│   ├── in_memory/                   # Phase 1 in-memory fake adapters
│   │   ├── in_memory_dataverse.py
│   │   └── in_memory_llm.py
│   ├── unit/                        # Unit tests for API & coordinator (12/12 passing)
│   │   ├── test_api.py
│   │   └── test_coordinator.py
│   └── evals/                       # Reserved for Phase 2 agent evaluations
├── diagrams/                        # Mermaid architecture & sequence diagrams
│   ├── 01-hexagonal-architecture-diagram.md
│   ├── 02-orchestration-sequence-diagram.md
│   └── 03-local-first-cloud-second-strategy-diagram.md
├── docs/                            # High-level architecture documentation
│   └── 01-hexagonal-architecture.md
├── architecture-deep-dives/         # Numbered OOP/SOLID & config deep-dive guides (01–10)
├── .gitignore
├── pyproject.toml
└── README.md
```

---

## Quickstart

### Phase 1: Local Development (No Azure Required)

1. **Create and activate a virtual environment**

   ```powershell
   python -m venv .venv
   .\.venv\Scripts\Activate.ps1
   ```

2. **Install dependencies**

   ```powershell
   pip install -e ".[dev]"
   ```

3. **Run the unit test suite**

   ```powershell
   pytest -v
   ```

   Expected output: `12 passed` (covering health checks, case creation, VIP escalation, low-confidence HITL guardrail, idempotency, missing cases, and Dataverse write-failure handling).

4. **Start the FastAPI server**

   ```powershell
   uvicorn orchestrator.api.app:app --reload
   ```

   Interactive OpenAPI docs are available at `http://127.0.0.1:8000/docs`.

---

### Phase 2: Cloud Integration (Upcoming)

Phase 2 will wire the existing `Protocol` ports to live Azure and Power Platform services:

* **Microsoft Foundry Agents** for `TriageClassifier` and `ResolutionDrafter`
* **Copilot Studio** & **Microsoft Teams** for human-in-the-loop approval flows
* **Dynamics 365 / Dataverse** for `CaseReader` and `CaseWriter`
* **Environment template:** Copy `.env.example` to `.env` (already ignored by `.gitignore`) once cloud adapter configuration is added.

---

## License

MIT