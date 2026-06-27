import pytest
from unittest.mock import MagicMock, patch, PropertyMock

from backend.planning.planner import Planner, ExecutionPlan, ExecutionStep
from backend.config.settings import settings

@pytest.fixture
def mock_router_generate():
    with patch('backend.config.settings.Settings.nvidia_api_key_str', new_callable=PropertyMock) as mock_key:
        mock_key.return_value = "mock-api-key"
        with patch('backend.llm.router.generate') as mock_generate:
            def side_effect(prompt, capability, temperature=0.0):
                prompt_str = str(prompt)
                
                if "what happens if AuthService is removed" in prompt_str:
                    mock_json = """
                    {
                      "intent": "counterfactual_simulation",
                      "query_class": "counterfactual",
                      "required_memories": ["structural", "architectural"],
                      "steps": [
                        {
                          "step_id": "step1",
                          "action": "find_blast_radius",
                          "parameters": {"node_id": "AuthService"},
                          "description": "Determine impact of removing AuthService"
                        }
                      ],
                      "reasoning_focus": "Trace transitive structural dependencies of AuthService"
                    }
                    """
                elif "what caused the redis leak" in prompt_str:
                    mock_json = """
                    {
                      "intent": "root_cause_analysis",
                      "query_class": "incident",
                      "required_memories": ["failure"],
                      "steps": [
                        {
                          "step_id": "step1",
                          "action": "retrieve_incidents",
                          "parameters": {"keywords": ["redis", "leak"]},
                          "description": "Find incident reports containing Redis leaks"
                        }
                      ],
                      "reasoning_focus": "Examine past incident postmortems related to Redis connection leak"
                    }
                    """
                elif "who owns cache.py" in prompt_str:
                    mock_json = """
                    {
                      "intent": "timeline_reconstruction",
                      "query_class": "authorship",
                      "required_memories": ["human"],
                      "steps": [
                        {
                          "step_id": "step1",
                          "action": "query_ownership",
                          "parameters": {"file_path": "src/cache.py"},
                          "description": "Check Git authorship and ownership metadata for cache.py"
                        }
                      ],
                      "reasoning_focus": "Query Git authorship commits, ownership, and PR review records for cache.py"
                    }
                    """
                else:
                    mock_json = """
                    {
                      "intent": "architecture_question",
                      "query_class": "general",
                      "required_memories": ["structural"],
                      "steps": [],
                      "reasoning_focus": "General code query"
                    }
                    """
                return mock_json

            mock_generate.side_effect = side_effect
            yield mock_generate

def test_planner_counterfactual(mock_router_generate):
    planner = Planner()
    plan = planner.plan("what happens if AuthService is removed?")
    
    assert isinstance(plan, ExecutionPlan)
    assert plan.query_class == "counterfactual"
    assert plan.intent == "counterfactual_simulation"
    assert "structural" in plan.required_memories
    assert "architectural" in plan.required_memories
    assert len(plan.steps) == 1
    
    step = plan.steps[0]
    assert isinstance(step, ExecutionStep)
    assert step.step_id == "step1"
    assert step.action == "find_blast_radius"
    assert step.parameters == {"node_id": "AuthService"}
    assert "AuthService" in step.description
