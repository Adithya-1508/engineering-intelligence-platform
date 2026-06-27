from typing import List, Set

class RetrievalEvaluator:
    """
    Computes standard retrieval metrics: Recall@K, Precision@K, and Mean Reciprocal Rank (MRR).
    """
    
    @staticmethod
    def compute_recall(retrieved_ids: List[str], ground_truth_ids: List[str], k: int = 5) -> float:
        """
        Recall@K = (Retrieved Ground Truths in top K) / (Total Ground Truths)
        """
        if not ground_truth_ids:
            return 1.0
        
        retrieved_set = set(retrieved_ids[:k])
        gt_set = set(ground_truth_ids)
        intersection = retrieved_set.intersection(gt_set)
        return len(intersection) / len(gt_set)

    @staticmethod
    def compute_precision(retrieved_ids: List[str], ground_truth_ids: List[str], k: int = 5) -> float:
        """
        Precision@K = (Retrieved Ground Truths in top K) / K
        """
        if k <= 0:
            return 0.0
            
        retrieved_set = set(retrieved_ids[:k])
        gt_set = set(ground_truth_ids)
        intersection = retrieved_set.intersection(gt_set)
        return len(intersection) / k

    @staticmethod
    def compute_mrr(retrieved_ids: List[str], ground_truth_ids: List[str]) -> float:
        """
        Mean Reciprocal Rank = 1 / rank of first matched ground truth node.
        """
        gt_set = set(ground_truth_ids)
        if not gt_set:
            return 1.0
            
        for rank, rid in enumerate(retrieved_ids, start=1):
            if rid in gt_set:
                return 1.0 / rank
        return 0.0
