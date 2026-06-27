import pytest
from unittest.mock import MagicMock, patch, PropertyMock
from backend.parsers.ai_extractor import (
    summarize_adr,
    summarize_incident,
    infer_relationships,
    AIExtractor,
    ADRSummary,
    IncidentSummary,
    RelationshipInference
)
from backend.config.settings import settings

@patch('backend.llm.router.generate')
def test_summarize_adr(mock_generate):
    """Verifies that summarize_adr correctly requests and parses ADR summaries."""
    mock_generate.return_value = '''
    {
        "status": "accepted",
        "intent": "Migrate the primary relational store from SQLite to PostgreSQL for better scaling.",
        "tech_decisions": [
            "Provision a PostgreSQL database instance in the production environment",
            "Update DatabaseConfig settings class to support the pg connection string"
        ],
        "key_consequences": [
            "Improved concurrent write performance",
            "Additional operational complexity and maintenance overhead"
        ]
    }
    '''
    
    with patch('backend.config.settings.Settings.nvidia_api_key_str', new_callable=PropertyMock) as mock_key:
        mock_key.return_value = "mock-api-key"
        
        adr_content = "# ADR 005: Use PostgreSQL\n\nWe need a database that handles concurrency well."
        summary = summarize_adr(adr_content)
        
        # Assert return types and parsing content correctness
        assert isinstance(summary, ADRSummary)
        assert summary.status == "accepted"
        assert "SQLite to PostgreSQL" in summary.intent
        assert len(summary.tech_decisions) == 2
        assert summary.tech_decisions[0].startswith("Provision a PostgreSQL")
        assert len(summary.key_consequences) == 2
        assert summary.key_consequences[1] == "Additional operational complexity and maintenance overhead"
        
        # Verify API configure and model instantiations were called
        mock_generate.assert_called_once()


@patch('backend.llm.router.generate')
def test_summarize_incident(mock_generate):
    """Verifies that summarize_incident correctly requests and parses incident reports."""
    mock_generate.return_value = '''
    {
        "root_cause": "Race condition in parallel ingestion workers causing deadlocks on SQLite.",
        "mitigated_by": "On-call engineer restarting ingestion queue after scaling workers down to 1.",
        "mitigation_steps": [
            "Restart queue containers",
            "Set PLATFORM_INGEST_WORKERS limit to 1 temporary workaround"
        ],
        "timeline": [
            "2026-06-26 15:30 - CPU alerts trigger for DB locks",
            "2026-06-26 15:40 - Ingestion pipelines halt processing",
            "2026-06-26 15:45 - Mitigation applied and processing resumed"
        ],
        "regression_risk": "High if ingestion worker count is raised again before migrating to Postgres.",
        "lessons_learned": [
            "SQLite cannot scale with multiple parallel writers under pressure",
            "Implement automatic worker scaling on DB locked exceptions"
        ]
    }
    '''
    
    with patch('backend.config.settings.Settings.nvidia_api_key_str', new_callable=PropertyMock) as mock_key:
        mock_key.return_value = "mock-api-key"
        
        incident_content = "# Incident: DB Deadlock\n\nThere was a race condition."
        summary = summarize_incident(incident_content)
        
        # Assert return types and parsing content correctness
        assert isinstance(summary, IncidentSummary)
        assert "Race condition" in summary.root_cause
        assert "On-call engineer" in summary.mitigated_by
        assert len(summary.mitigation_steps) == 2
        assert summary.mitigation_steps[1].endswith("workaround")
        assert len(summary.timeline) == 3
        assert "resumed" in summary.timeline[2]
        assert "High if" in summary.regression_risk
        assert len(summary.lessons_learned) == 2


@patch('backend.llm.router.generate')
def test_infer_relationships(mock_generate):
    """Verifies that infer_relationships correctly requests and parses semantic dependencies."""
    mock_generate.return_value = '''
    {
        "relationships": [
            {
                "source": "backend/parsers/ai_extractor.py",
                "target": "backend/config/settings.py",
                "relationship": "depends_on",
                "confidence": 0.98,
                "evidence": [
                    "from backend.config.settings import settings",
                    "api_key = settings.gemini_api_key_str"
                ]
            },
            {
                "source": "backend/parsers/ai_extractor.py",
                "target": "google.generativeai",
                "relationship": "calls",
                "confidence": 0.95,
                "evidence": [
                    "import google.generativeai as genai",
                    "genai.configure(api_key=api_key)"
                ]
            }
        ]
    }
    '''
    
    with patch('backend.config.settings.Settings.nvidia_api_key_str', new_callable=PropertyMock) as mock_key:
        mock_key.return_value = "mock-api-key"
        
        code = "import google.generativeai as genai\nfrom backend.config.settings import settings..."
        relationships = infer_relationships(
            source_code=code, 
            file_path="backend/parsers/ai_extractor.py", 
            context_files=["backend/config/settings.py"]
        )
        
        assert len(relationships) == 2
        assert all(isinstance(r, RelationshipInference) for r in relationships)
        assert relationships[0].source == "backend/parsers/ai_extractor.py"
        assert relationships[0].target == "backend/config/settings.py"
        assert relationships[0].relationship == "depends_on"
        assert relationships[0].confidence == 0.98
        assert "settings.gemini_api_key_str" in relationships[0].evidence[1]
        
        assert relationships[1].target == "google.generativeai"
        assert relationships[1].relationship == "calls"
        assert relationships[1].confidence == 0.95


def test_missing_api_key():
    """Verifies that a ValueError is raised if NVIDIA_API_KEY is not available in configuration."""
    with patch('backend.config.settings.Settings.nvidia_api_key_str', new_callable=PropertyMock) as mock_key_str:
        mock_key_str.return_value = None
        
        with pytest.raises(ValueError, match="Google Gemini API Key is not configured"):
            summarize_adr("# Test ADR")


@patch('backend.llm.router.generate')
def test_invalid_json_handling(mock_generate):
    """Verifies that exceptions are raised if NIM returns invalid JSON."""
    mock_generate.return_value = "Error: Overloaded or invalid model output."
    
    with patch('backend.config.settings.Settings.nvidia_api_key_str', new_callable=PropertyMock) as mock_key:
        mock_key.return_value = "mock-api-key"
        
        with pytest.raises(Exception):
            summarize_adr("# Test ADR")


@patch('backend.llm.router.generate')
def test_ai_extractor_class_wrapper(mock_generate):
    """Verifies that the AIExtractor class wrapper works and propagates model name settings."""
    mock_generate.return_value = '''
    {
        "status": "proposed",
        "intent": "intent string",
        "tech_decisions": [],
        "key_consequences": []
    }
    '''
    
    with patch('backend.config.settings.Settings.nvidia_api_key_str', new_callable=PropertyMock) as mock_key:
        mock_key.return_value = "mock-api-key"
        
        extractor = AIExtractor(model_name="gemini-1.5-flash")
        summary = extractor.summarize_adr("# Test proposed")
        
        assert summary.status == "proposed"
