import pytest
import json
from datetime import datetime, timezone
from unittest.mock import MagicMock, patch, PropertyMock

from backend.config.settings import settings
from backend.database.sqlite_repository import SQLiteSessionProvider
from backend.graph.ontology import (
    Entity,
    EntityType,
    RelationshipType,
    Edge,
    FileEntity,
    ClassEntity,
    DeveloperEntity,
    DocumentEntity,
    TimelineEventEntity,
    CommitEntity,
    IssueEntity,
    PullRequestEntity
)
from backend.planning.planner import ExecutionPlan, ExecutionStep
from backend.reasoning.counterfactual import CounterfactualEngine, CounterfactualAnalysis
from backend.reasoning.reasoning_engine import ReasoningEngine, ReasoningResponse


@pytest.fixture
def provider():
    # Use SQLite memory database for tests to run offline and fast
    prov = SQLiteSessionProvider("sqlite:///:memory:")
    yield prov
    if prov._keepalive_conn:
        prov._keepalive_conn.close()


@patch('backend.llm.router.generate')
def test_counterfactual_engine_analysis(mock_generate, provider):
    """
    Verifies that CounterfactualEngine correctly extracts graph context, constructs LLM prompt,
    and returns parsed CounterfactualAnalysis.
    """
    # 1. Setup mock SQLite database context
    with provider.get_session() as session:
        repo = session.repository
        
        # Add target entity and a neighbor to test graph context extraction
        target = FileEntity(
            id="src/auth.py",
            type=EntityType.FILE,
            path="src/auth.py",
            extension="py",
            size_bytes=1024,
            content_hash="h1"
        )
        neighbor = FileEntity(
            id="src/main.py",
            type=EntityType.FILE,
            path="src/main.py",
            extension="py",
            size_bytes=2048,
            content_hash="h2"
        )
        repo.add_node(target)
        repo.add_node(neighbor)
        
        # Add dependency relationship
        repo.add_edge(Edge(source_id="src/main.py", target_id="src/auth.py", type=RelationshipType.DEPENDS_ON))
        session.commit()

    # 2. Setup mock router response
    mock_generate.return_value = """
    {
        "impacted_entities": ["src/main.py"],
        "blast_radius_level": "Medium",
        "predicted_consequences": ["Authentication check will be missing in main controller"],
        "potential_regressions": ["Unauthorized API access in main routes"],
        "mitigation_recommendations": ["Introduce fallback Authentication module", "Write security tests"]
    }
    """

    # 3. Initialize engine and run analysis
    with patch('backend.config.settings.Settings.nvidia_api_key_str', new_callable=PropertyMock) as mock_key:
        mock_key.return_value = "mock-api-key"
        
        with provider.get_session() as session:
            engine = CounterfactualEngine(repo=session.repository)
            analysis = engine.analyze_change(target_entity="src/auth.py", change_description="Removing authentication file")
            
            # 4. Verify assertions
            assert isinstance(analysis, CounterfactualAnalysis)
            assert "src/main.py" in analysis.impacted_entities
            assert analysis.blast_radius_level == "Medium"
            assert "Unauthorized API access" in analysis.potential_regressions[0]
            
            # Verify mock calls
            mock_generate.assert_called_once()
            
            # Retrieve prompt passed to generate
            args, kwargs = mock_generate.call_args
            prompt_str = kwargs.get("prompt", "")
            assert "src/auth.py" in prompt_str
            assert "Removing authentication file" in prompt_str
            # Should have queried the repo and fetched main.py and the DEPENDS_ON connection
            assert "src/main.py" in prompt_str
            assert "DEPENDS_ON" in prompt_str


def test_reasoning_engine_execute_step(provider):
    """
    Verifies that the execute_step method of ReasoningEngine correctly routes
    and resolves every action type using graph, timeline, pathfinding, and fallback property lookups.
    """
    with provider.get_session() as session:
        repo = session.repository
        
        # Setup nodes for graph tests
        file_node = FileEntity(id="src/main.py", type=EntityType.FILE, path="src/main.py", extension="py", size_bytes=100, content_hash="h1")
        dev_node = DeveloperEntity(id="developer::dev1", type=EntityType.DEVELOPER, username="dev1", email="dev1@company.com", name="Dev One")
        commit_node = CommitEntity(
            id="commit::1", 
            type=EntityType.COMMIT, 
            sha="sha1", 
            message="initial commit", 
            author_name="Dev One", 
            author_email="dev1@company.com", 
            committed_at=datetime(2026, 6, 26, 12, 0, 0)
        )
        adr_node = DocumentEntity(
            id="doc::adr-1", 
            type=EntityType.DOCUMENT, 
            title="ADR-1: System Design", 
            path="docs/adr/001-sqlite.md", 
            content_hash="h2"
        )
        incident_node = IssueEntity(
            id="issue::1", 
            type=EntityType.ISSUE, 
            number=1, 
            title="Incident: CPU Spike outage", 
            state="open", 
            created_by="dev1"
        )
        incident_node.created_at = datetime(2026, 6, 26, 13, 0, 0)
        
        repo.add_node(file_node)
        repo.add_node(dev_node)
        repo.add_node(commit_node)
        repo.add_node(adr_node)
        repo.add_node(incident_node)
        
        # Add relationships
        repo.add_edge(Edge(source_id="developer::dev1", target_id="commit::1", type=RelationshipType.AUTHORED))
        repo.add_edge(Edge(source_id="commit::1", target_id="src/main.py", type=RelationshipType.MODIFIED))
        
        session.commit()

    with provider.get_session() as session:
        repo = session.repository
        engine = ReasoningEngine(repo=repo)
        
        # Test 1: query_graph_neighbors
        step_graph = ExecutionStep(
            step_id="step1",
            action="query_graph_neighbors",
            parameters={"node_id": "src/main.py"},
            description="Find neighbors of main.py"
        )
        res_graph = engine.execute_step(step_graph)
        assert "neighbors" in res_graph
        assert len(res_graph["neighbors"]) == 1
        assert res_graph["neighbors"][0]["id"] == "commit::1"
        
        # Test 2: find_blast_radius
        step_blast = ExecutionStep(
            step_id="step2",
            action="find_blast_radius",
            parameters={"node_id": "src/main.py"},
            description="Simulate removal of main.py"
        )
        with patch.object(engine.counterfactual_engine, 'analyze_change') as mock_analyze:
            mock_analyze.return_value = CounterfactualAnalysis(
                impacted_entities=["other.py"],
                blast_radius_level="Low",
                predicted_consequences=["None"],
                potential_regressions=[],
                mitigation_recommendations=[]
            )
            res_blast = engine.execute_step(step_blast)
            assert res_blast["blast_radius_level"] == "Low"
            mock_analyze.assert_called_with("src/main.py", "Simulate removal of main.py")
            
        # Test 3: query_timeline for developer
        step_timeline = ExecutionStep(
            step_id="step3",
            action="query_timeline",
            parameters={"developer_id": "developer::dev1"},
            description="Developer timeline"
        )
        res_timeline = engine.execute_step(step_timeline)
        assert "events" in res_timeline
        assert len(res_timeline["events"]) == 2  # commit + incident (incident matches created_by)
        
        # Test 4: retrieve_adrs
        step_adr = ExecutionStep(
            step_id="step4",
            action="retrieve_adrs",
            parameters={"keywords": ["Design"]},
            description="Retrieve ADRs"
        )
        res_adr = engine.execute_step(step_adr)
        assert "adrs" in res_adr
        assert len(res_adr["adrs"]) == 1
        assert res_adr["adrs"][0]["title"] == "ADR-1: System Design"
        
        # Test 5: retrieve_incidents
        step_inc = ExecutionStep(
            step_id="step5",
            action="retrieve_incidents",
            parameters={"keywords": ["outage"]},
            description="Retrieve Incidents"
        )
        res_inc = engine.execute_step(step_inc)
        assert "incidents" in res_inc
        assert len(res_inc["incidents"]) == 1
        assert "CPU Spike" in res_inc["incidents"][0]["title"]
        
        # Test 6: query_ownership
        step_owner = ExecutionStep(
            step_id="step6",
            action="query_ownership",
            parameters={"file_path": "src/main.py"},
            description="Get owners of main.py"
        )
        res_owner = engine.execute_step(step_owner)
        assert "owners" in res_owner
        assert len(res_owner["owners"]) == 1
        assert res_owner["owners"][0]["username"] == "dev1"
        
        # Test 7: find_path (BFS)
        step_path = ExecutionStep(
            step_id="step7",
            action="find_path",
            parameters={"source_id": "developer::dev1", "target_id": "src/main.py"},
            description="Path search"
        )
        res_path = engine.execute_step(step_path)
        assert "path" in res_path
        assert res_path["path"] == ["developer::dev1", "commit::1", "src/main.py"]


@patch('backend.llm.router.generate')
@patch('backend.llm.router.embed')
@patch('backend.llm.router.rerank')
def test_reasoning_engine_answer_query(mock_rerank, mock_embed, mock_generate, provider):
    """
    Verifies that answer_query combines planning, hybrid retrieval, step execution, and response synthesis
    to output a final validated ReasoningResponse.
    """
    # 1. Setup SQLite empty database context
    with provider.get_session() as session:
        repo = session.repository
        # Add basic dummy config node
        repo.add_node(FileEntity(id="src/main.py", type=EntityType.FILE, path="src/main.py", extension="py", size_bytes=100, content_hash="h1"))
        session.commit()

    # 2. Setup mock responses
    # First generate call is planning, second is reasoning synthesis
    mock_plan_json = """
    {
        "intent": "architecture_question",
        "query_class": "architecture",
        "required_memories": ["architectural"],
        "steps": [
            {
                "step_id": "s1",
                "action": "retrieve_adrs",
                "parameters": {"keywords": ["database"]},
                "description": "Fetch database architectural records"
            }
        ],
        "reasoning_focus": "Find why SQLite was chosen"
    }
    """
    
    mock_reason_json = """
    {
        "reasoning_summary": "No ADRs found mentioning database, suggesting defaults are used.",
        "final_answer": "SQLite was chosen because no contrary ADR exists.",
        "confidence": 0.85,
        "sources": ["doc::adr-1"],
        "reasoning_path": ["src/main.py"]
    }
    """
    
    mock_generate.side_effect = [mock_plan_json, mock_reason_json]
    mock_embed.return_value = [[0.1] * 128]
    mock_rerank.return_value = [{"index": 0, "score": 1.2}]

    # 3. Call reasoning engine
    with patch('backend.config.settings.Settings.nvidia_api_key_str', new_callable=PropertyMock) as mock_key:
        mock_key.return_value = "mock-api-key"
        
        with provider.get_session() as session:
            engine = ReasoningEngine(repo=session.repository)
            response = engine.answer_query("Why did we choose SQLite?")
            
            # 4. Verify outputs
            assert isinstance(response, ReasoningResponse)
            assert response.query_class == "architecture"
            assert len(response.execution_plan.steps) == 1
            assert response.execution_plan.steps[0].action == "retrieve_adrs"
            assert "database" in response.execution_plan.steps[0].parameters["keywords"]
            assert "s1" in response.collected_evidence
            assert "No ADRs found" in response.reasoning_summary
            assert "SQLite was chosen" in response.final_answer
            assert response.confidence == 0.85
            assert "doc::adr-1" in response.sources
            assert "src/main.py" in response.reasoning_path
            
            # Verify the mock router calls
            assert mock_generate.call_count == 2
