import re
import logging
from typing import Dict, List

logger = logging.getLogger(__name__)

class CodingEvaluator:
    """
    Evaluates LLM generated code blocks for python compilation and simple static correctness.
    """
    
    @staticmethod
    def extract_code_blocks(text: str) -> List[str]:
        """Extracts python code blocks delimited by triple backticks."""
        pattern = r"```python\s*(.*?)\s*```"
        return re.findall(pattern, text, re.DOTALL)

    @classmethod
    def evaluate_code(cls, answer_text: str) -> Dict[str, float]:
        """
        Extracts and attempts compilation on python code blocks inside the text.
        Returns:
            Dict containing 'compilation_success_rate' and 'code_blocks_count'.
        """
        code_blocks = cls.extract_code_blocks(answer_text)
        if not code_blocks:
            return {"compilation_success_rate": 1.0, "code_blocks_count": 0.0}
            
        successes = 0
        for block in code_blocks:
            try:
                # Attempt to parse as AST to verify compilation
                compile(block, "<string>", "exec")
                successes += 1
            except SyntaxError as se:
                logger.warning(f"Static compilation check failed for generated code block: {se}")
                
        return {
            "compilation_success_rate": successes / len(code_blocks),
            "code_blocks_count": float(len(code_blocks))
        }
