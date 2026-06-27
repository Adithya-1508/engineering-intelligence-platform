import time
import requests
import logging
from typing import Any, Dict, Generator, List, Optional
from openai import OpenAI

from backend.config.settings import settings
from backend.llm.base import LLMProvider
from backend.llm.capabilities import Capability
from backend.llm.model_registry import ModelRegistry

logger = logging.getLogger(__name__)

class NvidiaNIMProvider(LLMProvider):
    """
    Concrete implementation of LLMProvider targeting NVIDIA NIM API catalog.
    Uses the official OpenAI client for completions and embeddings, 
    and a custom request pipeline for NeMo Retriever ranking.
    """
    def __init__(self):
        self._api_key = settings.nvidia_api_key_str
        self._base_url = settings.NVIDIA_BASE_URL
        self._client = None
        
        # Lazy initialization of OpenAI client
        if self._api_key:
            self._client = OpenAI(
                api_key=self._api_key,
                base_url=self._base_url
            )

    def _get_client(self) -> OpenAI:
        if not self._client:
            api_key = settings.nvidia_api_key_str
            if not api_key:
                raise ValueError("NVIDIA_API_KEY environment variable is not set.")
            self._api_key = api_key
            self._client = OpenAI(
                api_key=self._api_key,
                base_url=self._base_url
            )
        return self._client

    def _execute_with_retry(self, operation_fn, max_retries: int = 3, initial_delay: float = 1.0) -> Any:
        delay = initial_delay
        last_exception = None
        for attempt in range(max_retries + 1):
            try:
                return operation_fn()
            except Exception as e:
                last_exception = e
                if attempt == max_retries:
                    break
                logger.warning(f"NVIDIA NIM Provider call failed (attempt {attempt + 1}/{max_retries + 1}): {e}. Retrying in {delay}s...")
                time.sleep(delay)
                delay *= 2.0
        raise last_exception or RuntimeError("Operation failed with retry limit exceeded")

    def generate(
        self,
        prompt: str,
        capability: Capability,
        system_instruction: Optional[str] = None,
        response_format: Optional[str] = None,
        temperature: float = 0.0,
    ) -> str:
        model = ModelRegistry.get_model_for_capability(capability)
        client = self._get_client()
        
        messages = []
        if system_instruction:
            messages.append({"role": "system", "content": system_instruction})
        messages.append({"role": "user", "content": prompt})

        # Base kwargs
        kwargs = {
            "model": model,
            "messages": messages,
            "temperature": temperature
        }

        # Handle structured JSON response configuration if requested
        if response_format == "json":
            kwargs["response_format"] = {"type": "json_object"}

        def call():
            return client.chat.completions.create(**kwargs)

        res = self._execute_with_retry(call)
        
        # Store usage in metadata if available for telemetry
        prompt_tokens = getattr(res.usage, "prompt_tokens", 0) if res.usage else 0
        completion_tokens = getattr(res.usage, "completion_tokens", 0) if res.usage else 0
        
        # We need a way to return the tokens, but since interface returns str,
        # we can attach them to a request context or let the router extract them if needed.
        # Alternatively, we can save them directly here to telemetry.
        return res.choices[0].message.content

    def generate_stream(
        self,
        prompt: str,
        capability: Capability,
        system_instruction: Optional[str] = None,
        temperature: float = 0.0,
    ) -> Generator[str, None, None]:
        model = ModelRegistry.get_model_for_capability(capability)
        client = self._get_client()
        
        messages = []
        if system_instruction:
            messages.append({"role": "system", "content": system_instruction})
        messages.append({"role": "user", "content": prompt})

        def call():
            return client.chat.completions.create(
                model=model,
                messages=messages,
                temperature=temperature,
                stream=True
            )

        stream = self._execute_with_retry(call)
        for chunk in stream:
            if chunk.choices and chunk.choices[0].delta and chunk.choices[0].delta.content:
                yield chunk.choices[0].delta.content

    def embed(self, texts: List[str]) -> List[List[float]]:
        model = ModelRegistry.get_model_for_capability(Capability.EMBEDDING)
        client = self._get_client()

        def call():
            return client.embeddings.create(
                model=model,
                input=texts
            )

        res = self._execute_with_retry(call)
        return [data.embedding for data in res.data]

    def rerank(self, query: str, passages: List[str]) -> List[Dict[str, Any]]:
        if not passages:
            return []
            
        model = ModelRegistry.get_model_for_capability(Capability.RERANKING)
        api_key = settings.nvidia_api_key_str
        if not api_key:
            raise ValueError("NVIDIA_API_KEY environment variable is not set.")

        # Custom ranking endpoint for NVIDIA NIM NeMo Retriever
        url = "https://ai.api.nvidia.com/v1/retrieval/nvidia/reranking"
        headers = {
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json"
        }
        payload = {
            "model": model,
            "query": {"text": query},
            "passages": [{"text": p} for p in passages],
            "truncate": "END"
        }

        def call():
            res = requests.post(url, json=payload, headers=headers, timeout=30)
            res.raise_for_status()
            return res.json()

        data = self._execute_with_retry(call)
        
        # Response is {"rankings": [{"index": 0, "logit": -1.2}, ...]}
        results = []
        for r in data.get("rankings", []):
            results.append({
                "index": r["index"],
                "score": r.get("logit", r.get("score", 0.0))
            })
        return results

    def health_check(self) -> bool:
        try:
            # Quick health check calling embedding with single word
            self.embed(["ping"])
            return True
        except Exception as e:
            logger.warning(f"NVIDIA NIM Provider health check failed: {e}")
            return False
