# Developer Guide

Welcome to the Engineering Intelligence Platform developer guide! This document explains how to extend and maintain the core platform.

## Decoupled Architecture

The key design principle is that **no business logic or execution loop references any specific AI model or database technology directly**.

```
[ Business Logic / Reasoning Engine ]
                │
                ▼
    [ Capabilities Router ]
        (Capability.PLANNING)
                │
                ├──────────────────────────┐
                ▼                          ▼
       [ NVIDIA NIM Provider ]    [ Alternative LLM Provider ]
```

---

## 1. Adding a New LLM Capability

If you want to introduce a new task category (e.g. `Capability.SUMMARIZATION` or `Capability.TRANSLATION`):
1.  Open `backend/llm/capabilities.py` and append your enum:
    ```python
    class Capability(str, Enum):
        ...
        SUMMARIZATION = "summarization"
    ```
2.  Open `backend/config/settings.py` and register the model settings config parameter:
    ```python
    model_summarization: str = Field("my-nimbus-model", validation_alias="MODEL_SUMMARIZATION")
    ```
3.  Open `backend/llm/model_registry.py` and add the mapping:
    ```python
    Capability.SUMMARIZATION: settings.model_summarization
    ```

---

## 2. Registering a New Memory Type

To register a new type of engineering memory:
1.  Open `backend/graph/ontology.py` and add the node entity type representation to `EntityType` enum.
2.  Add a parser or worker to ingest the metadata, or create a memory compiler in `backend/memory/`.
3.  Add the mapping of the memory type to entity type list in `backend/memory/memory_registry.py`:
    ```python
    "security_memory": {EntityType.SECURITY_SCAN, EntityType.VULNERABILITY}
    ```

---

## 3. Extending the Repository Interface

To modify database structures or add new vector indexes:
1.  Add abstract method signatures to `backend/database/repository_interface.py`.
2.  Implement the SQLite queries or custom storage structures in `backend/database/sqlite_repository.py`.
3.  Add corresponding unit tests to `backend/tests/test_graph.py`.
