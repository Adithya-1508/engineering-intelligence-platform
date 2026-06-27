import time
import logging
from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field

logger = logging.getLogger(__name__)

# Constants for token pricing (per token)
MODEL_PRICING = {
    "z-ai/glm-5.1": {
        "prompt": 0.07 / 1_000_000,
        "completion": 0.07 / 1_000_000
    },
    "deepseek-ai/deepseek-v4-pro": {
        "prompt": 0.14 / 1_000_000,
        "completion": 0.28 / 1_000_000
    },
    "baai/bge-m3": {
        "prompt": 0.02 / 1_000_000,
        "completion": 0.0
    },
    "nv-rerank-qa-mistral-4b:1": {
        "prompt": 0.02 / 1_000_000,
        "completion": 0.0
    }
}

class TelemetryRecord(BaseModel):
    timestamp: float = Field(default_factory=time.time)
    capability: str
    model_name: str
    latency_seconds: float
    prompt_tokens: int = 0
    completion_tokens: int = 0
    estimated_cost: float = 0.0
    success: bool
    retries: int = 0
    error_message: Optional[str] = None

class TelemetryService:
    """
    Tracks model invocation statistics including token usage, latencies, estimated costs, and errors.
    """
    def __init__(self):
        self.records: List[TelemetryRecord] = []

    def record_call(
        self,
        capability: str,
        model_name: str,
        latency_seconds: float,
        prompt_tokens: int = 0,
        completion_tokens: int = 0,
        success: bool = True,
        retries: int = 0,
        error_message: Optional[str] = None
    ) -> TelemetryRecord:
        # Calculate estimated cost
        cost = 0.0
        pricing = MODEL_PRICING.get(model_name)
        if not pricing:
            # Check prefix matches
            for key, val in MODEL_PRICING.items():
                if model_name.startswith(key) or key.startswith(model_name):
                    pricing = val
                    break
        
        if pricing:
            cost += prompt_tokens * pricing.get("prompt", 0.0)
            cost += completion_tokens * pricing.get("completion", 0.0)
        else:
            # Fallback pricing
            cost += prompt_tokens * (0.10 / 1_000_000)
            cost += completion_tokens * (0.10 / 1_000_000)

        record = TelemetryRecord(
            capability=capability,
            model_name=model_name,
            latency_seconds=latency_seconds,
            prompt_tokens=prompt_tokens,
            completion_tokens=completion_tokens,
            estimated_cost=cost,
            success=success,
            retries=retries,
            error_message=error_message
        )
        self.records.append(record)
        
        logger.info(
            f"[LLM Telemetry] Capability: {capability} | Model: {model_name} | "
            f"Latency: {latency_seconds:.3f}s | Prompt Tokens: {prompt_tokens} | "
            f"Completion Tokens: {completion_tokens} | Cost: ${cost:.8f} | Success: {success}"
        )
        return record

    def get_summary(self) -> Dict[str, Any]:
        total_calls = len(self.records)
        successful_calls = sum(1 for r in self.records if r.success)
        total_cost = sum(r.estimated_cost for r in self.records)
        total_prompt_tokens = sum(r.prompt_tokens for r in self.records)
        total_completion_tokens = sum(r.completion_tokens for r in self.records)
        avg_latency = sum(r.latency_seconds for r in self.records) / total_calls if total_calls > 0 else 0.0
        
        return {
            "total_calls": total_calls,
            "success_rate": (successful_calls / total_calls) if total_calls > 0 else 0.0,
            "total_cost": total_cost,
            "total_prompt_tokens": total_prompt_tokens,
            "total_completion_tokens": total_completion_tokens,
            "average_latency_seconds": avg_latency
        }

    def clear(self):
        self.records.clear()

# Global instanced telemetry tracker
telemetry_service = TelemetryService()
