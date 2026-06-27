from abc import ABC, abstractmethod
from typing import Any, Dict, List, Optional, Type, TypeVar
from backend.graph.ontology import Entity, Edge, EntityType, RelationshipType

T = TypeVar("T", bound=Entity)

class GraphRepository(ABC):
    """
    Abstract interface defining interaction with the Property Graph Database.
    This interface maintains complete decoupling from underlying SQL/NoSQL/Graph databases.
    All operations are unit-testable using mocked or in-memory repositories.
    """

    @abstractmethod
    def add_node(self, entity: Entity) -> None:
        """
        Inserts or merges a node into the graph.
        If a node with the same ID already exists, its properties and timestamps will be updated.
        
        Args:
            entity: An instance of an Entity subclass.
        """
        pass

    @abstractmethod
    def get_node(self, entity_id: str, expected_type: Type[T] = Entity) -> Optional[T]:
        """
        Retrieves a node by its unique identifier.
        
        Args:
            entity_id: Unique ID of the node.
            expected_type: The expected subclass of Entity to cast the returned object into.
            
        Returns:
            An instance of expected_type, or None if not found.
        """
        pass

    @abstractmethod
    def update_node(self, entity_id: str, properties: Dict[str, Any]) -> None:
        """
        Updates specific properties of an existing node. Does not modify unspecified attributes.
        
        Args:
            entity_id: Unique ID of the node to update.
            properties: A dictionary containing properties to update/insert.
        """
        pass

    @abstractmethod
    def delete_node(self, entity_id: str) -> None:
        """
        Deletes a node from the graph. Cascade deletes all incoming/outgoing edges.
        
        Args:
            entity_id: Unique ID of the node to delete.
        """
        pass

    @abstractmethod
    def add_edge(self, edge: Edge) -> None:
        """
        Creates or updates a directed relationship between two nodes.
        Requires both source and target nodes to exist in the database.
        
        Args:
            edge: An instance of Edge defining source, target, type, and edge metadata.
        """
        pass

    @abstractmethod
    def get_edges(
        self,
        source_id: Optional[str] = None,
        target_id: Optional[str] = None,
        rel_type: Optional[RelationshipType] = None
    ) -> List[Edge]:
        """
        Queries relationships based on source ID, target ID, and/or relationship type.
        
        Args:
            source_id: Optional filter for the source node ID.
            target_id: Optional filter for the target node ID.
            rel_type: Optional filter for the type of relationship.
            
        Returns:
            List of matching Edges.
        """
        pass

    @abstractmethod
    def delete_edge(self, source_id: str, target_id: str, rel_type: RelationshipType) -> None:
        """
        Deletes a specific edge from the graph.
        
        Args:
            source_id: Unique ID of the source node.
            target_id: Unique ID of the target node.
            rel_type: Type of relationship to delete.
        """
        pass

    @abstractmethod
    def find_neighbors(
        self,
        entity_id: str,
        rel_type: Optional[RelationshipType] = None,
        direction: str = "both"
    ) -> List[Entity]:
        """
        Retrieves adjacent nodes connected to the specified node.
        
        Args:
            entity_id: Unique ID of the target node.
            rel_type: Optional relationship type filter.
            direction: Direction of edges to traverse. Allowed: 'incoming', 'outgoing', 'both'.
            
        Returns:
            List of neighboring Entity instances.
        """
        pass

    @abstractmethod
    def execute_query(self, query: str, parameters: Optional[Dict[str, Any]] = None) -> List[Dict[str, Any]]:
        """
        Executes a raw database query specific to the adapter's engine (Cypher, SQL CTE, etc.).
        This allows complex analytics operations (e.g., pathfinding, centralities, recursive dependencies).
        
        Args:
            query: The database query string.
            parameters: Key-value parameters to prevent query injection.
            
        Returns:
            List of dictionaries representing raw query results.
        """
        pass

    @abstractmethod
    def search_nodes_by_property(
        self,
        entity_type: Optional[EntityType] = None,
        filters: Optional[Dict[str, Any]] = None,
        limit: int = 100
    ) -> List[Entity]:
        """
        Performs exact or glob filtering over nodes by properties.
        
        Args:
            entity_type: Optional node classification filter.
            filters: Key-value pairs matching properties.
            limit: Maximum count of returned records.
            
        Returns:
            List of matching Entity records.
        """
        pass

    @abstractmethod
    def save_node_embedding(
        self,
        entity_id: str,
        model: str,
        version: str,
        vector: List[float]
    ) -> None:
        """Saves a node vector embedding to storage."""
        pass

    @abstractmethod
    def get_node_embedding(
        self,
        entity_id: str,
        model: str,
        version: str
    ) -> Optional[List[float]]:
        """Retrieves a node vector embedding by entity ID, model name, and version."""
        pass

    @abstractmethod
    def get_embeddings_for_model(
        self,
        model: str,
        version: str
    ) -> Dict[str, List[float]]:
        """Retrieves all node vector embeddings matching a specific model and version, mapped by entity ID."""
        pass



class GraphSession(ABC):
    """
    Abstract interface for managing graph transactions and connections.
    Encapsulates atomic units of work (UoW) following database inversion patterns.
    """

    @abstractmethod
    def __enter__(self) -> 'GraphSession':
        """Enter session context, starting a new database transaction."""
        pass

    @abstractmethod
    def __exit__(self, exc_type, exc_val, exc_tb) -> None:
        """Exit session context, automatically rolling back if an exception occurred."""
        pass

    @abstractmethod
    def commit(self) -> None:
        """Commits changes in the current transaction to persistent storage."""
        pass

    @abstractmethod
    def rollback(self) -> None:
        """Discards modifications made in the current transaction session."""
        pass

    @property
    @abstractmethod
    def repository(self) -> GraphRepository:
        """Returns the GraphRepository instance scoped to this active transaction session."""
        pass


class SessionProvider(ABC):
    """
    Factory interface for instantiating GraphSessions.
    Used for dependency injection within services, api routes, and workers.
    """

    @abstractmethod
    def get_session(self) -> GraphSession:
        """
        Creates and returns a new GraphSession.
        
        Returns:
            An instance of GraphSession.
        """
        pass
