# Composition Root & Hexagonal Architecture

The FastAPI delivery layer (`src/orchestrator/api/app.py`) is fully decoupled from `tests/` and concrete cloud SDKs. At startup, `build_container()` reads validated `.env` settings (`USE_MOCK_STORE`, `USE_MOCK_LLM`, and optional credentials) and returns an immutable, Protocol-typed `OrchestratorContainer`.

## Dependency Wiring Diagram

```mermaid
flowchart LR
    subgraph Env["Configuration (.env)"]
        S["Settings<br/>(USE_MOCK_STORE, USE_MOCK_LLM)"]
    end

    subgraph Delivery["Delivery Layer (api/app.py)"]
        API["FastAPI Endpoints<br/>/health · /cases · /orchestrate"]
        DI["get_coordinator()"]
    end

    subgraph Root["Composition Root (container.py)"]
        BC["build_container()"]
        OC["OrchestratorContainer<br/>(Protocol-typed bundle)"]
    end

    subgraph Core["Core Domain & Orchestration"]
        COORD["CaseOrchestratorCoordinator"]
        SLA["DefaultSLAPolicyEngine"]
    end

    subgraph Phase1["Phase 1: Local Mock Adapters"]
        IMD["InMemoryDataverse"]
        IML["mock_llm.py<br/>(InMemoryTriageClassifier<br/>InMemoryResolutionDrafter)"]
    end

    subgraph Phase2["Phase 2: Live Cloud Adapters"]
        DVC["DataverseClient<br/>(OData v4)"]
        FLL["foundry_llm.py<br/>(FoundryTriageClassifier<br/>FoundryResolutionDrafter)"]
    end

    S --> BC
    BC --> OC
    OC --> DI
    API --> DI
    DI --> COORD
    COORD --> SLA

    BC -. "USE_MOCK_STORE = true" .-> IMD
    BC -. "USE_MOCK_LLM = true" .-> IML
    BC -. "USE_MOCK_STORE = false" .-> DVC
    BC -. "USE_MOCK_LLM = false" .-> FLL
