import os
import time
from typing import List, Dict, Any, Tuple, Optional, Callable
from pydantic import BaseModel, Field
from backend.database.repository_interface import GraphRepository
from backend.graph.ontology import EntityType, RelationshipType

class CoverageMetrics(BaseModel):
    """Pydantic model representing graph coverage details."""
    total_nodes: int = Field(..., description="Total count of nodes in the graph")
    total_edges: int = Field(..., description="Total count of edges in the graph")
    node_type_distribution: Dict[str, int] = Field(default_factory=dict, description="Nodes count broken down by type")
    edge_type_distribution: Dict[str, int] = Field(default_factory=dict, description="Edges count broken down by type")
    orphan_nodes_count: int = Field(..., description="Count of nodes with no connected edges")
    coverage_score: float = Field(..., description="Percentage of files that have associated metadata/relationships (0.0 to 100.0)")

class SearchEvaluationMetrics(BaseModel):
    """Pydantic model representing precision, recall, and F1 metrics for search queries."""
    precision: float = Field(..., description="Search precision value (fraction of retrieved nodes that are relevant)")
    recall: float = Field(..., description="Search recall value (fraction of relevant nodes that are retrieved)")
    f1_score: float = Field(..., description="Harmonic mean of precision and recall")
    retrieved_count: int = Field(..., description="Count of retrieved nodes")
    relevant_retrieved_count: int = Field(..., description="Count of relevant retrieved nodes")
    expected_count: int = Field(..., description="Count of expected ground-truth nodes")

class QueryPerformanceMetrics(BaseModel):
    """Pydantic model representing execution latency for graph queries."""
    query_name: str = Field(..., description="Identifier name of the query")
    latency_ms: float = Field(..., description="Query execution duration in milliseconds")
    timestamp: float = Field(..., description="Unix epoch timestamp when the query was executed")
    success: bool = Field(True, description="Whether the query executed without errors")

class IngestionBenchmarkResult(BaseModel):
    """Pydantic model containing full suite benchmark results."""
    coverage: CoverageMetrics
    recall_results: Dict[str, SearchEvaluationMetrics]
    performance_log: List[QueryPerformanceMetrics]
    average_latency_ms: float

class TelemetryTracker:
    """Class that records query performance, coverage statistics, and benchmark results."""
    
    def __init__(self):
        self.performance_history: List[QueryPerformanceMetrics] = []

    def calculate_coverage(self, repo: GraphRepository) -> CoverageMetrics:
        """
        Scans the current GraphRepository database and calculates ontology structure coverage metrics.
        """
        # Fetch all nodes and edges
        nodes = repo.search_nodes_by_property(limit=1000000)
        edges = repo.get_edges()

        total_nodes = len(nodes)
        total_edges = len(edges)

        # Node type distribution
        node_dist: Dict[str, int] = {}
        for node in nodes:
            node_type = getattr(node, "type", "unknown")
            node_dist[node_type] = node_dist.get(node_type, 0) + 1

        # Edge type distribution
        edge_dist: Dict[str, int] = {}
        for edge in edges:
            edge_type = getattr(edge, "type", "unknown")
            edge_dist[edge_type] = edge_dist.get(edge_type, 0) + 1

        # Calculate degree of each node to find orphans
        node_degrees: Dict[str, int] = {node.id: 0 for node in nodes}
        for edge in edges:
            if edge.source_id in node_degrees:
                node_degrees[edge.source_id] += 1
            if edge.target_id in node_degrees:
                node_degrees[edge.target_id] += 1

        orphan_count = sum(1 for deg in node_degrees.values() if deg == 0)

        # Coverage score calculation:
        # What percentage of FILE nodes have at least one CONTAINS (contains class/function) 
        # or MODIFIED or DEPENDS_ON edge?
        file_nodes = [node.id for node in nodes if getattr(node, "type", "") == EntityType.FILE]
        covered_files = set()
        
        for edge in edges:
            # Check if edge links to or from a file
            if edge.source_id in file_nodes:
                covered_files.add(edge.source_id)
            if edge.target_id in file_nodes:
                covered_files.add(edge.target_id)
                
        total_files = len(file_nodes)
        coverage_score = (len(covered_files) / total_files * 100.0) if total_files > 0 else 0.0

        return CoverageMetrics(
            total_nodes=total_nodes,
            total_edges=total_edges,
            node_type_distribution=node_dist,
            edge_type_distribution=edge_dist,
            orphan_nodes_count=orphan_count,
            coverage_score=coverage_score
        )

    def track_query(self, query_name: str, query_fn: Callable, *args, **kwargs) -> Tuple[Any, QueryPerformanceMetrics]:
        """
        Executes a query function and records the duration latency in milliseconds.
        """
        start_time = time.perf_counter()
        success = True
        result = None
        try:
            result = query_fn(*args, **kwargs)
        except Exception:
            success = False
            raise
        finally:
            end_time = time.perf_counter()
            duration_ms = (end_time - start_time) * 1000.0
            metric = QueryPerformanceMetrics(
                query_name=query_name,
                latency_ms=duration_ms,
                timestamp=time.time(),
                success=success
            )
            self.performance_history.append(metric)
        return result, metric

    @staticmethod
    def evaluate_search_recall(retrieved_ids: List[str], expected_ids: List[str]) -> SearchEvaluationMetrics:
        """
        Computes precision, recall, and F1 score against a ground-truth expected set of IDs.
        """
        retrieved_set = set(retrieved_ids)
        expected_set = set(expected_ids)

        if not expected_set:
            # If no ground truth is expected, we define metrics based on retrieval
            precision = 1.0 if not retrieved_set else 0.0
            recall = 1.0
            f1 = 1.0 if (precision + recall) > 0 else 0.0
            return SearchEvaluationMetrics(
                precision=precision,
                recall=recall,
                f1_score=f1,
                retrieved_count=len(retrieved_set),
                relevant_retrieved_count=0,
                expected_count=0
            )

        relevant_retrieved = retrieved_set.intersection(expected_set)
        rel_ret_count = len(relevant_retrieved)
        
        precision = rel_ret_count / len(retrieved_set) if retrieved_set else 0.0
        recall = rel_ret_count / len(expected_set)
        
        if (precision + recall) > 0:
            f1 = 2.0 * (precision * recall) / (precision + recall)
        else:
            f1 = 0.0

        return SearchEvaluationMetrics(
            precision=precision,
            recall=recall,
            f1_score=f1,
            retrieved_count=len(retrieved_set),
            relevant_retrieved_count=rel_ret_count,
            expected_count=len(expected_set)
        )

    def run_benchmark_suite(
        self, 
        repo: GraphRepository, 
        search_engine_fn: Callable[[str], List[str]], 
        benchmark_cases: List[Dict[str, Any]]
    ) -> IngestionBenchmarkResult:
        """
        Runs a suite of search queries and calculates precision/recall/F1 metrics per case, 
        along with overall query latency metrics and database coverage statistics.
        
        benchmark_cases format:
        [
            {
                "query": "find auth classes",
                "expected_ids": ["src/service.py::AuthService"]
            }
        ]
        """
        coverage = self.calculate_coverage(repo)
        recall_results: Dict[str, SearchEvaluationMetrics] = {}
        performance_log: List[QueryPerformanceMetrics] = []
        
        for case in benchmark_cases:
            query = case["query"]
            expected = case["expected_ids"]
            
            # Retrieve node list and measure latency
            retrieved_nodes, perf_metric = self.track_query(
                query_name=f"benchmark_{query}",
                query_fn=search_engine_fn,
                query_str=query
            )
            performance_log.append(perf_metric)
            
            # Map node entities to string IDs
            retrieved_ids = []
            for node in retrieved_nodes:
                if isinstance(node, str):
                    retrieved_ids.append(node)
                elif hasattr(node, "id"):
                    retrieved_ids.append(node.id)
                elif isinstance(node, dict) and "id" in node:
                    retrieved_ids.append(node["id"])
                    
            recall_metrics = self.evaluate_search_recall(retrieved_ids, expected)
            recall_results[query] = recall_metrics
            
        latencies = [log.latency_ms for log in performance_log]
        avg_latency = sum(latencies) / len(latencies) if latencies else 0.0
        
        return IngestionBenchmarkResult(
            coverage=coverage,
            recall_results=recall_results,
            performance_log=performance_log,
            average_latency_ms=avg_latency
        )
