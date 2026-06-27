import json
import sqlite3
import logging
from datetime import datetime
from typing import Any, Dict, List, Optional, Type, TypeVar

logger = logging.getLogger(__name__)

from backend.database.repository_interface import GraphRepository, GraphSession, SessionProvider
from backend.graph.ontology import (
    Entity,
    Edge,
    EntityType,
    RelationshipType,
    RepositoryEntity,
    FileEntity,
    CommitEntity,
    DeveloperEntity,
    IssueEntity,
    PullRequestEntity,
    ClassEntity,
    FunctionEntity,
    DocumentEntity,
    MemoryEntity,
    TimelineEventEntity
)

T = TypeVar("T", bound=Entity)

ENTITY_TYPE_MAP = {
    EntityType.REPOSITORY: RepositoryEntity,
    EntityType.FILE: FileEntity,
    EntityType.COMMIT: CommitEntity,
    EntityType.DEVELOPER: DeveloperEntity,
    EntityType.ISSUE: IssueEntity,
    EntityType.PULL_REQUEST: PullRequestEntity,
    EntityType.CLASS_DEF: ClassEntity,
    EntityType.FUNCTION_DEF: FunctionEntity,
    EntityType.DOCUMENT: DocumentEntity,
    EntityType.MEMORY_NODE: MemoryEntity,
    EntityType.TIMELINE_EVENT: TimelineEventEntity,
}

def _create_tables(conn: sqlite3.Connection) -> None:
    cursor = conn.cursor()
    cursor.execute("PRAGMA journal_mode = WAL;")
    cursor.execute("PRAGMA foreign_keys = ON;")
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS nodes (
            id TEXT PRIMARY KEY,
            type TEXT NOT NULL,
            properties TEXT NOT NULL,
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL
        );
    """)
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS edges (
            source_id TEXT NOT NULL,
            target_id TEXT NOT NULL,
            type TEXT NOT NULL,
            properties TEXT NOT NULL,
            created_at TEXT NOT NULL,
            PRIMARY KEY (source_id, target_id, type),
            FOREIGN KEY (source_id) REFERENCES nodes(id) ON DELETE CASCADE,
            FOREIGN KEY (target_id) REFERENCES nodes(id) ON DELETE CASCADE
        );
    """)
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS node_embeddings (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            entity_id TEXT NOT NULL,
            embedding_model TEXT NOT NULL,
            embedding_version TEXT NOT NULL,
            embedding TEXT NOT NULL, -- JSON list of floats
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL,
            UNIQUE(entity_id, embedding_model, embedding_version),
            FOREIGN KEY (entity_id) REFERENCES nodes(id) ON DELETE CASCADE
        );
    """)
    conn.commit()

class SQLiteGraphRepository(GraphRepository):
    """
    SQLite implementation of the GraphRepository interface.
    Uses JSON serialization for node and edge properties to support arbitrary fields.
    Enforces cascade deletion of edges when a node is deleted.
    """
    def __init__(self, conn: sqlite3.Connection):
        self._conn = conn

    def add_node(self, entity: Entity) -> None:
        """
        Inserts or merges a node into the graph.
        If a node with the same ID already exists, its properties and timestamps will be updated.
        """
        if hasattr(entity, "model_dump_json"):
            properties_json = entity.model_dump_json()
        else:
            properties_json = entity.json()

        cursor = self._conn.cursor()
        cursor.execute("SELECT id FROM nodes WHERE id = ?", (entity.id,))
        row = cursor.fetchone()

        if row:
            cursor.execute(
                "UPDATE nodes SET properties = ?, updated_at = ? WHERE id = ?",
                (properties_json, entity.updated_at.isoformat(), entity.id)
            )
        else:
            cursor.execute(
                "INSERT INTO nodes (id, type, properties, created_at, updated_at) VALUES (?, ?, ?, ?, ?)",
                (entity.id, entity.type, properties_json, entity.created_at.isoformat(), entity.updated_at.isoformat())
            )

    def get_node(self, entity_id: str, expected_type: Type[T] = Entity) -> Optional[T]:
        """
        Retrieves a node by its unique identifier.
        """
        cursor = self._conn.cursor()
        cursor.execute("SELECT properties FROM nodes WHERE id = ?", (entity_id,))
        row = cursor.fetchone()
        if not row:
            return None

        properties_json = row[0]
        data = json.loads(properties_json)

        cls = expected_type
        if expected_type == Entity:
            node_type = data.get("type")
            if node_type in ENTITY_TYPE_MAP:
                cls = ENTITY_TYPE_MAP[node_type]

        try:
            if hasattr(cls, "model_validate"):
                return cls.model_validate(data)
            else:
                return cls.parse_obj(data)
        except Exception:
            if cls != expected_type:
                cls = expected_type
                if hasattr(cls, "model_validate"):
                    return cls.model_validate(data)
                else:
                    return cls.parse_obj(data)
            raise

    def update_node(self, entity_id: str, properties: Dict[str, Any]) -> None:
        """
        Updates specific properties of an existing node. Does not modify unspecified attributes.
        """
        cursor = self._conn.cursor()
        cursor.execute("SELECT properties FROM nodes WHERE id = ?", (entity_id,))
        row = cursor.fetchone()
        if not row:
            raise ValueError(f"Node with ID '{entity_id}' not found.")

        data = json.loads(row[0])

        if "properties" not in data or data["properties"] is None:
            data["properties"] = {}

        # Update root level keys if they are defined on the model schema, else merge into properties dict
        for k, v in properties.items():
            if k in data and k not in ("id", "type", "created_at", "updated_at"):
                data[k] = v
            else:
                data["properties"][k] = v

        data["updated_at"] = datetime.utcnow().isoformat()

        node_type = data.get("type")
        cls = ENTITY_TYPE_MAP.get(node_type, Entity)

        if hasattr(cls, "model_validate"):
            validated_model = cls.model_validate(data)
            properties_json = validated_model.model_dump_json()
            updated_at_str = validated_model.updated_at.isoformat()
        else:
            validated_model = cls.parse_obj(data)
            properties_json = validated_model.json()
            updated_at_str = validated_model.updated_at.isoformat()

        cursor.execute(
            "UPDATE nodes SET properties = ?, updated_at = ? WHERE id = ?",
            (properties_json, updated_at_str, entity_id)
        )

    def delete_node(self, entity_id: str) -> None:
        """
        Deletes a node from the graph. Cascade deletes all incoming/outgoing edges.
        """
        cursor = self._conn.cursor()
        # Manually delete edges first to ensure completeness regardless of PRAGMA settings
        cursor.execute("DELETE FROM edges WHERE source_id = ? OR target_id = ?", (entity_id, entity_id))
        cursor.execute("DELETE FROM nodes WHERE id = ?", (entity_id,))

    def add_edge(self, edge: Edge) -> None:
        """
        Creates or updates a directed relationship between two nodes.
        Requires both source and target nodes to exist in the database.
        """
        cursor = self._conn.cursor()
        # Enforce that source and target must exist
        cursor.execute("SELECT 1 FROM nodes WHERE id = ?", (edge.source_id,))
        if not cursor.fetchone():
            raise ValueError(f"Source node '{edge.source_id}' does not exist.")

        cursor.execute("SELECT 1 FROM nodes WHERE id = ?", (edge.target_id,))
        if not cursor.fetchone():
            raise ValueError(f"Target node '{edge.target_id}' does not exist.")

        if hasattr(edge, "model_dump_json"):
            properties_json = edge.model_dump_json()
        else:
            properties_json = edge.json()

        # SELECT-then-UPSERT to be fully portable across all SQLite versions
        cursor.execute(
            "SELECT 1 FROM edges WHERE source_id = ? AND target_id = ? AND type = ?",
            (edge.source_id, edge.target_id, edge.type)
        )
        if cursor.fetchone():
            cursor.execute(
                "UPDATE edges SET properties = ? WHERE source_id = ? AND target_id = ? AND type = ?",
                (properties_json, edge.source_id, edge.target_id, edge.type)
            )
        else:
            cursor.execute(
                "INSERT INTO edges (source_id, target_id, type, properties, created_at) VALUES (?, ?, ?, ?, ?)",
                (edge.source_id, edge.target_id, edge.type, properties_json, edge.created_at.isoformat())
            )

    def get_edges(
        self,
        source_id: Optional[str] = None,
        target_id: Optional[str] = None,
        rel_type: Optional[RelationshipType] = None
    ) -> List[Edge]:
        """
        Queries relationships based on source ID, target ID, and/or relationship type.
        """
        query = "SELECT properties FROM edges WHERE 1=1"
        params = []
        if source_id is not None:
            query += " AND source_id = ?"
            params.append(source_id)
        if target_id is not None:
            query += " AND target_id = ?"
            params.append(target_id)
        if rel_type is not None:
            query += " AND type = ?"
            params.append(rel_type.value if hasattr(rel_type, "value") else rel_type)

        cursor = self._conn.cursor()
        cursor.execute(query, params)
        rows = cursor.fetchall()

        edges = []
        for row in rows:
            properties_json = row[0]
            if hasattr(Edge, "model_validate_json"):
                edge = Edge.model_validate_json(properties_json)
            else:
                edge = Edge.parse_raw(properties_json)
            edges.append(edge)
        return edges

    def delete_edge(self, source_id: str, target_id: str, rel_type: RelationshipType) -> None:
        """
        Deletes a specific edge from the graph.
        """
        cursor = self._conn.cursor()
        cursor.execute(
            "DELETE FROM edges WHERE source_id = ? AND target_id = ? AND type = ?",
            (source_id, target_id, rel_type.value if hasattr(rel_type, "value") else rel_type)
        )

    def find_neighbors(
        self,
        entity_id: str,
        rel_type: Optional[RelationshipType] = None,
        direction: str = "both"
    ) -> List[Entity]:
        """
        Retrieves adjacent nodes connected to the specified node.
        """
        cursor = self._conn.cursor()
        queries = []
        
        rel_type_val = rel_type.value if (rel_type and hasattr(rel_type, "value")) else rel_type

        if direction in ("incoming", "both"):
            q = "SELECT n.properties FROM nodes n JOIN edges e ON n.id = e.source_id WHERE e.target_id = ?"
            p = [entity_id]
            if rel_type_val:
                q += " AND e.type = ?"
                p.append(rel_type_val)
            queries.append((q, p))

        if direction in ("outgoing", "both"):
            q = "SELECT n.properties FROM nodes n JOIN edges e ON n.id = e.target_id WHERE e.source_id = ?"
            p = [entity_id]
            if rel_type_val:
                q += " AND e.type = ?"
                p.append(rel_type_val)
            queries.append((q, p))

        results = []
        seen_ids = set()

        for q, p in queries:
            cursor.execute(q, p)
            for row in cursor.fetchall():
                properties_json = row[0]
                data = json.loads(properties_json)
                node_id = data.get("id")
                if node_id in seen_ids:
                    continue
                seen_ids.add(node_id)

                node_type = data.get("type")
                cls = ENTITY_TYPE_MAP.get(node_type, Entity)

                try:
                    if hasattr(cls, "model_validate"):
                        entity = cls.model_validate(data)
                    else:
                        entity = cls.parse_obj(data)
                except Exception:
                    if cls != Entity:
                        if hasattr(Entity, "model_validate"):
                            entity = Entity.model_validate(data)
                        else:
                            entity = Entity.parse_obj(data)
                    else:
                        raise
                results.append(entity)

        return results

    def execute_query(self, query: str, parameters: Optional[Dict[str, Any]] = None) -> List[Dict[str, Any]]:
        """
        Executes a raw database query specific to the adapter's engine (SQL CTE).
        """
        cursor = self._conn.cursor()
        params = parameters or {}
        cursor.execute(query, params)

        if cursor.description is None:
            return []

        columns = [col[0] for col in cursor.description]
        results = []
        for row in cursor.fetchall():
            results.append(dict(zip(columns, row)))
        return results

    def search_nodes_by_property(
        self,
        entity_type: Optional[EntityType] = None,
        filters: Optional[Dict[str, Any]] = None,
        limit: int = 100
    ) -> List[Entity]:
        """
        Performs exact or glob filtering over nodes by properties.
        """
        cursor = self._conn.cursor()
        query = "SELECT properties FROM nodes WHERE 1=1"
        params = []

        if entity_type is not None:
            query += " AND type = ?"
            params.append(entity_type.value if hasattr(entity_type, "value") else entity_type)

        if filters:
            for k, v in filters.items():
                is_glob = isinstance(v, str) and ("*" in v or "?" in v)
                op = "GLOB" if is_glob else "="
                query += f" AND (json_extract(properties, '$.{k}') {op} ? OR json_extract(properties, '$.properties.{k}') {op} ?)"
                params.extend([v, v])

        query += " LIMIT ?"
        params.append(limit)

        cursor.execute(query, params)
        rows = cursor.fetchall()

        results = []
        for row in rows:
            properties_json = row[0]
            data = json.loads(properties_json)
            node_type = data.get("type")
            cls = ENTITY_TYPE_MAP.get(node_type, Entity)

            try:
                if hasattr(cls, "model_validate"):
                    entity = cls.model_validate(data)
                else:
                    entity = cls.parse_obj(data)
            except Exception:
                if cls != Entity:
                    if hasattr(Entity, "model_validate"):
                        entity = Entity.model_validate(data)
                    else:
                        entity = Entity.parse_obj(data)
                else:
                    raise
            results.append(entity)

        return results

    def save_node_embedding(
        self,
        entity_id: str,
        model: str,
        version: str,
        vector: List[float]
    ) -> None:
        """Saves a node vector embedding to storage."""
        cursor = self._conn.cursor()
        # Verify node exists
        cursor.execute("SELECT id FROM nodes WHERE id = ?", (entity_id,))
        if not cursor.fetchone():
            logger.warning(f"Attempted to save embedding for non-existent node: {entity_id}")
            return
            
        vector_json = json.dumps(vector)
        now = datetime.utcnow().isoformat()
        
        # Insert or update
        cursor.execute(
            "SELECT id FROM node_embeddings WHERE entity_id = ? AND embedding_model = ? AND embedding_version = ?",
            (entity_id, model, version)
        )
        row = cursor.fetchone()
        if row:
            cursor.execute(
                "UPDATE node_embeddings SET embedding = ?, updated_at = ? WHERE id = ?",
                (vector_json, now, row[0])
            )
        else:
            cursor.execute(
                "INSERT INTO node_embeddings (entity_id, embedding_model, embedding_version, embedding, created_at, updated_at) "
                "VALUES (?, ?, ?, ?, ?, ?)",
                (entity_id, model, version, vector_json, now, now)
            )

    def get_node_embedding(
        self,
        entity_id: str,
        model: str,
        version: str
    ) -> Optional[List[float]]:
        """Retrieves a node vector embedding by entity ID, model name, and version."""
        cursor = self._conn.cursor()
        cursor.execute(
            "SELECT embedding FROM node_embeddings WHERE entity_id = ? AND embedding_model = ? AND embedding_version = ?",
            (entity_id, model, version)
        )
        row = cursor.fetchone()
        if row:
            return json.loads(row[0])
        return None

    def get_embeddings_for_model(
        self,
        model: str,
        version: str
    ) -> Dict[str, List[float]]:
        """Retrieves all node vector embeddings matching a specific model and version, mapped by entity ID."""
        cursor = self._conn.cursor()
        cursor.execute(
            "SELECT entity_id, embedding FROM node_embeddings WHERE embedding_model = ? AND embedding_version = ?",
            (model, version)
        )
        rows = cursor.fetchall()
        return {row[0]: json.loads(row[1]) for row in rows}


class SQLiteGraphSession(GraphSession):
    """
    Manages SQLite connection contexts, supporting transaction commits and rollbacks.
    """
    def __init__(self, conn: sqlite3.Connection):
        self._conn = conn
        self._repo = SQLiteGraphRepository(conn)

    def __enter__(self) -> "SQLiteGraphSession":
        return self

    def __exit__(self, exc_type, exc_val, exc_tb) -> None:
        try:
            if exc_type is not None:
                self.rollback()
            else:
                self.commit()
        finally:
            self._conn.close()

    def commit(self) -> None:
        self._conn.commit()

    def rollback(self) -> None:
        self._conn.rollback()

    @property
    def repository(self) -> GraphRepository:
        return self._repo


class SQLiteSessionProvider(SessionProvider):
    """
    Factory provider for establishing SQLite GraphSessions.
    """
    def __init__(self, database_url: str):
        import uuid
        self.database_url = database_url
        self._unique_mem_id = uuid.uuid4().hex
        self.db_path = self._resolve_db_path(database_url)
        self.is_uri = self.db_path.startswith("file:") or "mode=memory" in self.db_path
        self._keepalive_conn = None
        
        if self.is_uri:
            # Open a keep-alive connection so the shared-cache memory database isn't destroyed
            self._keepalive_conn = sqlite3.connect(self.db_path, uri=True, check_same_thread=False, timeout=30.0)
            self._keepalive_conn.execute("PRAGMA foreign_keys = ON;")
            _create_tables(self._keepalive_conn)
        else:
            conn = sqlite3.connect(self.db_path, check_same_thread=False, timeout=30.0)
            conn.execute("PRAGMA foreign_keys = ON;")
            _create_tables(conn)
            conn.close()

    def _resolve_db_path(self, url: str) -> str:
        # SQLite URL pattern matching
        if url.startswith("sqlite:///"):
            path = url[10:]
        elif url.startswith("sqlite://"):
            path = url[9:]
        else:
            path = url
            
        if path == ":memory:":
            return f"file:memdb_{self._unique_mem_id}?mode=memory&cache=shared"
        return path

    def get_session(self) -> GraphSession:
        conn = sqlite3.connect(self.db_path, uri=self.is_uri, check_same_thread=False, timeout=30.0)
        conn.execute("PRAGMA foreign_keys = ON;")
        _create_tables(conn)
        return SQLiteGraphSession(conn)
