from __future__ import annotations
import logging
from typing import Any, Dict, Generator, Optional, TYPE_CHECKING

from backend.database.repository_interface import GraphRepository
from backend.planning.planner import Planner, ExecutionPlan, ExecutionStep
if TYPE_CHECKING:
    from backend.reasoning.reasoning_engine import ReasoningEngine
from backend.reasoning.counterfactual import CounterfactualEngine, CounterfactualAnalysis

logger = logging.getLogger(__name__)

class AgentOrchestrator:
    """
    AgentOrchestrator coordinates the planning, step execution (with retry logic),
    and reasoning/counterfactual synthesis for engineering queries.
    """
    def __init__(
        self,
        repo: GraphRepository,
        planner: Planner,
        reasoning_engine: ReasoningEngine,
        counterfactual_engine: CounterfactualEngine
    ):
        self.repo = repo
        self.planner = planner
        self.reasoning_engine = reasoning_engine
        self.counterfactual_engine = counterfactual_engine

    def query(self, user_query: str) -> Dict[str, Any]:
        """
        Executes the full pipeline:
        1. Calls planner.plan(user_query) to get the ExecutionPlan.
        2. Executes the plan steps to compile evidence and context (with a retry policy).
        3. Feeds query into reasoning_engine or counterfactual_engine based on query class.
        4. Returns the final structured response.
        """
        # Step 1: Formulate execution plan
        plan = self.planner.plan(user_query)

        # Step 2: Execute steps with retry policy
        collected_evidence = {}
        for step in plan.steps:
            step_result = None
            max_attempts = 4  # 1 initial + 3 retries
            last_exception = None
            success = False

            for attempt in range(max_attempts):
                try:
                    step_result = self.reasoning_engine.execute_step(step)
                    success = True
                    break
                except Exception as e:
                    logger.warning(
                        f"Step {step.step_id} failed on attempt {attempt + 1} with exception: {e}"
                    )
                    last_exception = e

            if not success:
                # If we failed after all attempts, raise the exception or fallback to error response
                # Let's raise the last exception, but we can also store partial error info.
                logger.error(f"Step {step.step_id} failed completely after {max_attempts} attempts.")
                if last_exception:
                    raise last_exception
                else:
                    raise RuntimeError(f"Step {step.step_id} failed with no exception recorded.")

            collected_evidence[step.step_id] = {
                "step": step.dict() if hasattr(step, "dict") else step.model_dump(),
                "result": step_result
            }

        # Step 3: Route query to reasoning_engine or counterfactual_engine
        if plan.query_class == "counterfactual":
            # Extract target_entity and change_description
            target_entity = None
            change_description = None
            for step in plan.steps:
                if step.action == "find_blast_radius":
                     params = step.parameters or {}
                     target_entity = params.get("node_id") or params.get("entity_id") or params.get("file_path")
                     change_description = params.get("change_description") or step.description
                     break
            
            if not target_entity:
                target_entity = user_query
                change_description = "Hypothetical change"

            result = self.counterfactual_engine.simulate_change(
                target_entity=target_entity,
                change_description=change_description
            )
            
            # Format markdown answer
            impacted_str = "\n".join(f"- `{entity}`" for entity in result.impacted_entities) if result.impacted_entities else "- None"
            consequences_str = "\n".join(f"- {c}" for c in result.predicted_consequences) if result.predicted_consequences else "- None"
            regressions_str = "\n".join(f"- {r}" for r in result.potential_regressions) if result.potential_regressions else "- None"
            mitigations_str = "\n".join(f"- {m}" for m in result.mitigation_recommendations) if result.mitigation_recommendations else "- None"

            final_ans = (
                f"### Counterfactual Analysis: `{target_entity}`\n"
                f"**Proposed Change:** {change_description}\n\n"
                f"**Blast Radius level:** {result.blast_radius_level}\n\n"
                f"#### Impacted Entities:\n{impacted_str}\n\n"
                f"#### Predicted Consequences:\n{consequences_str}\n\n"
                f"#### Potential Regressions:\n{regressions_str}\n\n"
                f"#### Mitigation Recommendations:\n{mitigations_str}"
            )

            from backend.agent.trace import ExecutionTrace, TraceStep
            from backend.reasoning.reasoning_engine import ReasoningResponse
            trace = ExecutionTrace(
                steps=[
                    TraceStep(
                        phase="planning",
                        status="success",
                        message="Identified counterfactual blast-radius query.",
                        output={"plan": plan.dict() if hasattr(plan, "dict") else plan.model_dump()},
                        duration_ms=0.0
                    ),
                    TraceStep(
                        phase="execution",
                        status="success",
                        message=f"Simulated change blast-radius for target node: {target_entity}",
                        output={"result": result.dict() if hasattr(result, "dict") else result.model_dump()},
                        duration_ms=0.0
                    )
                ],
                total_duration_ms=0.0,
                token_cost_usd=0.0
            )

            wrapped_result = ReasoningResponse(
                query_class=plan.query_class,
                execution_plan=plan,
                collected_evidence={"step1": {"step": plan.steps[0].dict() if plan.steps else {}, "result": result.dict() if hasattr(result, "dict") else result.model_dump(), "success": True}},
                reasoning_summary=f"Traced neighbors and transitive dependencies for '{target_entity}'.",
                final_answer=final_ans,
                confidence=0.9,
                sources=[target_entity] + result.impacted_entities,
                reasoning_path=[target_entity] + result.impacted_entities[:4],
                retrieval_statistics={"documents_retrieved": 0, "documents_reranked": 0},
                execution_trace=trace
            )
            result = wrapped_result
        else:
            result = self.reasoning_engine.answer_query(user_query)

        # Step 4: Return final structured response
        if hasattr(result, "dict"):
            return result.dict()
        elif hasattr(result, "model_dump"):
            return result.model_dump()
        else:
            return result

    def query_stream(self, user_query: str) -> Generator[Dict[str, Any], None, None]:
        """
        Yields progress updates and tokens dynamically.
        """
        # Yield planning status
        yield {"status": "planning", "message": "Formulating execution plan..."}
        plan = self.planner.plan(user_query)

        # Yield executed plan
        plan_dict = plan.dict() if hasattr(plan, "dict") else plan.model_dump()
        yield {"status": "executing", "plan": plan_dict}

        # Execute steps
        collected_evidence = {}
        for step in plan.steps:
            step_result = None
            max_attempts = 4  # 1 initial + 3 retries
            last_exception = None
            success = False

            for attempt in range(max_attempts):
                try:
                    step_result = self.reasoning_engine.execute_step(step)
                    success = True
                    break
                except Exception as e:
                    logger.warning(
                        f"Step {step.step_id} failed on attempt {attempt + 1} with exception: {e}"
                    )
                    last_exception = e

            if not success:
                logger.error(f"Step {step.step_id} failed completely after {max_attempts} attempts in stream.")
                if last_exception:
                    raise last_exception
                else:
                    raise RuntimeError(f"Step {step.step_id} failed with no exception recorded in stream.")

            collected_evidence[step.step_id] = {
                "step": step.dict() if hasattr(step, "dict") else step.model_dump(),
                "result": step_result
            }

            # Yield step execution update
            yield {
                "status": "step_executed",
                "step_id": step.step_id,
                "action": step.action
            }

        # Yield reasoning status
        yield {
            "status": "reasoning",
            "message": "Synthesizing evidence and path histories..."
        }

        # Route query to reasoning_engine or counterfactual_engine
        if plan.query_class == "counterfactual":
            target_entity = None
            change_description = None
            for step in plan.steps:
                if step.action == "find_blast_radius":
                     params = step.parameters or {}
                     target_entity = params.get("node_id") or params.get("entity_id") or params.get("file_path")
                     change_description = params.get("change_description") or step.description
                     break
            
            if not target_entity:
                target_entity = user_query
                change_description = "Hypothetical change"

            result = self.counterfactual_engine.simulate_change(
                target_entity=target_entity,
                change_description=change_description
            )
            
            # Format markdown answer
            impacted_str = "\n".join(f"- `{entity}`" for entity in result.impacted_entities) if result.impacted_entities else "- None"
            consequences_str = "\n".join(f"- {c}" for c in result.predicted_consequences) if result.predicted_consequences else "- None"
            regressions_str = "\n".join(f"- {r}" for r in result.potential_regressions) if result.potential_regressions else "- None"
            mitigations_str = "\n".join(f"- {m}" for m in result.mitigation_recommendations) if result.mitigation_recommendations else "- None"

            final_ans = (
                f"### Counterfactual Analysis: `{target_entity}`\n"
                f"**Proposed Change:** {change_description}\n\n"
                f"**Blast Radius level:** {result.blast_radius_level}\n\n"
                f"#### Impacted Entities:\n{impacted_str}\n\n"
                f"#### Predicted Consequences:\n{consequences_str}\n\n"
                f"#### Potential Regressions:\n{regressions_str}\n\n"
                f"#### Mitigation Recommendations:\n{mitigations_str}"
            )

            from backend.agent.trace import ExecutionTrace, TraceStep
            from backend.reasoning.reasoning_engine import ReasoningResponse
            trace = ExecutionTrace(
                steps=[
                    TraceStep(
                        phase="planning",
                        status="success",
                        message="Identified counterfactual blast-radius query.",
                        output={"plan": plan.dict() if hasattr(plan, "dict") else plan.model_dump()},
                        duration_ms=0.0
                    ),
                    TraceStep(
                        phase="execution",
                        status="success",
                        message=f"Simulated change blast-radius for target node: {target_entity}",
                        output={"result": result.dict() if hasattr(result, "dict") else result.model_dump()},
                        duration_ms=0.0
                    )
                ],
                total_duration_ms=0.0,
                token_cost_usd=0.0
            )

            wrapped_result = ReasoningResponse(
                query_class=plan.query_class,
                execution_plan=plan,
                collected_evidence={"step1": {"step": plan.steps[0].dict() if plan.steps else {}, "result": result.dict() if hasattr(result, "dict") else result.model_dump(), "success": True}},
                reasoning_summary=f"Traced neighbors and transitive dependencies for '{target_entity}'.",
                final_answer=final_ans,
                confidence=0.9,
                sources=[target_entity] + result.impacted_entities,
                reasoning_path=[target_entity] + result.impacted_entities[:4],
                retrieval_statistics={"documents_retrieved": 0, "documents_reranked": 0},
                execution_trace=trace
            )
            result = wrapped_result
        else:
            result = self.reasoning_engine.answer_query(user_query)

        final_response_dict = result.dict() if hasattr(result, "dict") else result.model_dump()

        # Yield completed response
        yield {"status": "completed", "response": final_response_dict}
