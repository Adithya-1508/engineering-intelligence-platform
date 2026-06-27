from typing import Any, Dict, List, Optional
from backend.memory.base_memory import BaseMemory
from backend.graph.ontology import DocumentEntity, TimelineEventEntity, Edge, Entity, EntityType, RelationshipType

class FailureMemory(BaseMemory):
    """
    Handles incident reports, postmortems, root causes, and fixes.
    Links failure memories to code elements and retrieves similar historical issues.
    """
    def ingest_incident(
        self,
        incident_doc: DocumentEntity,
        incident_event: TimelineEventEntity,
        linked_code_nodes: Optional[List[str]] = None
    ) -> None:
        """
        Ingests an incident report (document) and timeline event, linking them together
        and to any associated code nodes.
        """
        self.repo.add_node(incident_doc)
        self.repo.add_node(incident_event)
        
        # Link document and event together
        doc_event_edge = Edge(
            source_id=incident_event.id,
            target_id=incident_doc.id,
            type=RelationshipType.ASSOCIATED_WITH
        )
        self.repo.add_edge(doc_event_edge)

        # Link code nodes
        if linked_code_nodes:
            for code_id in linked_code_nodes:
                self._ensure_node_exists(code_id, EntityType.FILE)
                # Link Code -> Incident Event
                edge_event = Edge(
                    source_id=code_id,
                    target_id=incident_event.id,
                    type=RelationshipType.ASSOCIATED_WITH
                )
                self.repo.add_edge(edge_event)
                
                # Link Code -> Incident Doc
                edge_doc = Edge(
                    source_id=code_id,
                    target_id=incident_doc.id,
                    type=RelationshipType.ASSOCIATED_WITH
                )
                self.repo.add_edge(edge_doc)

    def retrieve_incidents_for_code(self, code_node_id: str) -> List[Entity]:
        """
        Retrieves all incident entities associated with a specific code node.
        """
        neighbors = self.repo.find_neighbors(code_node_id, rel_type=RelationshipType.ASSOCIATED_WITH, direction="both")
        incidents = []
        for n in neighbors:
            # Check if TimelineEvent is an incident
            if isinstance(n, TimelineEventEntity) and n.event_type == "incident":
                incidents.append(n)
            # Check if Document is an incident
            elif isinstance(n, DocumentEntity) and n.properties.get("document_type") == "incident":
                incidents.append(n)
        return incidents

    def retrieve_similar_incidents(self, keywords: List[str]) -> List[Entity]:
        """
        Retrieves historical incidents sharing similar keywords in title, description, or root cause.
        """
        incident_events = self.repo.search_nodes_by_property(
            entity_type=EntityType.TIMELINE_EVENT,
            filters={"event_type": "incident"}
        )
        incident_docs = self.repo.search_nodes_by_property(
            entity_type=EntityType.DOCUMENT,
            filters={"document_type": "incident"}
        )
        
        all_candidates = incident_events + incident_docs
        results = []
        for c in all_candidates:
            rc = str(c.properties.get("root_cause", "")).lower()
            desc = str(c.properties.get("description", "")).lower()
            title = str(c.properties.get("title", "")).lower()
            
            combined = f"{rc} {desc} {title}"
            if any(kw.lower() in combined for kw in keywords):
                results.append(c)
        return results

    def _ensure_node_exists(self, node_id: str, default_type: EntityType) -> None:
        if not self.repo.get_node(node_id, Entity):
            placeholder = Entity(
                id=node_id,
                type=default_type,
                properties={"placeholder": True}
            )
            self.repo.add_node(placeholder)
