from typing import List, Set

class ReasoningEvaluator:
    """
    Evaluates final synthesized reasoning: checks citation accuracy and heuristic hallucination rates.
    """
    
    @staticmethod
    def compute_citation_accuracy(cited_sources: List[str], retrieved_ids: List[str]) -> float:
        """
        Verify what proportion of cited sources were actually retrieved in the context.
        An LLM citing sources not present in context is hallucinating citations.
        """
        if not cited_sources:
            return 1.0
            
        retrieved_set = set(retrieved_ids)
        valid_citations = sum(1 for source in cited_sources if source in retrieved_set)
        return valid_citations / len(cited_sources)

    @staticmethod
    def compute_hallucination_score(answer_text: str, ground_truth_keywords: List[str]) -> float:
        """
        Calculates a simple coverage heuristic indicating the proportion of correct keywords found.
        Returns a score in [0.0, 1.0], where 1.0 means all keywords matched.
        """
        if not ground_truth_keywords:
            return 1.0
            
        ans_lower = answer_text.lower()
        matched = sum(1 for kw in ground_truth_keywords if kw.lower() in ans_lower)
        return matched / len(ground_truth_keywords)
