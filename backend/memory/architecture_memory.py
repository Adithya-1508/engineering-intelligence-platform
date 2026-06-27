from typing import List, Optional
from backend.memory.base_memory import BaseMemory
from backend.graph.ontology import DocumentEntity, Edge, Entity, EntityType, RelationshipType

class ArchitectureMemory(BaseMemory):
    """
    Handles architectural decision records (ADRs) and links them to code nodes.
    """
    def ingest_adr(self, adr_document: DocumentEntity, linked_files: Optional[List[str]] = None) -> None:
        """
        Ingests an ADR DocumentEntity and links it to optional files.
        """
        self.repo.add_node(adr_document)
        if linked_files:
            for file_id in linked_files:
                self._ensure_node_exists(file_id, EntityType.FILE)
                # Link File -> ADR
                edge = Edge(
                    source_id=file_id,
                    target_id=adr_document.id,
                    type=RelationshipType.ASSOCIATED_WITH
                )
                self.repo.add_edge(edge)

    def retrieve_adrs_for_file(self, file_id: str) -> List[DocumentEntity]:
        """
        Retrieves all ADR documents linked to a specific file.
        """
        neighbors = self.repo.find_neighbors(file_id, rel_type=RelationshipType.ASSOCIATED_WITH, direction="both")
        return [
            n for n in neighbors 
            if isinstance(n, DocumentEntity) and n.properties.get("document_type") == "adr"
        ]

    def _ensure_node_exists(self, node_id: str, default_type: EntityType) -> None:
        if not self.repo.get_node(node_id, Entity):
            placeholder = Entity(
                id=node_id,
                type=default_type,
                properties={"placeholder": True}
            )
            self.repo.add_node(placeholder)
