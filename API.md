# API Reference Guide

The FastAPI backend exposes endpoints for querying, repository ingestion, cache control, telemetry analysis, and performance evaluations.

## Endpoints

### 1. `POST /api/query`
Executes an interactive query against the Engineering Memory.
*   **Request Body**:
    ```json
    {
      "query": "Why was SQLite chosen?"
    }
    ```
*   **Response Body**:
    ```json
    {
      "query_class": "architecture",
      "final_answer": "SQLite was chosen because...",
      "confidence": 0.95,
      "sources": ["doc::adr-001"],
      "reasoning_path": ["repo::default", "doc::adr-001"],
      "retrieval_statistics": {
        "documents_retrieved": 12,
        "documents_reranked": 5
      },
      "execution_trace": {
        "steps": [
          {
            "step_id": "s1",
            "action": "retrieve_adrs",
            "status": "completed",
            "duration_ms": 120.0
          }
        ]
      }
    }
    ```

### 2. `POST /api/query/stream`
Streams the step-by-step progress of the execution agent.
*   **Request Body**: Same as `/api/query`
*   **Response Stream**: SSE (Server-Sent Events) containing JSON frames:
    *   `{"status": "planning", "message": "Formulating execution plan..."}`
    *   `{"status": "executing", "plan": {...}}`
    *   `{"status": "step_executed", "step_id": "...", "action": "..."}`
    *   `{"status": "completed", "response": {...}}`

### 3. `POST /api/ingest`
Scans and indexes a codebase in the Graph Repository.
*   **Request Body**:
    ```json
    {
      "repo_path": "/path/to/my/workspace"
    }
    ```

### 4. `GET /api/telemetry/summary`
Retrieves cumulative token counts, cost estimations, and status distributions.
*   **Response**:
    ```json
    {
      "total_requests": 45,
      "total_prompt_tokens": 125000,
      "total_completion_tokens": 34000,
      "total_cost_usd": 0.452,
      "avg_latency_ms": 420.5,
      "status_counts": {
        "success": 42,
        "error": 3
      }
    }
    ```

### 5. `POST /api/cache/clear`
Clears the SQLite LLM completion cache table.
*   **Response**:
    ```json
    {
      "status": "success",
      "message": "SQLite completion cache cleared successfully."
    }
    ```

### 6. `POST /api/evaluation/run`
Runs the automated test case evaluation suite against the database.
*   **Response**:
    ```json
    {
      "status": "success",
      "cases_run": 3,
      "average_metrics": {
        "recall": 1.0,
        "precision": 0.8,
        "mrr": 1.0,
        "citation_accuracy": 1.0,
        "hallucination_keyword_score": 1.0
      }
    }
    ```
