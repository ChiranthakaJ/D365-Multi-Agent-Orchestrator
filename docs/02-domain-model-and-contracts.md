# 02 — Domain Model and Contracts

This document explains the core domain layer located in `src/orchestrator/domain/`. Following **Hexagonal Architecture (Ports & Adapters)**, this layer has zero dependencies on FastAPI, Azure AI Foundry, or Microsoft Dataverse—it defines the immutable data shapes, business policies, and abstract contracts that everything else plugs into.

---

## 1. Module Overview

```text
src/orchestrator/domain/
├── schemas.py     # Immutable Pydantic v2 data models (Value Objects & DTOs)
├── policies.py    # Pure business rules (triage, escalation, SLA thresholds)
└── protocols.py   # typing.Protocol port interfaces for external dependencies
```

| File | Architectural Role | Dependencies |
| :--- | :--- | :--- |
| `schemas.py` | Defines validated, immutable data passed between agents, API, and adapters. | `pydantic` (v2) |
| `policies.py` | Encapsulates deterministic decision rules so they stay testable without an LLM. | `schemas.py` |
| `protocols.py` | Declares structural interfaces (ports) implemented by both in-memory fakes and Phase 2 cloud adapters. | `typing.Protocol`, `schemas.py` |

---

## 2. Immutable Schemas (`schemas.py`)

All domain models use **Pydantic v2** with strict validation and immutability (`model_config = ConfigDict(frozen=True)`). Once a message, ticket snapshot, or agent decision is constructed, it cannot be mutated in flight—preventing subtle side effects across multi-agent steps.

### Key Responsibilities

* **Boundary validation:** Rejects malformed payloads immediately before they reach coordinator logic.
* **Explicit typing:** Distinguishes input requests, triage classifications, resolution proposals, and final orchestration outcomes.
* **Auditability:** Because objects are frozen, state transitions produce new instances rather than overwriting prior records, making execution traces easy to log and assert in `pytest`.

---

## 3. Business Policies (`policies.py`)

`policies.py` isolates deterministic enterprise rules from probabilistic LLM outputs. Instead of hoping a prompt always enforces compliance, the orchestrator evaluates explicit policy functions against validated domain objects.

### Typical Policy Responsibilities

* **Escalation gates:** Determining when low confidence, high severity, or sensitive categories must route to a human queue instead of auto-resolving.
* **Priority & SLA mapping:** Mapping ticket attributes to consistent response/resolution tiers.
* **Guardrail enforcement:** Ensuring an agent cannot transition a case to a resolved state unless required criteria are met.

Because policies are pure functions with no I/O, they execute in microseconds and can be verified deterministically during Phase 1 unit testing.

---

## 4. Ports & Contracts (`protocols.py`)

Rather than coupling agents to concrete SDK classes (like `azure-ai-projects` or a Dataverse HTTP client) or using heavy inheritance hierarchies, `protocols.py` uses Python's **`typing.Protocol`** (structural subtyping / Dependency Inversion Principle).

### Core Port Boundaries

* **LLM / Agent Reasoning Port:** Defines the method signatures required by `triage_agent` and `resolution_agent` to generate structured classifications and drafts.
* **Dataverse Repository Port:** Defines CRUD/lookup operations for case records, notes, and status updates without exposing OData queries or authentication tokens to the domain.

### Why `typing.Protocol`?

| Benefit | Impact on Phase 1 → Phase 2 |
| :--- | :--- |
| **Zero runtime coupling** | Test fakes in `tests/in_memory/` don't need to inherit from cloud SDK base classes. |
| **Swappable adapters** | `coordinator.py` accepts any object matching the protocol—swap `InMemoryDataverse` for `DataverseAdapter` at startup with zero domain edits. |
| **Static type safety** | Type checkers (mypy/pyright/IDE) verify contract compliance before code ever runs. |

---

## 5. How the Layers Connect

```text
[ FastAPI (api/app.py) ]
          │
          ▼
[ Coordinator & Agents (agents/) ]
          │  depends only on
          ▼
[ Domain Layer (schemas, policies, protocols) ]
          ▲  implemented by
          ├──────────────────────────┐
          │                          │
[ tests/in_memory/* ]      [ src/orchestrator/adapters/* ]
  (Phase 1: Local)           (Phase 2: Dataverse & Foundry)
```

---

## Next Document

* [03 — Agent Orchestration and Routing](03-agent-orchestration-and-routing.md)