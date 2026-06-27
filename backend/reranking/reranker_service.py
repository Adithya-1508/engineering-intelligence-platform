import logging
from typing import Any, Dict, List, Tuple

from backend.llm import router

logger = logging.getLogger(__name__)

class RerankerService:
    """
    Integrates the NVIDIA NIM NeMo Retriever Reranking model (nv-rerank-qa-mistral-4b:1)
    to calculate logit scores representing passage relevance relative to a query.
    """
    
    @staticmethod
    def rerank(query: str, passages: List[str], use_cache: bool = True) -> List[Tuple[int, float]]:
        """
        Reranks passages against a query.
        Returns a sorted list of (index, logit_score) tuples, descending (highest relevance first).
        """
        if not passages:
            return []
            
        try:
            # Call router to fetch ranks
            raw_results = router.rerank(query=query, passages=passages, use_cache=use_cache)
            
            # Sort results by score (highest logit first)
            sorted_results = sorted(raw_results, key=lambda x: x["score"], reverse=True)
            
            return [(r["index"], r["score"]) for r in sorted_results]
            
        except Exception as e:
            logger.error(f"Failed to rerank passages: {e}. Falling back to default ordering.")
            # Fallback: return index with descending dummy scores
            return [(idx, 0.0) for idx in range(len(passages))]
