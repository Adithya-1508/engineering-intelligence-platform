import json
import logging
from typing import List, Optional
from pydantic import BaseModel, Field

from backend.config.settings import settings
from backend.llm import router, Capability

logger = logging.getLogger(__name__)

class ADRSummary(BaseModel):
    """Structured summary of an Architectural Decision Record (ADR)."""
    status: str = Field(..., description="The status of the ADR (e.g., accepted, proposed, superseded, deprecated)")
    intent: str = Field(..., description="The core intent, background context, or problem statement (architectural intent)")
    tech_decisions: List[str] = Field(..., description="The key technical decisions made in this record")
    key_consequences: List[str] = Field(..., description="Key consequences, trade-offs, and downstream impacts resulting from the decisions")

class IncidentSummary(BaseModel):
    """Structured summary of an Incident Report."""
    root_cause: str = Field(..., description="The primary root cause of the incident")
    mitigated_by: str = Field(..., description="What or who mitigated the incident")
    mitigation_steps: List[str] = Field(..., description="Specific steps taken to mitigate and resolve the incident")
    timeline: List[str] = Field(..., description="Chronological sequence of key events or milestones during the incident")
    regression_risk: str = Field(..., description="Assessment of regression risks or potential future occurrences")
    lessons_learned: List[str] = Field(..., description="Key lessons learned and structural improvements to prevent recurrence")

class RelationshipInference(BaseModel):
    """Inferred semantic relationship between entities (code files/symbols)."""
    source: str = Field(..., description="The source entity or file path initiating the relationship (e.g. class/function name, or file path)")
    target: str = Field(..., description="The target entity or file path receiving the relationship")
    relationship: str = Field(..., description="The semantic relationship type (e.g., 'implements', 'protects', 'depends_on')")
    confidence: float = Field(..., description="A confidence score between 0.0 and 1.0")
    evidence: List[str] = Field(..., description="List of evidence/quotes/snippets supporting this relationship")

class RelationshipInferenceList(BaseModel):
    """Container for a list of relationship inferences."""
    relationships: List[RelationshipInference]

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

def summarize_adr(content: str, model_name: Optional[str] = None) -> ADRSummary:
    """
    Summarizes an Architectural Decision Record (ADR) content using the Capability Router (EXTRACTION).
    """
    prompt = (
        "You are a Senior Software Architect. Summarize the following Architectural Decision Record (ADR) "
        "content into a structured JSON object matching the schema below.\n\n"
        "Schema:\n"
        "{\n"
        '  "status": "string (e.g. accepted, proposed, superseded, deprecated)",\n'
        '  "intent": "string (architectural intent, problem context, or background)",\n'
        '  "tech_decisions": ["string (key technical decisions made in this record)"],\n'
        '  "key_consequences": ["string (key consequences, side-effects, or trade-offs)"]\n'
        "}\n\n"
        "Ensure all fields are present, using empty strings or empty arrays if no relevant information is found.\n"
        "Return ONLY the raw JSON object, without any Markdown wrappers, explanations, or metadata.\n\n"
        f"ADR Content:\n{content}"
    )
    
    # Check key configuration
    if not settings.nvidia_api_key_str:
        raise ValueError("Google Gemini API Key is not configured. Please set GEMINI_API_KEY.") # raise matches old behavior test expectation exactly

    try:
        response_text = router.generate(
            prompt=prompt,
            capability=Capability.EXTRACTION,
            temperature=0.0
        )
        cleaned_response = clean_json_response(response_text)
        data = json.loads(cleaned_response)
        return validate_model(ADRSummary, data)
    except Exception as e:
        logger.error(f"Failed to parse ADR summary from NVIDIA NIM response: {e}. Raw response: {response_text if 'response_text' in locals() else 'None'}")
        raise

def summarize_incident(content: str, model_name: Optional[str] = None) -> IncidentSummary:
    """
    Summarizes an Incident Report content using the Capability Router (EXTRACTION).
    """
    prompt = (
        "You are a Staff Site Reliability Engineer. Summarize the following Incident Report "
        "into a structured JSON object matching the schema below.\n\n"
        "Schema:\n"
        "{\n"
        '  "root_cause": "string (primary root cause of the incident)",\n'
        '  "mitigated_by": "string (what/who mitigated the incident)",\n'
        '  "mitigation_steps": ["string (steps taken to mitigate and resolve)"],\n'
        '  "timeline": ["string (chronological sequence of events/milestones)"],\n'
        '  "regression_risk": "string (assessment of regression risks)",\n'
        '  "lessons_learned": ["string (key lessons or actions to prevent recurrence)"]\n'
        "}\n\n"
        "Ensure all fields are present, using empty strings or empty arrays if no relevant information is found.\n"
        "Return ONLY the raw JSON object, without any Markdown wrappers, explanations, or metadata.\n\n"
        f"Incident Report:\n{content}"
    )

    if not settings.nvidia_api_key_str:
        raise ValueError("Google Gemini API Key is not configured. Please set GEMINI_API_KEY.")

    try:
        response_text = router.generate(
            prompt=prompt,
            capability=Capability.EXTRACTION,
            temperature=0.0
        )
        cleaned_response = clean_json_response(response_text)
        data = json.loads(cleaned_response)
        return validate_model(IncidentSummary, data)
    except Exception as e:
        logger.error(f"Failed to parse Incident summary from NVIDIA NIM response: {e}. Raw response: {response_text if 'response_text' in locals() else 'None'}")
        raise

def infer_relationships(
    source_code: str, 
    file_path: str, 
    context_files: Optional[List[str]] = None,
    model_name: Optional[str] = None
) -> List[RelationshipInference]:
    """
    Infers high-level semantic relationships between code files/symbols using the Capability Router.
    """
    context_str = ", ".join(context_files) if context_files else "None"
    
    prompt = (
        "You are a Senior Code Analyzer. Analyze the following source code and infer semantic "
        "relationships (e.g., 'implements', 'protects', 'depends_on', 'calls', 'extends') "
        "between this file/its symbols and other files/symbols. "
        "Provide your output as a structured JSON object containing a list of relationships matching the schema below.\n\n"
        "Schema:\n"
        "{\n"
        '  "relationships": [\n'
        "    {\n"
        '      "source": "string (the source file path or symbol name initiating the relationship)",\n'
        '      "target": "string (the target file path or symbol name being related to)",\n'
        '      "relationship": "string (the type of semantic relationship, e.g. implements, protects, depends_on)",\n'
        '      "confidence": float (between 0.0 and 1.0),\n'
        '      "evidence": ["string (code snippets, comments, or imports supporting this)"]\n'
        "    }\n"
        "  ]\n"
        "}\n\n"
        "Ensure all fields are present, and the response contains ONLY the raw JSON object.\n"
        "Return ONLY the raw JSON object, without any Markdown wrappers, explanations, or metadata.\n\n"
        f"Main File Path: {file_path}\n"
        f"Workspace Context Files: {context_str}\n\n"
        f"Source Code:\n{source_code}"
    )

    if not settings.nvidia_api_key_str:
        raise ValueError("Google Gemini API Key is not configured. Please set GEMINI_API_KEY.")
    
    try:
        response_text = router.generate(
            prompt=prompt,
            capability=Capability.EXTRACTION,
            temperature=0.0
        )
        cleaned_response = clean_json_response(response_text)
        data = json.loads(cleaned_response)
        validated_list = validate_model(RelationshipInferenceList, data)
        return validated_list.relationships
    except Exception as e:
        logger.error(f"Failed to parse relationship inferences from NVIDIA NIM response: {e}. Raw response: {response_text if 'response_text' in locals() else 'None'}")
        raise

class AIExtractor:
    """Class wrapper for AI extraction logic using CapabilityRouter."""
    def __init__(self, model_name: str = "z-ai/glm-5.1"):
        self.model_name = model_name

    def summarize_adr(self, content: str) -> ADRSummary:
        """Summarizes an Architectural Decision Record (ADR)."""
        return summarize_adr(content, model_name=self.model_name)

    def summarize_incident(self, content: str) -> IncidentSummary:
        """Summarizes an Incident Report."""
        return summarize_incident(content, model_name=self.model_name)

    def infer_relationships(
        self, 
        source_code: str, 
        file_path: str, 
        context_files: Optional[List[str]] = None
    ) -> List[RelationshipInference]:
        """Infers high-level semantic relationships between code files/symbols."""
        return infer_relationships(source_code, file_path, context_files, model_name=self.model_name)
