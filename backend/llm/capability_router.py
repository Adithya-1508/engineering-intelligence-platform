import time
import json
import logging
from typing import Any, Dict, Generator, List, Optional

from backend.llm.base import LLMProvider
from backend.llm.capabilities import Capability
from backend.llm.model_registry import ModelRegistry
from backend.llm.providers.nvidia_provider import NvidiaNIMProvider
from backend.llm.cache import LLMCache
from backend.llm.telemetry import telemetry_service

logger = logging.getLogger(__name__)

def estimate_tokens(text: str) -> int:
    """Helper to estimate token count from a string as a fallback (1 token ≈ 4 characters)."""
    if not text:
        return 0
    return max(1, len(text) // 4)

class CapabilityRouter:
    """
    Central entry point for all LLM capability routing.
    Integrates the SQLite LLM cache, routes to the configured provider,
    and submits cost/token/latency metrics to the telemetry tracker.
    """
    def __init__(self, provider: Optional[LLMProvider] = None):
        self._provider = provider or NvidiaNIMProvider()

    def generate(
        self,
        prompt: str,
        capability: Capability,
        system_instruction: Optional[str] = None,
        response_format: Optional[str] = None,
        temperature: float = 0.0,
        use_cache: bool = True
    ) -> str:
        model_name = ModelRegistry.get_model_for_capability(capability)
        
        # Prepare cache payload key
        cache_payload = {
            "prompt": prompt,
            "system_instruction": system_instruction,
            "response_format": response_format,
            "temperature": temperature
        }
        
        # Check Cache
        if use_cache:
            cached = LLMCache.get(capability.value, model_name, cache_payload)
            if cached is not None:
                # Mock a cached telemetry record with 0 latency
                telemetry_service.record_call(
                    capability=capability.value,
                    model_name=model_name,
                    latency_seconds=0.0,
                    prompt_tokens=estimate_tokens(prompt + (system_instruction or "")),
                    completion_tokens=estimate_tokens(cached),
                    success=True,
                    retries=0
                )
                return cached

        # Execute call and log telemetry
        start_time = time.time()
        success = True
        error_msg = None
        response_text = ""
        prompt_tokens = estimate_tokens(prompt + (system_instruction or ""))
        completion_tokens = 0

        try:
            response_text = self._provider.generate(
                prompt=prompt,
                capability=capability,
                system_instruction=system_instruction,
                response_format=response_format,
                temperature=temperature
            )
            completion_tokens = estimate_tokens(response_text)
            
            # Save to Cache
            if use_cache:
                LLMCache.set(capability.value, model_name, cache_payload, response_text)
                
        except Exception as e:
            success = False
            error_msg = str(e)
            logger.error(f"Error during generate for capability {capability}: {e}")
            raise
        finally:
            latency = time.time() - start_time
            telemetry_service.record_call(
                capability=capability.value,
                model_name=model_name,
                latency_seconds=latency,
                prompt_tokens=prompt_tokens,
                completion_tokens=completion_tokens,
                success=success,
                error_message=error_msg
            )

        return response_text

    def generate_stream(
        self,
        prompt: str,
        capability: Capability,
        system_instruction: Optional[str] = None,
        temperature: float = 0.0,
    ) -> Generator[str, None, None]:
        # Streaming cannot be cached cleanly in SQLite, so we bypass cache
        model_name = ModelRegistry.get_model_for_capability(capability)
        start_time = time.time()
        success = True
        error_msg = None
        full_response = []
        prompt_tokens = estimate_tokens(prompt + (system_instruction or ""))

        try:
            stream = self._provider.generate_stream(
                prompt=prompt,
                capability=capability,
                system_instruction=system_instruction,
                temperature=temperature
            )
            for chunk in stream:
                full_response.append(chunk)
                yield chunk
        except Exception as e:
            success = False
            error_msg = str(e)
            logger.error(f"Error during generate_stream for capability {capability}: {e}")
            raise
        finally:
            latency = time.time() - start_time
            completion_text = "".join(full_response)
            completion_tokens = estimate_tokens(completion_text)
            telemetry_service.record_call(
                capability=capability.value,
                model_name=model_name,
                latency_seconds=latency,
                prompt_tokens=prompt_tokens,
                completion_tokens=completion_tokens,
                success=success,
                error_message=error_msg
            )

    def embed(self, texts: List[str], use_cache: bool = True) -> List[List[float]]:
        if not texts:
            return []
            
        model_name = ModelRegistry.get_model_for_capability(Capability.EMBEDDING)
        
        # Check Cache for individual text items
        results = [None] * len(texts)
        missing_indices = []
        missing_texts = []
        
        for idx, text in enumerate(texts):
            if use_cache:
                cached = LLMCache.get(Capability.EMBEDDING.value, model_name, {"text": text})
                if cached is not None:
                    results[idx] = json.loads(cached)
                    continue
            missing_indices.append(idx)
            missing_texts.append(text)
            
        if not missing_texts:
            # All items were cached!
            return results

        # Fetch missing embeddings
        start_time = time.time()
        success = True
        error_msg = None
        prompt_tokens = sum(estimate_tokens(t) for t in missing_texts)

        try:
            embeddings = self._provider.embed(missing_texts)
            for i, idx in enumerate(missing_indices):
                vector = embeddings[i]
                results[idx] = vector
                if use_cache:
                    LLMCache.set(
                        Capability.EMBEDDING.value,
                        model_name,
                        {"text": texts[idx]},
                        json.dumps(vector)
                    )
        except Exception as e:
            success = False
            error_msg = str(e)
            logger.error(f"Error during embedding generation: {e}")
            raise
        finally:
            latency = time.time() - start_time
            telemetry_service.record_call(
                capability=Capability.EMBEDDING.value,
                model_name=model_name,
                latency_seconds=latency,
                prompt_tokens=prompt_tokens,
                completion_tokens=0,
                success=success,
                error_message=error_msg
            )

        return results

    def rerank(self, query: str, passages: List[str], use_cache: bool = True) -> List[Dict[str, Any]]:
        if not passages:
            return []
            
        model_name = ModelRegistry.get_model_for_capability(Capability.RERANKING)
        cache_payload = {
            "query": query,
            "passages": passages
        }

        # Check Cache
        if use_cache:
            cached = LLMCache.get(Capability.RERANKING.value, model_name, cache_payload)
            if cached is not None:
                return json.loads(cached)

        # Call Reranker NIM
        start_time = time.time()
        success = True
        error_msg = None
        prompt_tokens = estimate_tokens(query) + sum(estimate_tokens(p) for p in passages)
        results = []

        try:
            results = self._provider.rerank(query, passages)
            if use_cache:
                LLMCache.set(Capability.RERANKING.value, model_name, cache_payload, json.dumps(results))
        except Exception as e:
            success = False
            error_msg = str(e)
            logger.error(f"Error during reranking: {e}")
            raise
        finally:
            latency = time.time() - start_time
            telemetry_service.record_call(
                capability=Capability.RERANKING.value,
                model_name=model_name,
                latency_seconds=latency,
                prompt_tokens=prompt_tokens,
                completion_tokens=0,
                success=success,
                error_message=error_msg
            )

        return results

# Global CapabilityRouter
router = CapabilityRouter()
