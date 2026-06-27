import time
from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field

class TraceStep(BaseModel):
    phase: str = Field(..., description="Phase identifier: 'planning', 'memory_selection', 'retrieval', 'reranking', 'execution', 'reasoning'")
    status: str = Field(..., description="Status: 'success', 'failure', 'skipped'")
    message: str = Field(..., description="Descriptive progress message")
    output: Dict[str, Any] = Field(default_factory=dict, description="Detailed phase outputs and telemetry")
    duration_ms: float = Field(0.0, description="Duration in milliseconds")

class ExecutionTrace(BaseModel):
    steps: List[TraceStep] = Field(default_factory=list, description="Sequence of execution trace steps")
    total_duration_ms: float = Field(0.0, description="Total execution duration in milliseconds")
    token_cost_usd: float = Field(0.0, description="Estimated total cost in USD")

class TraceCollector:
    """
    Utility class to collect trace steps during query execution.
    """
    def __init__(self):
        self.steps: List[TraceStep] = []
        self.start_time = time.time()

    def add_step(self, phase: str, status: str, message: str, output: Dict[str, Any], start_step_time: float) -> None:
        duration = (time.time() - start_step_time) * 1000.0
        step = TraceStep(
            phase=phase,
            status=status,
            message=message,
            output=output,
            duration_ms=duration
        )
        self.steps.append(step)

    def finalize(self, total_cost: float = 0.0) -> ExecutionTrace:
        total_duration = (time.time() - self.start_time) * 1000.0
        return ExecutionTrace(
            steps=self.steps,
            total_duration_ms=total_duration,
            token_cost_usd=total_cost
        )
