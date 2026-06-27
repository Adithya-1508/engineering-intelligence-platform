import json
import pytest
from unittest.mock import MagicMock, patch, PropertyMock
from fastapi.testclient import TestClient
from datetime import datetime, timezone

from backend.main import app
from backend.graph.ontology import (
    Entity,
    EntityType,
    FileEntity,
    Edge,
    RelationshipType,
    TimelineEventEntity
)
from backend.database.sqlite_repository import SQLiteSessionProvider

client = TestClient(app)

@pytest.fixture
def mock_gemini_api_key():
    """Fixture to mock the NVIDIA API Key to bypass configuration checks."""
    with patch("backend.config.settings.Settings.nvidia_api_key_str", new_callable=PropertyMock) as mock_key:
        mock_key.return_value = "mock-api-key"
        yield mock_key


@pytest.fixture
def test_db_provider():
    """Fixture supplying an in-memory SQLite database populated with base entities."""
    prov = SQLiteSessionProvider("sqlite:///:memory:")
    
    # Populate database with some basic nodes to test GET /api/graph, neighbors, blast radius etc.
    with prov.get_session() as session:
        repo = session.repository
        
        file1 = FileEntity(
            id="file1",
            type=EntityType.FILE,
            path="src/auth.py",
            extension="py",
            size_bytes=100,
            content_hash="hash1"
        )
        file2 = FileEntity(
            id="file2",
            type=EntityType.FILE,
            path="src/gateway.py",
            extension="py",
            size_bytes=200,
            content_hash="hash2"
        )
        repo.add_node(file1)
        repo.add_node(file2)
        
        # Add dependency file2 depends on file1
        edge = Edge(
            source_id="file2",
            target_id="file1",
            type=RelationshipType.DEPENDS_ON
        )
        repo.add_edge(edge)
        
        # Add timeline event
        event = TimelineEventEntity(
            id="event1",
            type=EntityType.TIMELINE_EVENT,
            event_type="deployment",
            description="Deployment of gateway service",
            timestamp=datetime(2026, 6, 26, 12, 0, 0, tzinfo=timezone.utc),
            properties={"service_name": "gateway", "status": "active", "version": "1.0.0"}
        )
        repo.add_node(event)
        
    yield prov
    if prov._keepalive_conn:
        prov._keepalive_conn.close()


def test_read_root():
    response = client.get("/")
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "online"


@patch("backend.agent.agent_core.AgentOrchestrator.query")
def test_api_query_sync(mock_query, mock_gemini_api_key):
    mock_query.return_value = {
        "query_class": "general",
        "reasoning_summary": "Test query explanation.",
        "final_answer": "Direct answer here.",
        "collected_evidence": {}
    }
    
    response = client.post("/api/query", json={"query": "Why do we use sqlite?", "stream": False})
    assert response.status_code == 200
    data = response.json()
    assert data["query_class"] == "general"
    assert data["final_answer"] == "Direct answer here."
    mock_query.assert_called_once_with("Why do we use sqlite?")


@patch("backend.agent.agent_core.AgentOrchestrator.query_stream")
def test_api_query_stream(mock_query_stream, mock_gemini_api_key):
    def mock_generator(query):
        yield {"status": "planning", "message": "Planning steps..."}
        yield {"status": "reasoning", "message": "Reasoning answers..."}
        yield {"status": "completed", "response": {"final_answer": "Streamed Answer."}}

    mock_query_stream.side_effect = mock_generator
    
    response = client.post("/api/query", json={"query": "Test streaming", "stream": True})
    assert response.status_code == 200
    assert response.headers["content-type"] == "application/x-ndjson"
    
    lines = response.text.strip().split("\n")
    assert len(lines) == 3
    
    event1 = json.loads(lines[0])
    event2 = json.loads(lines[1])
    event3 = json.loads(lines[2])
    
    assert event1["status"] == "planning"
    assert event2["status"] == "reasoning"
    assert event3["status"] == "completed"
    assert event3["response"]["final_answer"] == "Streamed Answer."


@patch("backend.reasoning.counterfactual.CounterfactualEngine.simulate_change")
def test_api_counterfactual(mock_simulate, mock_gemini_api_key):
    from backend.reasoning.counterfactual import CounterfactualAnalysis
    mock_simulate.return_value = CounterfactualAnalysis(
        impacted_entities=["src/gateway.py"],
        blast_radius_level="Low",
        predicted_consequences=["None"],
        potential_regressions=["None"],
        mitigation_recommendations=["None"]
    )
    
    response = client.post(
        "/api/counterfactual", 
        json={"target": "src/auth.py", "action": "refactor", "replacement": "src/new_auth.py"}
    )
    assert response.status_code == 200
    data = response.json()
    assert data["blast_radius_level"] == "Low"
    assert "src/gateway.py" in data["impacted_entities"]


def test_api_graph_endpoints(test_db_provider):
    with patch("backend.api.routers.provider", test_db_provider):
        # 1. Get entire graph
        response = client.get("/api/graph")
        assert response.status_code == 200
        data = response.json()
        assert "nodes" in data
        assert "edges" in data
        node_ids = {n["id"] for n in data["nodes"]}
        assert "file1" in node_ids
        assert "file2" in node_ids
        assert len(data["edges"]) == 1
        assert data["edges"][0]["source_id"] == "file2"
        assert data["edges"][0]["target_id"] == "file1"
        
        # 2. Get neighbors
        response = client.get("/api/graph/neighbors/file2")
        assert response.status_code == 200
        neighbors = response.json()
        assert len(neighbors) == 1
        assert neighbors[0]["id"] == "file1"
        
        # 3. Get blast radius (file2 depends on file1, so blast radius from file2 contains file1)
        response = client.get("/api/graph/blast-radius/file2")
        assert response.status_code == 200
        blast = response.json()
        assert len(blast) == 1
        assert blast[0]["id"] == "file1"


def test_api_timeline_endpoints(test_db_provider):
    with patch("backend.api.routers.provider", test_db_provider):
        # 1. Global timeline query
        response = client.get("/api/timeline?limit=5")
        assert response.status_code == 200
        timeline = response.json()
        assert len(timeline) == 1
        assert timeline[0]["event_type"] == "deployment"
        
        # 2. Service timeline query
        response = client.get("/api/timeline/service/gateway")
        assert response.status_code == 200
        service_timeline = response.json()
        assert len(service_timeline) == 1
        assert service_timeline[0]["properties"]["service_name"] == "gateway"


def test_api_placeholder_endpoints(test_db_provider):
    with patch("backend.api.routers.provider", test_db_provider), \
         patch("backend.api.routers.os.path.exists", return_value=True), \
         patch("backend.api.routers.execute_ingestion") as mock_execute:
        # 1. POST /api/ingest
        response = client.post("/api/ingest", json={"path": "mock/path"})
        assert response.status_code == 200
        data = response.json()
        assert data["status"] == "ingesting"
        assert "mock/path" in data["details"]
        mock_execute.assert_called_once()
        
        # 2. GET /api/evaluation
        response = client.get("/api/evaluation")
        assert response.status_code == 200
        data = response.json()
        assert data["node_count"] == 3
        assert data["edge_count"] == 1
