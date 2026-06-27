# Engineering Intelligence Platform

The **Engineering Intelligence Platform** combines code syntax ASTs, git history, architecture decisions (ADRs), deployments, and postmortems into a unified Engineering Memory. It leverages a capability-driven multi-model LLM architecture served via **NVIDIA NIM** to allow autonomous agents to reason, plan, and trace decisions across organizational contexts.

```
Engineering Artifacts ➔ Extraction Layer ➔ Knowledge Graph ➔ Engineering Memory ➔ Planner ➔ Reasoner ➔ Agent API
```

---

## 🏗️ Architecture Diagram

Below is the platform's multi-agent reasoning and ingestion architecture:

```mermaid
graph TD
    subgraph Raw Input Layer
        A[Git Logs & Commits]
        B[AST Syntax - Python/TS]
        C[Markdown ADRs & Incidents]
    end

    subgraph Ingestion Workers
        D[Pipeline Coordinator]
        E[NVIDIA Embedding NIM - bge-m3]
    end

    subgraph "SQLite Storage (WAL Mode)"
        F[(SQLite Database)]
        F1[Property Graph: Nodes & Edges]
        F2[Vector Embeddings Index]
        F3[LLM Completion Cache]
    end

    subgraph Reasoning Engine
        G[FastAPI API Router]
        H[Agent Orchestrator]
        I[NVIDIA NIM Core LLMs]
    end

    subgraph Client Panel
        J[React Vite Dashboard]
    end

    A & B & C --> D
    D -->|Embed text chunks| E
    E -->|Vectors| D
    D -->|Writers| F1 & F2
    J -->|Query / Ingest / Clear| G
    G --> H
    H -->|Hybrid vector retrieve| F1 & F2
    H -->|CoT Reasoning & Planning| I
    I -->|Result NDJSON stream| G
    G -->|SSE Streams| J
```

---

## 📖 Key Documentation Modules
For detailed configurations, see:
*   [ARCHITECTURE.md](ARCHITECTURE.md): Technical layout, capability routers, and custom retrieval pipelines.
*   [SETUP.md](SETUP.md): Quickstart instructions, env files, and uvicorn startup.
*   [API.md](API.md): API reference guide for REST endpoints.
*   [DEVELOPER_GUIDE.md](DEVELOPER_GUIDE.md): Registering memory types, capabilities, and extending the schema.
*   [TESTING.md](TESTING.md): Running pytests and quantitative evaluations.
*   [TROUBLESHOOTING.md](TROUBLESHOOTING.md): Database locking, key configurations, and caching.
*   [CHANGELOG.md](CHANGELOG.md): Migration history from Google Gemini to NVIDIA NIM.

---

## ⚡ Quick Start

1.  **Configure environment**:
    ```bash
    cp .env.example .env
    # edit .env to insert NVIDIA_API_KEY
    ```
2.  **Install dependencies**:
    ```bash
    pip install -r requirements.txt
    ```
3.  **Run test suite**:
    ```bash
    python -m pytest backend/tests/
    ```
4.  **Run platform API**:
    ```bash
    uvicorn backend.main:app --reload
    ```
