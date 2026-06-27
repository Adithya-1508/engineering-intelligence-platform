import time
import logging
from typing import Any, Dict, List, Optional
from pydantic import BaseModel

from backend.database.repository_interface import GraphRepository
from backend.planning.planner import ExecutionPlan, ExecutionStep

logger = logging.getLogger(__name__)

class AgentExecutor:
    """
    Executes a Task Graph (the steps in an ExecutionPlan) sequentially.
    Handles retry policies, state propagation, and telemetry tracing for tasks.
    """
    def __init__(self, step_executor_fn):
        """
        Args:
            step_executor_fn: A function that takes an ExecutionStep and returns a execution Dict results.
                              Typically ReasoningEngine.execute_step.
        """
        self.step_executor_fn = step_executor_fn

    def execute_plan(
        self,
        plan: ExecutionPlan,
        on_step_complete_cb = None
    ) -> Dict[str, Any]:
        """
        Executes all steps in the plan, collecting evidence and handling retries.
        """
        collected_evidence = {}
        
        for step in plan.steps:
            step_id = step.step_id
            action = step.action
            logger.info(f"[AgentExecutor] Executing Task: {step_id} - Action: {action}")
            
            step_start = time.time()
            max_attempts = 4  # 1 initial + 3 retries
            last_exception = None
            success = False
            step_result = None
            retries_run = 0

            for attempt in range(max_attempts):
                try:
                    # Execute the step using the bound runner function
                    step_result = self.step_executor_fn(step)
                    if step_result and "error" in step_result and not attempt == max_attempts - 1:
                        # Treat returned error as warning and retry
                        logger.warning(f"[AgentExecutor] Step {step_id} returned error on attempt {attempt+1}: {step_result['error']}")
                        retries_run += 1
                        time.sleep(0.5)
                        continue
                    success = True
                    break
                except Exception as e:
                    logger.warning(
                        f"[AgentExecutor] Step {step_id} failed on attempt {attempt + 1} with error: {e}"
                    )
                    last_exception = e
                    retries_run += 1
                    time.sleep(0.5)

            if not success:
                logger.error(f"[AgentExecutor] Task {step_id} failed completely after {max_attempts} attempts.")
                step_result = {
                    "error": f"Execution failed after {max_attempts} attempts. Last error: {str(last_exception)}"
                }

            # State propagation: merge step result into collected evidence
            duration = (time.time() - step_start) * 1000.0
            collected_evidence[step_id] = {
                "step": step.dict() if hasattr(step, "dict") else step.model_dump(),
                "result": step_result,
                "duration_ms": duration,
                "retries": retries_run,
                "success": success
            }

            if on_step_complete_cb:
                try:
                    on_step_complete_cb(step_id, action, step_result)
                except Exception as cb_err:
                    logger.warning(f"Callback on step complete failed: {cb_err}")

        return collected_evidence
