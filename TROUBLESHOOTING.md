# Troubleshooting Guide

Solutions to common issues encountered during setup, ingestion, or querying.

## 1. Missing NVIDIA API Key
*   **Error**: `ValueError: NVIDIA NIM API Key is not configured. Please set NVIDIA_API_KEY.`
*   **Fix**: Ensure `NVIDIA_API_KEY` is defined in your environment or inside the `.env` file:
    ```bash
    NVIDIA_API_KEY="nvapi-..."
    ```

---

## 2. Ingestion Fails to Connect
*   **Error**: `Failed to generate embedding for node chunk: Connection Refused`
*   **Fix**: Ensure you have an active network connection or verify that the NVIDIA NIM endpoints (or local microservices) are running on the network.

---

## 3. Database Write Locks (SQLite)
*   **Error**: `sqlite3.OperationalError: database is locked`
*   **Cause**: SQLite supports multiple parallel readers, but only a single concurrent writer. Parallel queue ingestion workers can overwhelm the DB write queue.
*   **Fix**: Set the `PLATFORM_INGEST_WORKERS` to `1` in your environment or use connection pooling with busy timeout:
    ```python
    # settings.py
    DATABASE_URL="sqlite:///engineering_platform.db?timeout=30000"
    ```

---

## 4. Cache Misses / Forced Updates
*   **Problem**: You changed prompt structures but the agent still returns cached responses.
*   **Fix**: Clear the SQLite cache database table via API:
    ```bash
    curl -X POST http://localhost:8000/api/cache/clear
    ```
    Or manually delete the cache database file specified in settings.
