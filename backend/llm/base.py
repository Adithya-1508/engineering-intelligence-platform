from abc import ABC, abstractmethod
from typing import Any, Dict, Generator, List, Optional
from backend.llm.capabilities import Capability

class LLMProvider(ABC):
    """
    Abstract interface for LLM service providers.
    Supports chat completion, streaming, embeddings generation, and reranking.
    """
    
    @abstractmethod
    def generate(
        self,
        prompt: str,
        capability: Capability,
        system_instruction: Optional[str] = None,
        response_format: Optional[str] = None,
        temperature: float = 0.0,
    ) -> str:
        """
        Executes a non-streaming chat completion request for the specified capability.
        """
        pass

    @abstractmethod
    def generate_stream(
        self,
        prompt: str,
        capability: Capability,
        system_instruction: Optional[str] = None,
        temperature: float = 0.0,
    ) -> Generator[str, None, None]:
        """
        Executes a streaming chat completion request for the specified capability.
        """
        pass

    @abstractmethod
    def embed(self, texts: List[str]) -> List[List[float]]:
        """
        Generates vector embeddings for a list of strings.
        """
        pass

    @abstractmethod
    def rerank(self, query: str, passages: List[str]) -> List[Dict[str, Any]]:
        """
        Reranks a list of candidate passages against a query.
        Returns a list of dictionaries with keys "index" and "score" (logit).
        """
        pass

    @abstractmethod
    def health_check(self) -> bool:
        """
        Verifies connection and authorization status with the provider's remote servers.
        """
        pass
