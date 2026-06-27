import json
import logging
from typing import List, Optional
from pydantic import BaseModel, Field

from backend.config.settings import settings
from backend.database.repository_interface import GraphRepository
from backend.llm import router, Capability

logger = logging.getLogger(__name__)

class CounterfactualAnalysis(BaseModel):
    """Structured response containing counterfactual analysis results."""
    impacted_entities: List[str] = Field(..., description="List of entity IDs (files, classes, services) directly or indirectly impacted")
    blast_radius_level: str = Field(..., description="Blast radius scale classification (e.g., 'Low', 'Medium', 'High')")
    predicted_consequences: List[str] = Field(..., description="Specific logical, architectural, or structural consequences of this change")
    potential_regressions: List[str] = Field(..., description="Risks, bugs, or regression scenarios introduced by the modification")
    mitigation_recommendations: List[str] = Field(..., description="Recommended actions or validations to prevent regression")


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


class CounterfactualEngine:
    """
    Counterfactual Engine simulates 'what-if' scenarios by assessing structural/architectural changes
    in the codebase graph and invoking LLM-driven prediction over downstream dependencies.
    """
    def __init__(self, repo: Optional[GraphRepository] = None, model_name: str = "z-ai/glm-5.1"):
        self.repo = repo
        self.model_name = model_name

    def get_graph_context(self, target_entity: str) -> str:
        """
        Retrieves local structural context for a target entity from the graph repository,
        including neighboring nodes and directed edges.
        """
        if not self.repo:
            return "No graph repository context available."
        
        try:
            # Retrieve neighbors of the target entity
            neighbors = self.repo.find_neighbors(target_entity, direction="both")
            if not neighbors:
                return f"No direct graph neighbors found for '{target_entity}'."
            
            context_lines = []
            context_lines.append(f"Target Entity: {target_entity}")
            context_lines.append("Graph Neighbors and Connections:")
            
            seen_edges = set()
            for n in neighbors:
                context_lines.append(f"- Neighbor Entity: {n.id} (Type: {n.type})")
                # Fetch relationships/edges connecting target and neighbor
                edges = self.repo.get_edges(source_id=target_entity, target_id=n.id) + \
                        self.repo.get_edges(source_id=n.id, target_id=target_entity)
                
                for e in edges:
                    edge_key = (e.source_id, e.target_id, str(e.type))
                    if edge_key not in seen_edges:
                        seen_edges.add(edge_key)
                        context_lines.append(f"  Connection: {e.source_id} --({e.type})--> {e.target_id}")
            
            return "\n".join(context_lines)
        except Exception as e:
            logger.warning(f"Failed to extract graph context for counterfactual analysis of {target_entity}: {e}")
            return f"Error retrieving graph context for '{target_entity}'."

    def analyze_change(self, target_entity: str, change_description: str) -> CounterfactualAnalysis:
        """
        Simulates and predicts the downstream impact of a change on a target entity.
        """
        graph_context = self.get_graph_context(target_entity)
        
        prompt = f"""You are a Staff Software Architect and Counterfactual Reasoning Engine. Your goal is to analyze a hypothetical change to a codebase component, evaluate the structural dependencies from graph context, and predict the downstream impacts, blast radius, potential regressions, and mitigations.

Here is the context about the target entity and its immediate graph neighbors:
{graph_context}

Proposed Change:
Altering target entity: '{target_entity}'
Description of change: '{change_description}'

Provide your analysis as a structured JSON object matching the schema below.
Schema:
{{
  "impacted_entities": ["string (ID of file, class, or service impacted)"],
  "blast_radius_level": "string ('Low', 'Medium', or 'High') description of extent of impact",
  "predicted_consequences": ["string (specific consequences to architecture or functionality)"],
  "potential_regressions": ["string (failure modes, broken dependencies, or potential bugs)"],
  "mitigation_recommendations": ["string (recommended code fixes, unit tests, or checks to execute)"]
}}

Ensure all fields are present, using empty arrays if no relevant information is found.
Return ONLY the raw JSON object, without any Markdown wrappers, explanations, or metadata."""

        try:
            response_text = router.generate(
                prompt=prompt,
                capability=Capability.REASONING,
                temperature=0.0
            )
            cleaned_response = clean_json_response(response_text)
            data = json.loads(cleaned_response)
            return validate_model(CounterfactualAnalysis, data)
        except Exception as e:
            logger.error(f"Failed to parse counterfactual analysis response: {e}. Raw response: {response_text if 'response_text' in locals() else 'None'}")
            raise

    def simulate_change(self, target_entity: str, change_description: str = "") -> CounterfactualAnalysis:
        """
        Simulates and predicts the downstream impact of a change on a target entity.
        """
        if not change_description:
            change_description = "Hypothetical change"
        return self.analyze_change(target_entity, change_description)
