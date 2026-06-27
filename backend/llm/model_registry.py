from backend.config.settings import settings
from backend.llm.capabilities import Capability

class ModelRegistry:
    """
    Registry that maps a Capability to the specific model identifier string
    configured in settings.
    """
    
    @staticmethod
    def get_model_for_capability(capability: Capability) -> str:
        if capability == Capability.PLANNING:
            return settings.PLANNING_MODEL
        elif capability == Capability.REASONING:
            return settings.REASONING_MODEL
        elif capability == Capability.EXTRACTION:
            return settings.EXTRACTION_MODEL
        elif capability == Capability.CODING:
            return settings.CODING_MODEL
        elif capability == Capability.EMBEDDING:
            return settings.EMBEDDING_MODEL
        elif capability == Capability.RERANKING:
            return settings.RERANKING_MODEL
        else:
            raise ValueError(f"Unknown capability: {capability}")
