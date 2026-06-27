from typing import List, Set

class PlanningEvaluator:
    """
    Evaluates Planner accuracy by comparing memory selection and execution plan steps.
    """
    
    @staticmethod
    def evaluate_memories(selected_memories: List[str], expected_memories: List[str]) -> float:
        """
        Recall of expected memories.
        1.0 means all expected memories were correctly identified.
        """
        if not expected_memories:
            return 1.0
            
        selected_set = {m.lower().strip() for m in selected_memories}
        expected_set = {m.lower().strip() for m in expected_memories}
        
        matches = selected_set.intersection(expected_set)
        return len(matches) / len(expected_set)

    @staticmethod
    def evaluate_steps_coverage(actual_actions: List[str], expected_actions: List[str]) -> float:
        """
        Matches expected actions in execution steps.
        """
        if not expected_actions:
            return 1.0
            
        actual_set = set(actual_actions)
        expected_set = set(expected_actions)
        matches = actual_set.intersection(expected_set)
        return len(matches) / len(expected_set)
