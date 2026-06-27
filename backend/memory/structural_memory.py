from typing import Any, Dict, List, Optional
from backend.memory.base_memory import BaseMemory
from backend.graph.ontology import FileEntity, ClassEntity, FunctionEntity, Edge, Entity, EntityType, RelationshipType
from backend.graph.graph_queries import find_blast_radius

class StructuralMemory(BaseMemory):
    """
    Handles memory representation of codebase structure, indexing AST elements
    and managing code dependency relationships.
    """
    def index_ast_result(self, file_entity: FileEntity, parser_result: Dict[str, Any]) -> None:
        """
        Indexes classes, functions, imports, and containment relationships.
        Creates placeholder nodes for external dependencies to avoid referential errors.
        """
        # First, add the File node itself
        self.repo.add_node(file_entity)

        # Track what functions are nested in classes to avoid duplicate file->function CONTAINS edges
        method_ids = set()

        # Gather and add all Class nodes
        for class_entity in parser_result.get("classes", []):
            self.repo.add_node(class_entity)
            # Add CONTAINS edge from File to Class
            class_contains_edge = Edge(
                source_id=file_entity.id,
                target_id=class_entity.id,
                type=RelationshipType.CONTAINS
            )
            self.repo.add_edge(class_contains_edge)

        # Gather and add all Function/Method nodes
        for function_entity in parser_result.get("functions", []):
            self.repo.add_node(function_entity)

        # Gather containment/depends_on edges from parser
        edges = parser_result.get("edges", [])
        for edge in edges:
            if edge.type == RelationshipType.CONTAINS:
                method_ids.add(edge.target_id)

        # For functions that are not methods, add CONTAINS edge from File to Function
        for function_entity in parser_result.get("functions", []):
            if function_entity.id not in method_ids:
                fn_contains_edge = Edge(
                    source_id=file_entity.id,
                    target_id=function_entity.id,
                    type=RelationshipType.CONTAINS
                )
                self.repo.add_edge(fn_contains_edge)

        # Now add all parser-derived edges, creating placeholder nodes for targets that don't exist
        for edge in edges:
            self._ensure_node_exists(edge.source_id, EntityType.FILE)
            self._ensure_node_exists(edge.target_id, EntityType.FILE)
            self.repo.add_edge(edge)

        # Handle imports by creating DEPENDS_ON edges
        for imp in parser_result.get("imports", []):
            target_id = imp
            # Only add if it's not the file itself
            if target_id != file_entity.id:
                self._ensure_node_exists(target_id, EntityType.FILE)
                depends_edge = Edge(
                    source_id=file_entity.id,
                    target_id=target_id,
                    type=RelationshipType.DEPENDS_ON
                )
                self.repo.add_edge(depends_edge)

    def _ensure_node_exists(self, node_id: str, default_type: EntityType) -> None:
        if not self.repo.get_node(node_id, Entity):
            placeholder = Entity(
                id=node_id,
                type=default_type,
                properties={"placeholder": True}
            )
            self.repo.add_node(placeholder)

    def fetch_dependencies(self, file_id: str) -> List[Entity]:
        """
        Fetches the direct dependencies (files/nodes that this file depends on)
        by querying edges of type DEPENDS_ON starting from file_id.
        """
        return self.repo.find_neighbors(file_id, rel_type=RelationshipType.DEPENDS_ON, direction="outgoing")

    def fetch_blast_radius(self, symbol_or_file_id: str) -> List[Entity]:
        """
        Returns the list of entities that might be impacted if the given symbol or file changes.
        Uses recursive CTE defined in backend.graph.graph_queries.
        """
        return find_blast_radius(self.repo, symbol_or_file_id)
