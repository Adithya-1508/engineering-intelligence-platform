import json
import logging
import time
from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field

from backend.config.settings import settings
from backend.database.repository_interface import GraphRepository
from backend.graph.ontology import (
    Entity,
    EntityType,
    RelationshipType,
    DeveloperEntity,
    Edge
)
from backend.planning.planner import Planner, ExecutionPlan, ExecutionStep
from backend.timeline.timeline_engine import TimelineEngine
from backend.reasoning.counterfactual import CounterfactualEngine
from backend.llm import router, Capability, telemetry_service
from backend.embeddings.retrieval_pipeline import RetrievalPipeline
from backend.agent.executor import AgentExecutor
from backend.agent.trace import TraceCollector, ExecutionTrace

logger = logging.getLogger(__name__)

class ReasoningResponse(BaseModel):
    """Structured result of executing a query through the reasoning engine."""
    query_class: str = Field(..., description="Query classification category")
    execution_plan: ExecutionPlan = Field(..., description="Plan of steps executed")
    collected_evidence: Dict[str, Any] = Field(..., description="Evidence gathered during execution of the plan")
    reasoning_summary: str = Field(..., description="Logical deduction or breakdown explanation")
    final_answer: str = Field(..., description="Final direct answer to the user query")
    confidence: float = Field(..., description="Explainable confidence score (0.0 to 1.0)")
    sources: List[str] = Field(..., description="List of source entity IDs used to support answer")
    reasoning_path: List[str] = Field(..., description="Traversal path in graph representing reasoning flow")
    retrieval_statistics: Dict[str, Any] = Field(..., description="Statistics about passages retrieved/reranked")
    execution_trace: ExecutionTrace = Field(..., description="Complete trace step logs representing the query execution pipeline")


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


def find_path(repo: GraphRepository, source_id: str, target_id: str) -> List[str]:
    """Helper function to find a path between two entities in the graph database using BFS."""
    if source_id == target_id:
        return [source_id]
    queue = [[source_id]]
    visited = {source_id}
    while queue:
        path = queue.pop(0)
        curr = path[-1]
        edges = repo.get_edges(source_id=curr) + repo.get_edges(target_id=curr)
        for edge in edges:
            neighbor = edge.target_id if edge.source_id == curr else edge.source_id
            if neighbor == target_id:
                return path + [neighbor]
            if neighbor not in visited:
                visited.add(neighbor)
                queue.append(path + [neighbor])
    return []


class ReasoningEngine:
    """
    ReasoningEngine orchestrates the planning, retrieval (hybrid search + graph expansion),
    agent execution graph, and final reasoning synthesis to answer codebase queries.
    """
    def __init__(self, repo: GraphRepository, model_name: str = "z-ai/glm-5.1"):
        self.repo = repo
        self.model_name = model_name
        self.planner = Planner(model_name=model_name)
        self.timeline_engine = TimelineEngine(repo)
        self.counterfactual_engine = CounterfactualEngine(repo, model_name=model_name)
        self.retrieval_pipeline = RetrievalPipeline(repo)
        self.agent_executor = AgentExecutor(self.execute_step)

    def execute_step(self, step: ExecutionStep) -> Dict[str, Any]:
        """
        Executes a single step in the execution plan against local repository stores.
        """
        action = step.action
        params = step.parameters or {}
        
        try:
            if action == "query_graph_neighbors":
                node_id = params.get("node_id") or params.get("entity_id")
                if not node_id:
                    return {"error": "Missing node_id parameter"}
                neighbors = self.repo.find_neighbors(node_id, direction="both")
                edges = self.repo.get_edges(source_id=node_id) + self.repo.get_edges(target_id=node_id)
                
                return {
                    "node_id": node_id,
                    "neighbors": [n.dict() if hasattr(n, "dict") else n.model_dump() for n in neighbors],
                    "connections": [e.dict() if hasattr(e, "dict") else e.model_dump() for e in edges]
                }
                
            elif action == "find_blast_radius":
                node_id = params.get("node_id") or params.get("entity_id") or params.get("file_path")
                if not node_id:
                    return {"error": "Missing node_id or file_path parameter"}
                change_desc = params.get("change_description") or step.description
                analysis = self.counterfactual_engine.analyze_change(node_id, change_desc)
                return analysis.dict() if hasattr(analysis, "dict") else analysis.model_dump()
                
            elif action == "query_timeline":
                file_path = params.get("file_path")
                developer_id = params.get("developer_id") or params.get("author_email") or params.get("username")
                service_name = params.get("service") or params.get("service_name")
                
                limit = params.get("limit", 100)
                ascending = params.get("ascending", True)
                
                if file_path:
                    events = self.timeline_engine.get_timeline_for_file(file_path, limit=limit, ascending=ascending)
                elif developer_id:
                    events = self.timeline_engine.get_timeline_for_developer(developer_id, limit=limit, ascending=ascending)
                elif service_name:
                    events = self.timeline_engine.get_timeline_for_service(service_name, limit=limit, ascending=ascending)
                else:
                    events = self.timeline_engine.get_timeline(limit=limit, ascending=ascending)
                    
                return {"events": [e.dict() if hasattr(e, "dict") else e.model_dump() for e in events]}
                
            elif action == "retrieve_adrs":
                docs = self.repo.search_nodes_by_property(entity_type=EntityType.DOCUMENT)
                adrs = [d for d in docs if self.timeline_engine._is_adr(d)]
                
                keywords = params.get("keywords", [])
                if keywords:
                    filtered_adrs = []
                    for adr in adrs:
                        title = adr.properties.get("title", "") or getattr(adr, "title", "")
                        path = adr.properties.get("path", "") or getattr(adr, "path", "")
                        content = adr.properties.get("content", "") or adr.properties.get("context", "")
                        search_text = f"{adr.id} {title} {path} {content}".lower()
                        if any(kw.lower() in search_text for kw in keywords):
                            filtered_adrs.append(adr)
                    adrs = filtered_adrs
                    
                return {"adrs": [adr.dict() if hasattr(adr, "dict") else adr.model_dump() for adr in adrs]}
                
            elif action == "retrieve_incidents":
                issues = self.repo.search_nodes_by_property(entity_type=EntityType.ISSUE)
                events = self.repo.search_nodes_by_property(entity_type=EntityType.TIMELINE_EVENT)
                incidents = []
                for node in issues + events:
                    if self.timeline_engine._is_incident(node):
                        incidents.append(node)
                        
                keywords = params.get("keywords", [])
                if keywords:
                    filtered_incidents = []
                    for inc in incidents:
                        title = inc.properties.get("title", "") or getattr(inc, "title", "") or getattr(inc, "description", "")
                        body = inc.properties.get("body", "") or inc.properties.get("description", "")
                        search_text = f"{inc.id} {title} {body}".lower()
                        if any(kw.lower() in search_text for kw in keywords):
                            filtered_incidents.append(inc)
                    incidents = filtered_incidents
                    
                return {"incidents": [inc.dict() if hasattr(inc, "dict") else inc.model_dump() for inc in incidents]}
                
            elif action == "query_ownership":
                file_path = params.get("file_path") or params.get("service")
                if not file_path:
                    return {"error": "Missing file_path or service parameter"}
                
                file_id = f"file::{file_path}"
                edges = self.repo.get_edges(target_id=file_id)
                if not edges:
                    nodes = self.repo.search_nodes_by_property(entity_type=EntityType.FILE, filters={"path": file_path})
                    if nodes:
                        file_id = nodes[0].id
                        edges = self.repo.get_edges(target_id=file_id)
                        
                commit_ids = [edge.source_id for edge in edges if edge.type == RelationshipType.MODIFIED]
                devs = {}
                for cid in commit_ids:
                    dev_edges = self.repo.get_edges(target_id=cid)
                    for de in dev_edges:
                        if de.type == RelationshipType.AUTHORED:
                            dev_node = self.repo.get_node(de.source_id, DeveloperEntity)
                            if dev_node:
                                devs[dev_node.id] = dev_node
                                
                if not devs:
                    all_commits = self.repo.search_nodes_by_property(entity_type=EntityType.COMMIT)
                    for c in all_commits:
                        changed_files = c.properties.get("changed_files", [])
                        if any(cf.get("filename") == file_path for cf in changed_files):
                            all_devs = self.repo.search_nodes_by_property(entity_type=EntityType.DEVELOPER)
                            for d in all_devs:
                                if d.email.lower() == c.author_email.lower() or d.name.lower() == c.author_name.lower():
                                    devs[d.id] = d
                                    
                return {
                    "target": file_path,
                    "owners": [d.dict() if hasattr(d, "dict") else d.model_dump() for d in devs.values()]
                }
                
            elif action == "find_path":
                source_id = params.get("source_id")
                target_id = params.get("target_id")
                if not source_id or not target_id:
                    return {"error": "Missing source_id or target_id"}
                path = find_path(self.repo, source_id, target_id)
                return {"path": path}
                
            else:
                logger.warning(f"Unrecognized execution action type: '{action}'")
                return {"error": f"Unsupported action '{action}'"}
                
        except Exception as e:
            logger.error(f"Error executing step {step.step_id} ({action}): {e}")
            return {"error": f"Execution failed: {str(e)}"}

    def answer_query(self, user_query: str) -> ReasoningResponse:
        """
        Plans, executes, and synthesizes a solution for the user query with explainable provenance and tracing.
        """
        trace_collector = TraceCollector()
        start_telemetry_len = len(telemetry_service.records)

        # 1. Planning Step
        plan_start = time.time()
        plan = self.planner.plan(user_query)
        trace_collector.add_step(
            phase="planning",
            status="success",
            message="Formulated initial task execution plan.",
            output={"plan": plan.dict() if hasattr(plan, "dict") else plan.model_dump()},
            start_step_time=plan_start
        )

        # 2. Memory Selection Step
        mem_start = time.time()
        trace_collector.add_step(
            phase="memory_selection",
            status="success",
            message=f"Selected active memories for context resolution: {plan.required_memories}",
            output={"required_memories": plan.required_memories},
            start_step_time=mem_start
        )

        # 3. Retrieval Step (Hybrid + Graph Expansion + Reranking)
        ret_start = time.time()
        retrieved_nodes, retrieval_stats = self.retrieval_pipeline.retrieve(user_query, plan.required_memories)
        
        # Format retrieval result for trace step
        retrieved_nodes_info = [
            {"id": n.id, "type": n.type.value if hasattr(n.type, "value") else str(n.type)}
            for n in retrieved_nodes
        ]
        trace_collector.add_step(
            phase="retrieval",
            status="success",
            message=f"Resolved semantic database candidates. Reranked {retrieval_stats['documents_reranked']} down to top 5.",
            output={
                "retrieved_nodes": retrieved_nodes_info,
                "retrieval_stats": retrieval_stats
            },
            start_step_time=ret_start
        )

        # 4. Executor Step (Run Task Graph)
        exec_start = time.time()
        collected_evidence = self.agent_executor.execute_plan(plan)
        trace_collector.add_step(
            phase="execution",
            status="success",
            message=f"Executed task graph containing {len(plan.steps)} steps.",
            output={"collected_evidence": collected_evidence},
            start_step_time=exec_start
        )

        # 5. Reasoning Synthesis Step (Generate explainable response)
        reas_start = time.time()
        
        # Serialize the retrieved context nodes
        serialized_context = []
        for n in retrieved_nodes:
            props = {k: v for k, v in n.properties.items() if k != "embedding"}
            node_type_val = n.type.value if hasattr(n.type, "value") else str(n.type)
            serialized_context.append(f"Node: {n.id} (Type: {node_type_val}) - Properties: {props}")
        context_str = "\n".join(serialized_context)

        prompt = f"""You are the Core Reasoning Engine of the Engineering Intelligence Platform.
Your task is to analyze the user's query, review the execution plan, and study both the semantic database context and the collected evidence from step execution to synthesize a detailed architectural reasoning summary and a final direct answer.

User Query: {user_query}
Query Classification: {plan.query_class}
Reasoning Focus: {plan.reasoning_focus}

Semantic Context Resolved:
{context_str}

Collected Evidence from Step Execution:
{json.dumps(collected_evidence, default=str, indent=2)}

Please respond with a structured JSON object matching the schema below.
Schema:
{{
  "reasoning_summary": "string (a detailed breakdown of the logical chain of thought, explaining how the evidence leads to the conclusion)",
  "final_answer": "string (the final user-facing answer to the query based on the reasoning and evidence)",
  "confidence": float (explainable confidence score between 0.0 and 1.0 representing completeness of source evidence),
  "sources": ["string (list of specific node IDs, ADR path, or incident titles used directly to answer)"],
  "reasoning_path": ["string (sequence of graph node IDs showing the paths traversed to deduce the result)"]
}}

Ensure all fields are present, and return ONLY the raw JSON object. Do not wrap in Markdown fences or include extra text."""

        response_text = ""
        try:
            response_text = router.generate(
                prompt=prompt,
                capability=Capability.REASONING,
                temperature=0.0
            )
            cleaned_response = clean_json_response(response_text)
            data = json.loads(cleaned_response)
        except Exception as e:
            logger.error(f"Failed to synthesize final response: {e}. Raw response: {response_text}")
            # Fallback reasoning output
            data = {
                "reasoning_summary": "Failed to generate structured reasoning due to NIM failure.",
                "final_answer": "The platform encountered an issue communicating with the reasoning model. Please try again.",
                "confidence": 0.0,
                "sources": [],
                "reasoning_path": []
            }

        trace_collector.add_step(
            phase="reasoning",
            status="success",
            message="Synthesized response using GLM reasoning model.",
            output={"synthesis_length": len(response_text)},
            start_step_time=reas_start
        )

        # Finalize trace and cost tracking
        query_records = telemetry_service.records[start_telemetry_len:]
        total_cost = sum(r.estimated_cost for r in query_records)
        execution_trace = trace_collector.finalize(total_cost=total_cost)

        # Build ReasoningResponse
        result_response = ReasoningResponse(
            query_class=plan.query_class,
            execution_plan=plan,
            collected_evidence=collected_evidence,
            reasoning_summary=data.get("reasoning_summary", ""),
            final_answer=data.get("final_answer", ""),
            confidence=data.get("confidence", 0.0),
            sources=data.get("sources", []),
            reasoning_path=data.get("reasoning_path", []),
            retrieval_statistics=retrieval_stats,
            execution_trace=execution_trace
        )
        return result_response
