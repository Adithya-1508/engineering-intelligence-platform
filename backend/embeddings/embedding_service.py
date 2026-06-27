import math
import logging
from typing import List, Optional

from backend.llm import router

logger = logging.getLogger(__name__)

class EmbeddingService:
    """
    Service coordinating text embeddings calculations using BAAI/BGE-M3 via NIM CapabilityRouter.
    Includes vector L2 normalization helper.
    """
    
    @staticmethod
    def get_embeddings(texts: List[str], use_cache: bool = True) -> List[List[float]]:
        """
        Retrieves vector embeddings for a list of text strings.
        """
        if not texts:
            return []
        try:
            vectors = router.embed(texts, use_cache=use_cache)
            return [EmbeddingService.normalize(v) for v in vectors]
        except Exception as e:
            logger.error(f"Failed to generate embeddings: {e}")
            raise

    @staticmethod
    def get_embedding(text: str, use_cache: bool = True) -> List[float]:
        """
        Retrieves the vector embedding for a single text string.
        """
        res = EmbeddingService.get_embeddings([text], use_cache=use_cache)
        return res[0] if res else []

    @staticmethod
    def normalize(vector: List[float]) -> List[float]:
        """
        Normalizes a vector to unit length (L2 normalization).
        """
        if not vector:
            return []
        norm = math.sqrt(sum(val * val for val in vector))
        if norm == 0.0:
            return vector
        return [val / norm for val in vector]

    @staticmethod
    def cosine_similarity(v1: List[float], v2: List[float]) -> float:
        """
        Computes the cosine similarity between two vectors.
        If both are normalized, this is simply the dot product.
        """
        if not v1 or not v2 or len(v1) != len(v2):
            return 0.0
        # Check if already normalized to save compute, or just calculate dot product
        return sum(x * y for x, y in zip(v1, v2))
