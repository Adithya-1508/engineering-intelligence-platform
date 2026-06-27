---
status: accepted
date: 2026-06-26
---
# ADR-001: Use SQLite for Development Database

## Context
We need a lightweight, serverless relational database for local development and running unit tests rapidly.

## Decision
We decide to use SQLite as the default database for local environments. 

## Consequences
- Zero configuration required to start developing.
- Test suites can run in-memory, making execution fast and isolated.
- Need to ensure SQL schema is compatible with PostgreSQL used in production.
