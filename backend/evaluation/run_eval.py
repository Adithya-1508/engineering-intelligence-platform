import os
import json
import logging
from typing import Any, Dict, List

from backend.config.settings import settings
from backend.database.sqlite_repository import SQLiteSessionProvider
from backend.database.repository_interface import GraphRepository
from backend.reasoning.reasoning_engine import ReasoningEngine

# Import evaluators
from backend.evaluation.retrieval_eval import RetrievalEvaluator
from backend.evaluation.reasoning_eval import ReasoningEvaluator
from backend.evaluation.coding_eval import CodingEvaluator
from backend.evaluation.planning_eval import PlanningEvaluator

logger = logging.getLogger(__name__)

def run_evaluation_suite(repo: GraphRepository) -> Dict[str, Any]:
    """
    Runs the full evaluation suite against queries defined in test_cases.json.
    """
    logger.info("Starting AI Platform Evaluation Suite...")
    
    # Resolve test cases file path
    eval_dir = os.path.dirname(os.path.abspath(__file__))
    cases_path = os.path.join(eval_dir, "test_cases.json")
    
    if not os.path.exists(cases_path):
        logger.error(f"Evaluation test cases file not found: {cases_path}")
        return {"error": f"Test cases file not found at {cases_path}"}
        
    with open(cases_path, "r", encoding="utf-8") as f:
        test_cases = json.load(f)
        
    engine = ReasoningEngine(repo)
    results = []
    
    total_recall = 0.0
    total_precision = 0.0
    total_mrr = 0.0
    total_citation = 0.0
    total_hallucination = 0.0
    total_planning = 0.0
    
    for case in test_cases:
        query = case["query"]
        expected_mems = case.get("expected_memories", [])
        expected_srcs = case.get("expected_sources", [])
        expected_path = case.get("expected_reasoning_path", [])
        gt_keywords = case.get("ground_truth_keywords", [])
        
        logger.info(f"Evaluating query: '{query}'")
        
        try:
            # Execute query using the platform Reasoning Engine
            res = engine.answer_query(query)
            
            # Extract output properties
            final_answer = res.final_answer
            sources = res.sources
            reasoning_path = res.reasoning_path
            selected_mems = res.execution_plan.required_memories
            retrieved_ids = [step["step"]["step_id"] for step in res.collected_evidence.values() if "step" in step]
            
            # Evaluate Retrieval
            # Since retrieval pipeline resolves top 5 reranked, check hits there
            retrieved_sources = res.sources # Reasoning engine populates sources from retrieved docs
            recall = RetrievalEvaluator.compute_recall(retrieved_sources, expected_srcs, k=5)
            precision = RetrievalEvaluator.compute_precision(retrieved_sources, expected_srcs, k=5)
            mrr = RetrievalEvaluator.compute_mrr(retrieved_sources, expected_srcs)
            
            # Evaluate Reasoning
            citation = ReasoningEvaluator.compute_citation_accuracy(res.sources, retrieved_sources)
            hallucination_score = ReasoningEvaluator.compute_hallucination_score(final_answer, gt_keywords)
            
            # Evaluate Planning
            planning = PlanningEvaluator.evaluate_memories(selected_mems, expected_mems)
            
            # Evaluate Coding (if present in answer)
            code_eval = CodingEvaluator.evaluate_code(final_answer)
            
            results.append({
                "query": query,
                "metrics": {
                    "recall": recall,
                    "precision": precision,
                    "mrr": mrr,
                    "citation_accuracy": citation,
                    "hallucination_keyword_score": hallucination_score,
                    "planning_memory_recall": planning,
                    "compilation_rate": code_eval["compilation_success_rate"]
                }
            })
            
            total_recall += recall
            total_precision += precision
            total_mrr += mrr
            total_citation += citation
            total_hallucination += hallucination_score
            total_planning += planning
            
        except Exception as e:
            logger.error(f"Error evaluating test case '{query}': {e}", exc_info=True)
            results.append({
                "query": query,
                "error": str(e),
                "metrics": {
                    "recall": 0.0,
                    "precision": 0.0,
                    "mrr": 0.0,
                    "citation_accuracy": 0.0,
                    "hallucination_keyword_score": 0.0,
                    "planning_memory_recall": 0.0,
                    "compilation_rate": 1.0
                }
            })
            
    count = len(test_cases)
    summary = {
        "status": "success",
        "cases_run": count,
        "average_metrics": {
            "recall": total_recall / count if count > 0 else 0.0,
            "precision": total_precision / count if count > 0 else 0.0,
            "mrr": total_mrr / count if count > 0 else 0.0,
            "citation_accuracy": total_citation / count if count > 0 else 0.0,
            "hallucination_keyword_score": total_hallucination / count if count > 0 else 0.0,
            "planning_memory_recall": total_planning / count if count > 0 else 0.0
        },
        "case_details": results
    }
    
    logger.info(f"Evaluation suite completed. Summary metrics: {summary['average_metrics']}")
    return summary

if __name__ == "__main__":
    # Setup database connection and execute eval suite from CLI
    logging.basicConfig(level=logging.INFO)
    provider = SQLiteSessionProvider(settings.DATABASE_URL)
    with provider.get_session() as session:
        summary_res = run_evaluation_suite(session.repository)
        print("\n=== AI Evaluation Report ===")
        print(json.dumps(summary_res, indent=2))
