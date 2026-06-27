# Architecture Overview

The Engineering Intelligence Platform is designed with a **layered, capability-driven architecture** that decouples business logic from specific model providers and database implementations.

## Global Workflow

```
[ Engineering Artifacts ] (Repository Code, ADRs, Incidents, Git History)
           │
           ▼
   [ Extraction Layer ] (Python/TypeScript AST Parsers, Git Logs, Markdown AI Extractors)
           │
           ▼
   [ Knowledge Graph ] (SQLite nodes, edges, CTE Graph Queries)
           │
           ▼
  [ Engineering Memory ] (Structural, Architectural, Operational, Failure, Human memories)
           │
           ▼
   [ Planning Layer ] (Query intent classification, target memory selection, task formulation)
           │
           ▼
  [ Reasoning Engine ] (Sequential Agent Executor, Explainable Response Synthesis)
           │
           ▼
       [ API / UI ] (FastAPI router endpoints & Frontend Web UI)
```

---

## Core Components

### 1. NVIDIA NIM Router (`backend/llm/`)
Instead of hardcoding APIs or vendors, the platform accesses AI models through **capabilities**:
*   `Capability.PLANNING` (`z-ai/glm-5.1`): Deconstructs questions into structured execution steps.
*   `Capability.REASONING` (`z-ai/glm-5.1`): Gathers execution results, traces graphs, and synthesizes answers.
*   `Capability.EXTRACTION` (`z-ai/glm-5.1`): Summarizes ADRs, Incidents, and infers relationships.
*   `Capability.CODING` (`deepseek-ai/deepseek-v4-pro`): Generates patches or structural fixes.
*   `Capability.EMBEDDING` (`baai/bge-m3`): Translates query strings into normalized vectors.
*   `Capability.RERANKING` (`nv-rerank-qa-mistral-4b:1`): Reranks candidate passages using NeMo ranking logic.

### 2. Hybrid Retrieval Pipeline (`backend/embeddings/`)
To achieve high recall on complex engineering queries (which contain exact terms like `AuthServiceV2` or `ADR-9` that embed poorly), the platform implements a hybrid search pipeline:
1.  **Semantic Vector Search**: Searches the dedicated `node_embeddings` SQLite table.
2.  **Keyword BM25 Substring Search**: Performs substring indexing against node properties.
3.  **Score Merging**: Combines vector and text matching scores.
4.  **1-Hop Neighborhood Expansion**: Expands matched nodes to include their direct neighbors from the graph.
5.  **NeMo Custom Reranker**: Passes context passages through the NeMo Retriever API to prune candidates down to the top 5.

### 3. Engineering Memory Registry (`backend/memory/`)
Explicitly registers categories of engineering context:
*   **Structural Memory**: Code nodes, functions, classes, and import relationships.
*   **Architectural Memory**: ADR records, system design schemas, and constraints.
*   **Operational Memory**: Commit histories, pull requests, and file ownership.
*   **Failure Memory**: Outage reports, postmortems, and incident logs.
*   **Human Memory**: Developer metadata, code authors, and reviewers.

### 4. Sequential Agent Executor (`backend/agent/`)
Executes task graphs sequentially with an exponential backoff retry routine to tolerate network or provider failures. It tracks a structured `ExecutionTrace` documenting every step's status, duration, and output for complete explainability.
