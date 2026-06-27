import json
import logging
from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field

from backend.config.settings import settings
from backend.llm import router, Capability

logger = logging.getLogger(__name__)

class ExecutionStep(BaseModel):
    step_id: str = Field(..., description="Unique identifier for the execution step, e.g. 'step1', 'step2'")
    action: str = Field(..., description="Action type to perform, e.g. 'query_graph_neighbors', 'find_blast_radius', 'query_timeline', 'retrieve_adrs', 'retrieve_incidents', 'query_ownership', 'find_path'")
    parameters: Dict[str, Any] = Field(default_factory=dict, description="Key-value parameters relevant to the specific action")
    description: str = Field(..., description="Human-readable description of what this step does and why")

class ExecutionPlan(BaseModel):
    intent: str = Field(..., description="Classified intent: 'architecture_question', 'debugging', 'root_cause_analysis', 'counterfactual_simulation', 'code_generation', 'documentation', 'timeline_reconstruction', 'incident_investigation'")
    query_class: str = Field(..., description="Classification category: 'architecture', 'incident', 'operational', 'authorship', 'timeline', 'counterfactual', 'general'")
    required_memories: List[str] = Field(default_factory=list, description="List of required memories: 'structural', 'architectural', 'operational', 'failure', 'human', 'documentation'")
    steps: List[ExecutionStep] = Field(default_factory=list, description="Ordered sequence of execution steps to resolve the query")
    reasoning_focus: str = Field(..., description="Focus of reasoning for execution")

def validate_model(model_cls, data):
    """Validates data against a Pydantic model with support for both v1 and v2 API versions."""
    if hasattr(model_cls, "model_validate"):
        return model_cls.model_validate(data)
    else:
        return model_cls(**data)

def clean_json_response(text: str) -> str:
    """Cleans markdown JSON code fences from a text response."""
    text = text.strip()
    if text.startswith("```json"):
        text = text[7:]
    elif text.startswith("```"):
        text = text[3:]
    if text.endswith("```"):
        text = text[:-3]
    return text.strip()

class Planner:
    """
    Planner agent analyzes user queries, classifies intent, and determines
    which memories and execution steps are needed to generate an answer.
    """
    def __init__(self, model_name: str = "z-ai/glm-5.1"):
        self.model_name = model_name

    def plan(self, user_query: str) -> ExecutionPlan:
        """
        Analyzes the user query using the CapabilityRouter (PLANNING) and produces a validated ExecutionPlan.
        """
        prompt = (
            "You are the Planner Agent for an Engineering Intelligence Platform. Your goal is to analyze "
            "a user's query, classify its intent, resolve the required engineering memories, "
            "and generate a structured task graph (execution plan) of steps.\n\n"
            "Here are the categories of intent classification (intent):\n"
            "- 'architecture_question': general questions about how the architecture is designed.\n"
            "- 'debugging': tracing errors, compiler/runtime issues, or unexpected code behavior.\n"
            "- 'root_cause_analysis': investigating historical bugs, regressions, or production postmortems.\n"
            "- 'counterfactual_simulation': evaluating hypothetical modifications (e.g. 'what happens if we remove X?').\n"
            "- 'code_generation': writing new functions, tests, or classes.\n"
            "- 'documentation': looking up ADRs, requirements, guides, or specifications.\n"
            "- 'timeline_reconstruction': chronological audit of deployments, commits, and releases.\n"
            "- 'incident_investigation': tracing outages, alert triggers, or failover events.\n\n"
            "Here are the classifications of query_class:\n"
            "- 'architecture', 'incident', 'operational', 'authorship', 'timeline', 'counterfactual', 'general'\n\n"
            "Here are the memories you can require (required_memories):\n"
            "- 'structural': AST classes/functions, dependencies, graph structures.\n"
            "- 'architectural': ADRs, system design docs.\n"
            "- 'operational': deployments, configs.\n"
            "- 'failure': incident reports, outage logs, postmortems.\n"
            "- 'human': developers, commits, PR reviewers.\n"
            "- 'documentation': documentation guides, architecture overviews (non-ADRs).\n\n"
            "Here are the actions for steps (steps[].action):\n"
            "- 'query_graph_neighbors': query direct dependencies in the graph.\n"
            "- 'find_blast_radius': trace transitive dependencies to find downstream impacts.\n"
            "- 'query_timeline': find sequence of timeline events or commits.\n"
            "- 'retrieve_adrs': fetch ADRs related to concepts.\n"
            "- 'retrieve_incidents': fetch incidents/postmortems.\n"
            "- 'query_ownership': query who owns a file/service or developers involved.\n"
            "- 'find_path': trace path between two nodes in the graph.\n\n"
            "Produce a JSON object matching this schema:\n"
            "{\n"
            '  "intent": "string",\n'
            '  "query_class": "string",\n'
            '  "required_memories": ["string"],\n'
            '  "steps": [\n'
            "    {\n"
            '      "step_id": "string",\n'
            '      "action": "string",\n'
            '      "parameters": {},\n'
            '      "description": "string"\n'
            "    }\n"
            '  ],\n'
            '  "reasoning_focus": "string"\n'
            "}\n\n"
            "Output ONLY the valid raw JSON object matching this structure. Do not wrap in Markdown fences or include any extra text.\n\n"
            f"User Query:\n{user_query}"
        )

        try:
            # Query the PLANNING capability
            response_text = router.generate(
                prompt=prompt,
                capability=Capability.PLANNING,
                temperature=0.0
            )
            cleaned_response = clean_json_response(response_text)
            data = json.loads(cleaned_response)
            return validate_model(ExecutionPlan, data)
        except Exception as e:
            logger.error(f"Failed to generate execution plan from NVIDIA NIM: {e}. Raw response: {response_text if 'response_text' in locals() else 'None'}")
            # Fallback execution plan to prevent complete execution failure
            fallback_plan = {
                "intent": "architecture_question",
                "query_class": "general",
                "required_memories": ["structural"],
                "steps": [],
                "reasoning_focus": "Fallback reasoning focus due to planning failure"
            }
            return validate_model(ExecutionPlan, fallback_plan)
