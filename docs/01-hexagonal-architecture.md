# Hexagonal Architecture (Ports & Adapters)

This diagram illustrates the **Hexagonal Architecture** of the **D365-Multi-Agent-Orchestrator**, isolating the pure domain core and specialist agents from both local in-memory fakes and live Microsoft cloud adapters.

```mermaid
flowchart LR
    subgraph Driving["Driving Adapters (Inbound)"]
        Swagger["FastAPI Swagger UI (/docs)"]
        TestClient["pytest + TestClient<br/>(tests/unit/test_api.py)"]
        Copilot["Microsoft Copilot Studio<br/>(OpenAPI Connector via devtunnel)"]
    end

    subgraph API["Delivery Layer (src/orchestrator/api/app.py)"]
        FastAPI["FastAPI Endpoints<br/>GET /health | POST /cases | POST /cases/{id}/orchestrate"]
        DI["Dependency Injection<br/>Depends(get_coordinator)"]
    end

    subgraph Core["Hexagonal Core (Zero Cloud Dependencies)"]
        Coordinator["CaseOrchestratorCoordinator<br/>(agents/coordinator.py)"]
        TriageAgent["TriageAgent<br/>(agents/triage_agent.py)"]
        ResolutionAgent["ResolutionAgent<br/>(agents/resolution_agent.py)"]
        Policies["DefaultSLAPolicyEngine<br/>(domain/policies.py)"]
        Schemas["Immutable Pydantic v2 Schemas<br/>(domain/schemas.py)"]
        Ports["typing.Protocol Ports<br/>CaseReader | CaseWriter | TriageClassifier<br/>SLAPolicyEngine | ResolutionDrafter<br/>ApprovalNotifier | AuditTracer"]
    end

    subgraph LocalAdapters["Local-First Adapters (Active — $0 Cost)"]
        InMemDV["InMemoryDataverse<br/>(in_memory_dataverse.py)"]
        InMemLLM["InMemory LLM / Notifier / Tracer<br/>(in_memory_llm.py)"]
    end

    subgraph CloudAdapters["Cloud AI-Second Adapters (Ready to Plug In)"]
        Dataverse["DataverseCaseAdapter<br/>(Web API v9.2)"]
        Foundry["FoundryTriageClassifier &<br/>FoundryResolutionDrafter<br/>(gpt-5-mini)"]
        Teams["WebhookApprovalNotifier<br/>(Teams / Logic App)"]
        Audit["StructuredAuditTracer<br/>(JSON -> Azure Monitor / OTel)"]
    end

    Swagger --> FastAPI
    TestClient --> FastAPI
    Copilot -.-> FastAPI
    FastAPI --> DI
    DI --> Coordinator
    Coordinator --> TriageAgent
    Coordinator --> ResolutionAgent
    Coordinator --> Policies
    Coordinator --> Schemas
    TriageAgent --> Ports
    ResolutionAgent --> Ports
    Coordinator --> Ports

    Ports -.-> InMemDV
    Ports -.-> InMemLLM
    Ports -.-> Dataverse
    Ports -.-> Foundry
    Ports -.-> Teams
    Ports -.-> Audit

    classDef core fill:#1e293b,stroke:#38bdf8,stroke-width:2px,color:#f8fafc
    classDef local fill:#064e3b,stroke:#34d399,stroke-width:1.5px,color:#ecfdf5
    classDef cloud fill:#1e1b4b,stroke:#818cf8,stroke-width:1.5px,color:#eef2ff
    classDef api fill:#0f172a,stroke:#94a3b8,stroke-width:1.5px,color:#f1f5f9

    class Coordinator,TriageAgent,ResolutionAgent,Policies,Schemas,Ports core
    class InMemDV,InMemLLM local
    class Dataverse,Foundry,Teams,Audit cloud
    class FastAPI,DI api
```

## Key Design Takeaways

* **Dependency Rule:** All dependencies point inward toward `domain/` and `agents/`. Neither `TriageAgent`, `ResolutionAgent`, nor `CaseOrchestratorCoordinator` imports `httpx`, Dataverse SDKs, or Azure AI Foundry clients.
* **Swappable Outer Ring:** Swapping between `InMemory*` fakes and live Microsoft cloud adapters requires changing only `get_coordinator()` in `src/orchestrator/api/app.py`.