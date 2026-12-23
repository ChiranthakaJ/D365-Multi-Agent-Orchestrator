# 03 — Agent Orchestration and Routing

This document describes the orchestration layer located in `src/orchestrator/agents/`. It explains how `CaseOrchestratorCoordinator` coordinates specialist agents, enforces deterministic SLA and human-in-the-loop (HITL) policies, and manages state transitions without coupling to external cloud SDKs or delivery frameworks.

---

## 1. Module Overview

```text
src/orchestrator/agents/
├── coordinator.py        # Orchestrates end-to-end case workflow & policy enforcement
├── triage_agent.py       # Standalone specialist agent for intent, priority & confidence
└── resolution_agent.py   # Standalone specialist agent for drafting replies & escalations
```

| File | Responsibility | Depends On |
| :--- | :--- | :--- |
| `coordinator.py` | Drives the full triage → policy check → resolution/escalation → write-back loop and handles idempotency & failures. | `domain.schemas`, `domain.policies`, `domain.protocols` |
| `triage_agent.py` | Wraps the `TriageClassifier` port to produce validated triage classifications. | `domain.schemas`, `domain.protocols` |
| `resolution_agent.py` | Wraps the `ResolutionDrafter` port to draft customer replies or internal escalation summaries. | `domain.schemas`, `domain.protocols` |

---

## 2. End-to-End Orchestration Flow

When an orchestration request arrives (e.g., via `POST /cases/{case_id}/orchestrate` in `api/app.py`), `CaseOrchestratorCoordinator` executes a predictable, deterministic pipeline:

```text
1. Fetch Case         ──► CaseReader.get_case(case_id)
2. Guard: Missing?    ──► Return error / 404 if case does not exist
3. Guard: Idempotent? ──► Skip reprocessing if case is already resolved/escalated
4. Triage             ──► TriageAgent.classify(case)  [via TriageClassifier port]
5. Policy Evaluation  ──► SLAPolicyEngine evaluates VIP status & confidence threshold
6. Branch & Draft     ──► ResolutionAgent.draft(case, triage, decision)
   ├── Auto-Resolve   ──► Draft customer-facing response
   └── Escalate/HITL  ──► Draft escalation note + notify ApprovalNotifier
7. Persist Outcome    ──► CaseWriter.save_outcome(...)
8. Emit Audit Events  ──► AuditTracer records structured trace for every step
```

---

## 3. Routing & Policy Guardrails

Rather than letting an LLM decide whether it is allowed to close a case, **routing authority belongs strictly to the coordinator and `SLAPolicyEngine`**:

| Condition | Routing Outcome | Why It Matters |
| :--- | :--- | :--- |
| **VIP Account Flag** | Mandatory escalation / high-priority review | Prevents automated closure of high-value customer cases without human oversight. |
| **Low Triage Confidence** | Human-in-the-loop (HITL) approval via `ApprovalNotifier` | Contains hallucination and misclassification risk when model certainty falls below the policy threshold. |
| **Standard Case + High Confidence** | Auto-draft resolution & update case state | Maximizes deflection on routine inquiries while maintaining a full audit trail. |
| **Already Processed (Idempotency)** | No-op / return existing outcome | Protects against duplicate webhook deliveries or repeated API retries. |
| **Persistence Failure (`CaseWriter`)** | Fail explicitly & trace error | Ensures callers never receive a false success response when Dataverse writes fail. |

---

## 4. Specialist Agent Design

Each specialist agent is intentionally narrow and single-purpose (Single Responsibility Principle):

### `TriageAgent` (`triage_agent.py`)

* Accepts an immutable `CaseRecord`.
* Delegates classification to the injected `TriageClassifier` protocol.
* Returns a validated, immutable triage result containing intent/category, priority tier, and confidence score.
* **Phase 1:** Backed by `InMemoryTriageClassifier` in `tests/in_memory/in_memory_llm.py`.
* **Phase 2:** Backed by a Microsoft Foundry Triage Agent in `src/orchestrator/adapters/foundry_llm.py`.

### `ResolutionAgent` (`resolution_agent.py`)

* Accepts the `CaseRecord`, triage output, and deterministic policy decision.
* Delegates drafting to the injected `ResolutionDrafter` protocol.
* Produces either a customer-ready resolution draft or an internal escalation summary depending on the routing branch.
* **Phase 1:** Backed by `InMemoryResolutionDrafter` in `tests/in_memory/in_memory_llm.py`.
* **Phase 2:** Backed by a Microsoft Foundry Resolution Agent in `src/orchestrator/adapters/foundry_llm.py`.

---

## 5. Observability & Error Handling

Every orchestration run emits structured events through the `AuditTracer` port:

* **Workflow started / completed** (correlated by `case_id`).
* **Policy decision recorded** (indicating whether VIP or low-confidence guardrails fired).
* **Approval notification dispatched** (when HITL routing is triggered).
* **Missing case or write failure** (captured cleanly without leaking internal adapter exceptions to the API layer).

In Phase 1, `InMemoryAuditTracer` captures these events in memory so unit tests can assert exact orchestration behavior. In Phase 2, these same events flow to Azure Monitor / OpenTelemetry with no changes to `coordinator.py`.

---

## Related Documentation

* [01 — Hexagonal Architecture](01-hexagonal-architecture.md)
* [02 — Domain Model and Contracts](02-domain-model-and-contracts.md)
* [Orchestration Sequence Diagram](../diagrams/02-orchestration-sequence-diagram.md)

## Next Document

* [04 — Testing and Local-First Strategy](04-testing-and-local-first-strategy.md)