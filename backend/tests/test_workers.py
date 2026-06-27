import os
from unittest.mock import patch, MagicMock
import pytest

from backend.database.sqlite_repository import SQLiteGraphRepository
from backend.ingestion.event_queue import EventQueue, Event
from backend.workers.workers import (
    ASTWorker,
    GitWorker,
    ADRWorker,
    MemoryUpdaterWorker,
    PipelineCoordinator
)
from backend.graph.ontology import EntityType, RelationshipType

def test_event_queue():
    """Verifies that the EventQueue publishes events to subscribed callbacks."""
    queue = EventQueue()
    received_payloads = []

    def callback1(event: Event):
        received_payloads.append(event.payload.get("data"))

    def callback2(event: Event):
        received_payloads.append(event.payload.get("data") * 2)

    queue.subscribe("test_event", callback1)
    queue.subscribe("test_event", callback2)
    queue.subscribe("other_event", lambda e: received_payloads.append(999))

    # Publish
    event = Event(type="test_event", payload={"data": 5})
    queue.publish(event)

    assert 5 in received_payloads
    assert 10 in received_payloads
    assert 999 not in received_payloads


def test_pipeline_coordinator(tmp_path):
    """Verifies that the PipelineCoordinator parses files and saves them to the repository."""
    # 1. Setup SQLite in-memory repository using SQLiteSessionProvider
    from backend.database.sqlite_repository import SQLiteSessionProvider
    provider = SQLiteSessionProvider("sqlite:///:memory:")

    # 2. Write mock codebase files to temporary path
    workspace = tmp_path / "mock-workspace"
    workspace.mkdir()

    # Python source file
    py_dir = workspace / "src"
    py_dir.mkdir()
    py_file = py_dir / "service.py"
    py_file.write_text("""
class AuthService:
    def authenticate(self, username: str) -> bool:
        return True

def global_utils():
    pass
""")

    # JS/TS source file
    ts_file = py_dir / "index.ts"
    ts_file.write_text("""
import { auth } from './service';
export class Page {
    render() {}
}
""")

    # Docs directory containing ADR and Incident reports
    docs_dir = workspace / "docs"
    docs_dir.mkdir()
    adr_dir = docs_dir / "adr"
    adr_dir.mkdir()
    adr_file = adr_dir / "0001-use-sqlite.md"
    adr_file.write_text("""# Use SQLite Database
**Status**: accepted
**Context**: We need a local database for caching.
**Decision**: We use SQLite.
""")

    incident_dir = docs_dir / "incidents"
    incident_dir.mkdir()
    inc_file = incident_dir / "2026-06-27-cache-outage.md"
    inc_file.write_text("""# Incident: Cache latency spike
**Date**: 2026-06-27
**Root Cause**: SQLite lock contention.
**Mitigated By**: pool tuning.
""")

    # 3. Mock git parser to avoid subprocess requirements during test run
    mock_git_result = {
        "commits": [],
        "developers": [],
        "edges": []
    }

    # 4. Execute pipeline coordinator inside session
    with provider.get_session() as session:
        repo = session.repository
        with patch("backend.workers.workers.parse_git_log", return_value=mock_git_result):
            coordinator = PipelineCoordinator(repo)
            res = coordinator.ingest_repository(str(workspace))

        # 5. Assertions on returned metadata summary
        assert res["status"] == "completed"
        
        # 6. Assertions on graph node structures
        nodes = repo.search_nodes_by_property(limit=100)
        node_ids = {n.id for n in nodes}
        node_types = {n.type for n in nodes}

        assert "src/service.py" in node_ids
        assert "src/index.ts" in node_ids
        assert "src/service.py::AuthService" in node_ids
        assert "src/service.py::AuthService::authenticate" in node_ids
        assert "src/service.py::global_utils" in node_ids
        assert "src/index.ts::Page" in node_ids

        # ADR & Incident reports
        assert "docs/adr/0001-use-sqlite.md" in node_ids
        assert "docs/incidents/2026-06-27-cache-outage.md" in node_ids
        assert "incident::docs/incidents/2026-06-27-cache-outage.md" in node_ids

        # Repository global node
        assert "repo::default" in node_ids

        # Assertions on edges/links
        edges = repo.get_edges()
        edge_types = {e.type for e in edges}
        
        assert RelationshipType.CONTAINS in edge_types
        
        # Check that File contains Class/Function
        contains_auth_service = any(
            e.source_id == "src/service.py" and 
            e.target_id == "src/service.py::AuthService" and 
            e.type == RelationshipType.CONTAINS 
            for e in edges
        )
        assert contains_auth_service
