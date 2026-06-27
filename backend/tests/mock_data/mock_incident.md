# Incident-2026-06-26: Database Deadlock during Ingestion

**Date**: 2026-06-26
**Root Cause**: Parallel database transaction locks on the file entity table during multithreaded git commit indexing.
**Mitigated By**: Introducing query retries with exponential backoff and serialization of commit indexing processes.

## Impact
Ingestion pipeline halted for approximately 45 minutes for 3 active repositories.
No data loss occurred.
