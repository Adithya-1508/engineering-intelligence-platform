# Engineering Intelligence Platform

The **Engineering Intelligence Platform** combines code syntax ASTs, git history, architecture decisions (ADRs), deployments, and postmortems into a unified Engineering Memory. It leverages a capability-driven multi-model LLM architecture served via **NVIDIA NIM** to allow autonomous agents to reason, plan, and trace decisions across organizational contexts.

```
Engineering Artifacts ➔ Extraction Layer ➔ Knowledge Graph ➔ Engineering Memory ➔ Planner ➔ Reasoner ➔ Agent API
```

---

## 📖 Key Documentation Modules
For detailed configurations, see:
*   [ARCHITECTURE.md](file:///c:/Users/adith/OneDrive/Desktop/Engineering-team/ARCHITECTURE.md): Technical layout, capability routers, and custom retrieval pipelines.
*   [SETUP.md](file:///c:/Users/adith/OneDrive/Desktop/Engineering-team/SETUP.md): Quickstart instructions, env files, and uvicorn startup.
*   [API.md](file:///c:/Users/adith/OneDrive/Desktop/Engineering-team/API.md): API reference guide for REST endpoints.
*   [DEVELOPER_GUIDE.md](file:///c:/Users/adith/OneDrive/Desktop/Engineering-team/DEVELOPER_GUIDE.md): Registering memory types, capabilities, and extending the schema.
*   [TESTING.md](file:///c:/Users/adith/OneDrive/Desktop/Engineering-team/TESTING.md): Running pytests and quantitative evaluations.
*   [TROUBLESHOOTING.md](file:///c:/Users/adith/OneDrive/Desktop/Engineering-team/TROUBLESHOOTING.md): Database locking, key configurations, and caching.
*   [CHANGELOG.md](file:///c:/Users/adith/OneDrive/Desktop/Engineering-team/CHANGELOG.md): Migration history from Google Gemini to NVIDIA NIM.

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
