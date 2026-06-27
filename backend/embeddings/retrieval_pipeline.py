import json
import logging
from typing import Any, Dict, List, Set, Tuple

from backend.config.settings import settings
from backend.database.repository_interface import GraphRepository
from backend.graph.ontology import Entity, EntityType
from backend.memory.memory_registry import MemoryRegistry
from backend.embeddings.embedding_service import EmbeddingService
from backend.reranking.reranker_service import RerankerService

logger = logging.getLogger(__name__)

class RetrievalPipeline:
    """
    Orchestrates memory-aware hybrid retrieval with neighborhood graph expansion
    and NeMo reranking.
    """
    def __init__(self, repo: GraphRepository):
        self.repo = repo

    def retrieve(self, query: str, required_memories: List[str]) -> Tuple[List[Entity], Dict[str, Any]]:
        """
        Executes hybrid retrieval:
        1. Filters targets by Planner-requested memories.
        2. Conducts Semantic Search and Keyword Search.
        3. Merges matches with reciprocal weighted scoring.
        4. Expands matches with 1-hop graph neighbors.
        5. Reranks candidates and slices top 5 results.
        """
        start_time = len(query) # dummy time tracking if needed
        logger.info(f"Retrieval initiated for query: '{query}' with memories: {required_memories}")
        
        # Step 1: Map requested memories to target EntityTypes
        target_entity_types: Set[EntityType] = set()
        for mem in required_memories:
            types = MemoryRegistry.get_entity_types_for_memory(mem)
            target_entity_types.update(types)
            
        # Retrieve all candidate nodes of target types
        candidate_nodes: List[Entity] = []
        if target_entity_types:
            for etype in target_entity_types:
                nodes = self.repo.search_nodes_by_property(entity_type=etype, limit=1000)
                candidate_nodes.extend(nodes)
        else:
            # Fallback to all node types
            for etype in EntityType:
                nodes = self.repo.search_nodes_by_property(entity_type=etype, limit=500)
                candidate_nodes.extend(nodes)

        if not candidate_nodes:
            logger.warning("No candidate nodes found matching target memory entity types.")
            return [], {"documents_retrieved": 0, "documents_reranked": 0}

        # Step 2: Keyword Search over properties
        keyword_matches: List[Tuple[Entity, float]] = []
        query_terms = [term.lower().strip() for term in query.split() if len(term.strip()) > 1]
        
        for node in candidate_nodes:
            # Convert properties to search text
            prop_text = json.dumps(node.properties).lower()
            node_type_val = node.type.value if hasattr(node.type, "value") else str(node.type)
            node_text = f"{node.id} {node_type_val} {prop_text}".lower()
            
            matches = sum(1 for term in query_terms if term in node_text)
            if matches > 0:
                score = matches / len(query_terms) if query_terms else 1.0
                keyword_matches.append((node, score))

        # Step 3: Semantic Search
        semantic_matches: List[Tuple[Entity, float]] = []
        
        try:
            # Fetch all embeddings for this model and version
            stored_embeddings = self.repo.get_embeddings_for_model(
                settings.EMBEDDING_MODEL,
                settings.EMBEDDING_VERSION
            )
            
            if stored_embeddings:
                query_vector = EmbeddingService.get_embedding(query)
                for node in candidate_nodes:
                    if node.id in stored_embeddings:
                        vector = stored_embeddings[node.id]
                        sim = EmbeddingService.cosine_similarity(query_vector, vector)
                        semantic_matches.append((node, sim))
        except Exception as e:
            logger.warning(f"Semantic search failed: {e}. Falling back to keyword search only.")

        # Step 4: Merge results (Weighted sum of scores, mapping cosine from [-1, 1] to [0, 1])
        combined_scores: Dict[str, Dict[str, Any]] = {}
        
        for node, sim in semantic_matches:
            sim_norm = (sim + 1.0) / 2.0
            combined_scores[node.id] = {
                "node": node,
                "score": 0.7 * sim_norm
            }
            
        for node, score in keyword_matches:
            if node.id in combined_scores:
                combined_scores[node.id]["score"] += 0.3 * score
            else:
                combined_scores[node.id] = {
                    "node": node,
                    "score": 0.3 * score
                }
                
        # Sort and select top 30
        merged_candidates = sorted(combined_scores.values(), key=lambda x: x["score"], reverse=True)
        top_30_nodes = [item["node"] for item in merged_candidates[:30]]

        # Step 5: Knowledge Graph Neighborhood Expansion
        expanded_nodes = list(top_30_nodes)
        expanded_ids = {node.id for node in expanded_nodes}
        
        for node in top_30_nodes:
            try:
                neighbors = self.repo.find_neighbors(node.id, direction="both")
                for neighbor in neighbors:
                    if neighbor.id not in expanded_ids:
                        expanded_nodes.append(neighbor)
                        expanded_ids.add(neighbor.id)
            except Exception as e:
                logger.warning(f"Failed neighbor expansion for node {node.id}: {e}")

        # Limit expanded candidates to 100 to avoid API overload
        expanded_candidates = expanded_nodes[:100]

        # Step 6: NeMo Reranking
        passages: List[str] = []
        for node in expanded_candidates:
            props_desc = []
            for k, v in node.properties.items():
                if k != "embedding":
                    props_desc.append(f"{k}: {v}")
            props_str = ", ".join(props_desc)
            
            node_type_val = node.type.value if hasattr(node.type, "value") else str(node.type)
            passage_text = f"Entity ID: {node.id} | Type: {node_type_val} | Properties: [{props_str}]"
            passages.append(passage_text)

        top_5_nodes = []
        if passages:
            reranked_tuples = RerankerService.rerank(query, passages)
            for idx, score in reranked_tuples[:5]:
                if idx < len(expanded_candidates):
                    top_5_nodes.append(expanded_candidates[idx])
        else:
            top_5_nodes = expanded_candidates[:5]

        # Collect retrieval statistics
        stats = {
            "documents_retrieved": len(top_30_nodes),
            "documents_reranked": len(expanded_candidates),
            "expanded_neighbors_count": len(expanded_candidates) - len(top_30_nodes)
        }
        
        logger.info(f"Retrieval complete. Retained top {len(top_5_nodes)} items.")
        return top_5_nodes, stats
