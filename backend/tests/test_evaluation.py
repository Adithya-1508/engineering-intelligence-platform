import pytest
from backend.database.sqlite_repository import SQLiteSessionProvider
from backend.graph.ontology import EntityType, RelationshipType, FileEntity, ClassEntity, Edge
from backend.evaluation.evaluator import TelemetryTracker

def test_telemetry_tracker_calculate_coverage():
    """Verifies that calculate_coverage returns correct node and edge distributions and coverage scores."""
    # 1. Setup in-memory SQLite repo
    provider = SQLiteSessionProvider("sqlite:///:memory:")
    with provider.get_session() as session:
        repo = session.repository
        
        # 2. Add nodes and edges
        f1 = FileEntity(
            id="src/app.py",
            type=EntityType.FILE,
            path="src/app.py",
            extension="py",
            size_bytes=100,
            content_hash="h1"
        )
        f2 = FileEntity(
            id="src/auth.py",
            type=EntityType.FILE,
            path="src/auth.py",
            extension="py",
            size_bytes=200,
            content_hash="h2"
        )
        c1 = ClassEntity(
            id="src/auth.py::AuthService",
            type=EntityType.CLASS_DEF,
            name="AuthService",
            start_line=1,
            end_line=10,
            file_path="src/auth.py"
        )
        
        repo.add_node(f1)
        repo.add_node(f2)
        repo.add_node(c1)
        
        # Add containment edge: f2 contains c1
        repo.add_edge(Edge(source_id="src/auth.py", target_id="src/auth.py::AuthService", type=RelationshipType.CONTAINS))
        
        tracker = TelemetryTracker()
        metrics = tracker.calculate_coverage(repo)
        
        # 3. Verify assertions
        assert metrics.total_nodes == 3
        assert metrics.total_edges == 1
        assert metrics.node_type_distribution[EntityType.FILE] == 2
        assert metrics.node_type_distribution[EntityType.CLASS_DEF] == 1
        assert metrics.edge_type_distribution[RelationshipType.CONTAINS] == 1
        
        # f1 is an orphan (0 degree), f2 and c1 are connected. So orphan count = 1.
        assert metrics.orphan_nodes_count == 1
        
        # Out of 2 files (f1, f2), f2 has a connection, f1 has none.
        # So coverage score should be 50.0%.
        assert metrics.coverage_score == 50.0

def test_telemetry_tracker_track_query():
    """Validates that track_query runs functions successfully and appends latency measurements."""
    tracker = TelemetryTracker()
    
    def mock_query(arg1, factor=2):
        return arg1 * factor
        
    result, metric = tracker.track_query("multiply_query", mock_query, 5, factor=3)
    
    assert result == 15
    assert metric.query_name == "multiply_query"
    assert metric.latency_ms >= 0.0
    assert metric.success is True
    assert len(tracker.performance_history) == 1
    assert tracker.performance_history[0].query_name == "multiply_query"

def test_telemetry_tracker_evaluate_recall():
    """Validates precision, recall, and F1 calculation against expected values."""
    # Complete match
    res1 = TelemetryTracker.evaluate_search_recall(["A", "B", "C"], ["A", "B", "C"])
    assert res1.precision == 1.0
    assert res1.recall == 1.0
    assert res1.f1_score == 1.0
    
    # Partial match
    # Retrieved: A, B (2 retrieved, 1 relevant: A)
    # Expected: A, C (2 expected)
    res2 = TelemetryTracker.evaluate_search_recall(["A", "B"], ["A", "C"])
    assert res2.precision == 0.5  # 1/2
    assert res2.recall == 0.5     # 1/2
    assert res2.f1_score == 0.5
    
    # Zero match
    res3 = TelemetryTracker.evaluate_search_recall(["B"], ["A"])
    assert res3.precision == 0.0
    assert res3.recall == 0.0
    assert res3.f1_score == 0.0

def test_telemetry_tracker_run_benchmark_suite():
    """Verifies that the entire benchmark suite runs and aggregates coverage and query results."""
    provider = SQLiteSessionProvider("sqlite:///:memory:")
    with provider.get_session() as session:
        repo = session.repository
        
        f1 = FileEntity(
            id="src/utils.py",
            type=EntityType.FILE,
            path="src/utils.py",
            extension="py",
            size_bytes=50,
            content_hash="h1"
        )
        repo.add_node(f1)
        
        tracker = TelemetryTracker()
        
        def dummy_search(query_str):
            # Returns matched node IDs based on search
            if "utils" in query_str:
                return ["src/utils.py"]
            return []
            
        benchmark_cases = [
            {
                "query": "utils",
                "expected_ids": ["src/utils.py"]
            },
            {
                "query": "missing",
                "expected_ids": ["src/missing.py"]
            }
        ]
        
        results = tracker.run_benchmark_suite(repo, dummy_search, benchmark_cases)
        
        assert results.coverage.total_nodes == 1
        assert "utils" in results.recall_results
        assert "missing" in results.recall_results
        
        assert results.recall_results["utils"].recall == 1.0
        assert results.recall_results["missing"].recall == 0.0
        assert len(results.performance_log) == 2
        assert results.average_latency_ms >= 0.0
