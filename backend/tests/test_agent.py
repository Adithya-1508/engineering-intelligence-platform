import pytest
from unittest.mock import MagicMock, patch, PropertyMock

from backend.agent.agent_core import AgentOrchestrator
from backend.planning.planner import ExecutionPlan, ExecutionStep
from backend.reasoning.reasoning_engine import ReasoningResponse
from backend.reasoning.counterfactual import CounterfactualAnalysis
from backend.agent.trace import ExecutionTrace

@pytest.fixture
def mock_repo():
    return MagicMock()

@pytest.fixture
def mock_planner():
    return MagicMock()

@pytest.fixture
def mock_reasoning_engine():
    return MagicMock()

@pytest.fixture
def mock_counterfactual_engine():
    return MagicMock()

@pytest.fixture
def orchestrator(mock_repo, mock_planner, mock_reasoning_engine, mock_counterfactual_engine):
    return AgentOrchestrator(
        repo=mock_repo,
        planner=mock_planner,
        reasoning_engine=mock_reasoning_engine,
        counterfactual_engine=mock_counterfactual_engine
    )

def test_orchestrator_query_normal(orchestrator, mock_planner, mock_reasoning_engine):
    # Setup
    user_query = "Why was SQLite chosen?"
    step = ExecutionStep(step_id="step1", action="retrieve_adrs", parameters={"keywords": ["database"]}, description="Fetch ADRs")
    plan = ExecutionPlan(
        intent="architecture_question",
        query_class="architecture",
        required_memories=["architectural"],
        steps=[step],
        reasoning_focus="Find ADRs about database"
    )
    mock_planner.plan.return_value = plan

    step_result = {"adrs": []}
    mock_reasoning_engine.execute_step.return_value = step_result

    reasoning_response = ReasoningResponse(
        query_class="architecture",
        execution_plan=plan,
        collected_evidence={"step1": {"step": step.dict() if hasattr(step, "dict") else step.model_dump(), "result": step_result}},
        reasoning_summary="No ADR found",
        final_answer="No ADR found",
        confidence=0.9,
        sources=[],
        reasoning_path=[],
        retrieval_statistics={"documents_retrieved": 0, "documents_reranked": 0},
        execution_trace=ExecutionTrace(steps=[])
    )
    mock_reasoning_engine.answer_query.return_value = reasoning_response

    # Execute
    result = orchestrator.query(user_query)

    # Assertions
    mock_planner.plan.assert_called_once_with(user_query)
    mock_reasoning_engine.execute_step.assert_called_once_with(step)
    mock_reasoning_engine.answer_query.assert_called_once_with(user_query)
    assert result["query_class"] == "architecture"
    assert result["final_answer"] == "No ADR found"

def test_orchestrator_query_counterfactual(orchestrator, mock_planner, mock_reasoning_engine, mock_counterfactual_engine):
    # Setup
    user_query = "What happens if AuthService is removed?"
    step = ExecutionStep(step_id="step1", action="find_blast_radius", parameters={"node_id": "AuthService"}, description="Simulate removal")
    plan = ExecutionPlan(
        intent="counterfactual_simulation",
        query_class="counterfactual",
        required_memories=["structural"],
        steps=[step],
        reasoning_focus="Blast radius of AuthService"
    )
    mock_planner.plan.return_value = plan

    step_result = {"impacted": ["main"]}
    mock_reasoning_engine.execute_step.return_value = step_result

    analysis = CounterfactualAnalysis(
        impacted_entities=["main"],
        blast_radius_level="High",
        predicted_consequences=["Failure"],
        potential_regressions=["Regressions"],
        mitigation_recommendations=["Fix it"]
    )
    mock_counterfactual_engine.simulate_change.return_value = analysis

    # Execute
    result = orchestrator.query(user_query)

    # Assertions
    mock_planner.plan.assert_called_once_with(user_query)
    mock_reasoning_engine.execute_step.assert_called_once_with(step)
    mock_counterfactual_engine.simulate_change.assert_called_once_with(
        target_entity="AuthService",
        change_description="Simulate removal"
    )
    assert "High" in result["final_answer"]

def test_orchestrator_query_retry_success(orchestrator, mock_planner, mock_reasoning_engine):
    # Setup
    user_query = "Query"
    step = ExecutionStep(step_id="step1", action="retrieve_adrs", parameters={}, description="Fetch ADRs")
    plan = ExecutionPlan(
        intent="architecture_question",
        query_class="architecture",
        required_memories=[],
        steps=[step],
        reasoning_focus="focus"
    )
    mock_planner.plan.return_value = plan

    # Simulate step failure twice, then success
    mock_reasoning_engine.execute_step.side_effect = [
        ValueError("First failure"),
        RuntimeError("Second failure"),
        {"success": True}
    ]

    reasoning_response = ReasoningResponse(
        query_class="architecture",
        execution_plan=plan,
        collected_evidence={"step1": {"step": step.dict() if hasattr(step, "dict") else step.model_dump(), "result": {"success": True}}},
        reasoning_summary="Summary",
        final_answer="Answer",
        confidence=0.8,
        sources=[],
        reasoning_path=[],
        retrieval_statistics={"documents_retrieved": 0, "documents_reranked": 0},
        execution_trace=ExecutionTrace(steps=[])
    )
    mock_reasoning_engine.answer_query.return_value = reasoning_response

    # Execute
    result = orchestrator.query(user_query)

    # Assertions
    assert mock_reasoning_engine.execute_step.call_count == 3
    assert result["final_answer"] == "Answer"

def test_orchestrator_query_retry_failure(orchestrator, mock_planner, mock_reasoning_engine):
    # Setup
    user_query = "Query"
    step = ExecutionStep(step_id="step1", action="retrieve_adrs", parameters={}, description="Fetch ADRs")
    plan = ExecutionPlan(
        intent="architecture_question",
        query_class="architecture",
        required_memories=[],
        steps=[step],
        reasoning_focus="focus"
    )
    mock_planner.plan.return_value = plan

    # Simulate step failure 4 times
    mock_reasoning_engine.execute_step.side_effect = [
        ValueError("Failure 1"),
        ValueError("Failure 2"),
        ValueError("Failure 3"),
        ValueError("Failure 4")
    ]

    # Execute and Assert
    with pytest.raises(ValueError, match="Failure 4"):
        orchestrator.query(user_query)

    assert mock_reasoning_engine.execute_step.call_count == 4

def test_orchestrator_query_stream(orchestrator, mock_planner, mock_reasoning_engine):
    # Setup
    user_query = "Why was SQLite chosen?"
    step = ExecutionStep(step_id="step1", action="retrieve_adrs", parameters={"keywords": ["database"]}, description="Fetch ADRs")
    plan = ExecutionPlan(
        intent="architecture_question",
        query_class="architecture",
        required_memories=["architectural"],
        steps=[step],
        reasoning_focus="Find ADRs about database"
    )
    mock_planner.plan.return_value = plan

    step_result = {"adrs": []}
    mock_reasoning_engine.execute_step.return_value = step_result

    reasoning_response = ReasoningResponse(
        query_class="architecture",
        execution_plan=plan,
        collected_evidence={"step1": {"step": step.dict() if hasattr(step, "dict") else step.model_dump(), "result": step_result}},
        reasoning_summary="No ADR found",
        final_answer="No ADR found",
        confidence=0.9,
        sources=[],
        reasoning_path=[],
        retrieval_statistics={"documents_retrieved": 0, "documents_reranked": 0},
        execution_trace=ExecutionTrace(steps=[])
    )
    mock_reasoning_engine.answer_query.return_value = reasoning_response

    # Execute
    stream = orchestrator.query_stream(user_query)
    events = list(stream)

    # Assertions
    assert len(events) == 5
    assert events[0] == {"status": "planning", "message": "Formulating execution plan..."}
    assert events[1] == {"status": "executing", "plan": plan.dict() if hasattr(plan, "dict") else plan.model_dump()}
    assert events[2] == {"status": "step_executed", "step_id": "step1", "action": "retrieve_adrs"}
    assert events[3] == {"status": "reasoning", "message": "Synthesizing evidence and path histories..."}
    assert events[4]["status"] == "completed"
    assert events[4]["response"]["final_answer"] == "No ADR found"
