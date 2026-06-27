# Changelog

All notable architectural changes and migrations for the Engineering Intelligence Platform.

## [1.1.0] - 2026-06-27

### Added
*   **Layered, Capability-Driven Architecture**: Fully decoupled business logic from model vendors.
*   **NVIDIA NIM Integration**: Unified support for chat completions, vector embeddings, and Custom NeMo Reranking.
*   **SQLite LLM Cache**: Persistently caches responses by prompt hashing.
*   **Dedicated Node Embeddings Table**: Removed embedding vectors from entities properties JSON and placed them in a structured table with foreign key cleanup.
*   **Hybrid Search Pipeline**: Combined semantic search, keyword substring search, neighborhood expansion, and NeMo reranking.
*   **Telemetry Tracker**: Collects token usage, latencies, USD cost estimation, and query status.
*   **Evaluation Suite**: Formulated metrics for Recall, Precision, MRR, Citation accuracy, and Python compilation testing.

### Removed
*   **Google Gemini SDK**: Completely removed `google-generativeai` imports.
*   **Obsolete config.py**: Deleted to prevent package naming collisions.
