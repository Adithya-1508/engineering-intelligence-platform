# ADR-01: Architecture Definition for Engineering Intelligence Platform

## Status
Accepted

## Context
We are bootstrapping the **Engineering Intelligence Platform**, an autonomous system designed to ingest, parser, map, plan, and execute reasoning operations over software codebases. The platform requires a clear directory layout, robust typed representations of engineering concepts (repositories, files, commits, AST structures, memories, events), and absolute decoupling between the core business logic and specific database engines (e.g., SQLite, Postgres, or Neo4j).

To achieve this, we must:
1. Establish a modular, scalable folder layout grouping similar functional bounds.
2. Formulate a shared graph ontology that models codebase topology, agent memory, and historical event timelines.
3. Design a dependency-inverted persistence interface so that implementation detail substitutions (like moving from SQLite to a distributed Graph DB) can be executed without refactoring the API, ingestion, or reasoning modules.
4. Establish a unified, typed configuration loader.

## Decision

### 1. Project Directory Layout
We have initialized a highly cohesive, decoupled folder structure under `backend/`:

```
backend/
├── config.py           # Typed platform settings loader (Pydantic-based)
├── api/                # REST endpoints, routers, and request/response validation schemas
├── parsers/            # Abstract Syntax Tree (AST) parsers for language-specific analysis (Python, TS, Go)
├── graph/              # Core ontology schemas, entity models, and edge types (ontology.py)
├── database/           # Abstract repository and connection interfaces (repository_interface.py)
├── memory/             # Semantic, episodic, and working memory logic for agent contexts
├── timeline/           # Serialization and querying of temporal events (commit graphs, audit logs)
├── planning/           # Agent task scheduling, implementation plans, and trackers
├── reasoning/          # Cognitive LLM prompting, system prompts, code synthesis engines
├── agent/              # Central agent orchestrator, event loops, and subagent batons
├── ingestion/          # Source directory discovery, walk routines, and graph loading orchestration
├── workers/            # Asynchronous jobs, task runners, and queue consumers
├── evaluation/         # Performance benchmarking, quality checks, and LLM output validators
└── tests/              # Unit, integration, and architecture test suites
```

### 2. Design Patterns & Core Implementations

#### A. Property Graph Ontology (`backend/graph/ontology.py`)
To prevent "stringly-typed" systems, all nodes and edges in our property graph are defined as strongly-typed Pydantic models inheriting from a base `Entity` class.
* **Nodes**: Specialized subclasses (e.g., `FileEntity`, `ClassEntity`, `MemoryEntity`) define clear contracts for structural properties.
* **Edges**: The `Edge` class models directed relationships (e.g., `CONTAINS`, `DEPENDS_ON`, `AUTHORED`) using enum values for type safety.

```mermaid
classDiagram
    class Entity {
        +str id
        +EntityType type
        +dict properties
        +datetime created_at
        +datetime updated_at
    }
    class RepositoryEntity {
        +str name
        +str owner
        +str url
        +str description
        +str primary_language
    }
    class FileEntity {
        +str path
        +str extension
        +int size_bytes
        +str content_hash
        +str mime_type
    }
    class ClassEntity {
        +str name
        +int start_line
        +int end_line
        +str file_path
    }
    class MemoryEntity {
        +str content
        +float importance
        +datetime last_accessed
        +list[float] embedding_vector
    }
    Entity <|-- RepositoryEntity
    Entity <|-- FileEntity
    Entity <|-- ClassEntity
    Entity <|-- MemoryEntity
```

#### B. Dependency Inversion in Storage (`backend/database/repository_interface.py`)
We enforce **Dependency Inversion** by defining database operations inside abstract base classes (`GraphRepository`, `GraphSession`, `SessionProvider`).
* Core engine modules (ingestion, memory, planning) only depend on these abstract interfaces.
* Specific database adapters (e.g., `SQLiteGraphRepository`, `Neo4jGraphRepository`) are implemented in separate files (e.g., `backend/database/sqlite_adapter.py`) and injected at runtime.
* This isolates SQLite-specific queries, connection string formatting, and SQL dialect concerns away from the business rules.

#### C. Transaction & Session Boundaries
To handle atomic graph updates, the `GraphSession` interface exposes transaction context management (`__enter__`, `__exit__`, `commit`, `rollback`) following the Unit of Work pattern:

```python
with session_provider.get_session() as session:
    repo = session.repository
    repo.add_node(file_entity)
    repo.add_node(class_entity)
    repo.add_edge(contains_edge)
    session.commit()
```

## Consequences

### Positive
* **Decoupled Architecture**: High cohesiveness within directories ensures changes to parsers or memory storage do not break routing, API layer, or agent orchestrator logic.
* **Database Agnostic**: The system can start on SQLite for local development, and easily scale to a dedicated Neo4j cluster in cloud production without altering the ingestion or API layer.
* **Type-Safe Ontologies**: Pydantic validation catches syntax analysis errors during the parser phase, guaranteeing that only valid entities populate the graph.
* **Mockability**: Unit testing is simplified because interfaces can be mocked or implemented in-memory without starting database services.

### Neutral / Negative
* **Boilerplate**: Standard interfaces require explicit type signatures and docstrings, adding code upfront compared to dynamic, schema-less dictionaries.
* **Mapping Overhead**: Entities must be converted from internal database representations (SQL rows or Neo4j JSON) into Pydantic models and vice-versa.

## Alternatives Considered
* **Schema-less Dictionary passing**: Using raw Python dictionaries (`dict[str, Any]`) to represent graph nodes was rejected because it causes fragile, bug-prone ingestion pipelines where field names can drift.
* **Direct coupling to SQLAlchemy / SQLite**: Implementing the repository directly with SQLite/SQLAlchemy without an interface was rejected. While faster to write initially, it binds the platform to relational tables, creating high migration costs when adopting graph database queries (like Cypher) for complex AST traversals.
