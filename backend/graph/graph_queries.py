import json
from typing import Any, Dict, List, Optional

from backend.database.repository_interface import GraphRepository
from backend.graph.ontology import (
    Entity,
    EntityType,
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

def find_path(repo: GraphRepository, source_id: str, target_id: str) -> List[str]:
    """
    Reachability pathfinder: finds path between source_id and target_id using a recursive CTE.
    Returns a list of node IDs forming a path between two nodes, or an empty list if no path exists.
    """
    if source_id == target_id:
        return [source_id]

    # Recursive CTE in SQLite to find the shortest path while avoiding cycles
    query = """
    WITH RECURSIVE pathfinder(source_id, target_id, path_str, depth) AS (
        SELECT source_id, target_id, source_id || '|||' || target_id, 1
        FROM edges
        WHERE source_id = :source_id
        
        UNION ALL
        
        SELECT p.source_id, e.target_id, p.path_str || '|||' || e.target_id, p.depth + 1
        FROM pathfinder p
        JOIN edges e ON p.target_id = e.source_id
        WHERE instr('|||' || p.path_str || '|||', '|||' || e.target_id || '|||') = 0
          AND p.depth < 50
    )
    SELECT path_str
    FROM pathfinder
    WHERE target_id = :target_id
    ORDER BY depth ASC
    LIMIT 1;
    """
    results = repo.execute_query(query, {"source_id": source_id, "target_id": target_id})
    if not results:
        return []
    return results[0]["path_str"].split("|||")

def find_blast_radius(repo: GraphRepository, entity_id: str) -> List[Entity]:
    """
    Blast radius impact checker: finds all recursive descendants under 
    RelationshipType.DEPENDS_ON and RelationshipType.CONTAINS starting from the entity_id.
    """
    query = """
    WITH RECURSIVE descendants(id, path_str) AS (
        SELECT target_id, :entity_id || '|||' || target_id
        FROM edges
        WHERE source_id = :entity_id
          AND type IN ('DEPENDS_ON', 'CONTAINS')
          
        UNION ALL
        
        SELECT e.target_id, d.path_str || '|||' || e.target_id
        FROM descendants d
        JOIN edges e ON d.id = e.source_id
        WHERE e.type IN ('DEPENDS_ON', 'CONTAINS')
          AND instr('|||' || d.path_str || '|||', '|||' || e.target_id || '|||') = 0
    )
    SELECT DISTINCT n.properties 
    FROM descendants d
    JOIN nodes n ON d.id = n.id;
    """
    results = repo.execute_query(query, {"entity_id": entity_id})

    entities = []
    for r in results:
        properties_json = r["properties"]
        data = json.loads(properties_json)
        node_type = data.get("type")
        cls = ENTITY_TYPE_MAP.get(node_type, Entity)

        if hasattr(cls, "model_validate"):
            entity = cls.model_validate(data)
        else:
            entity = cls.parse_obj(data)
        entities.append(entity)

    return entities

def find_associated_adr_and_incidents(repo: GraphRepository, entity_id: str) -> Dict[str, List[Entity]]:
    """
    Entity-incident/ADR tracker: traverses links in an undirected fashion up to 6 hops
    to find Architecture Decision Records (ADRs) and incidents (Issues/TimelineEvents)
    associated with the starting code symbol or file.
    """
    query = """
    WITH RECURSIVE connected_nodes(id, path_str, depth) AS (
        SELECT :entity_id, :entity_id, 0
        
        UNION ALL
        
        SELECT 
            CASE 
                WHEN e.source_id = c.id THEN e.target_id 
                ELSE e.source_id 
            END,
            c.path_str || '|||' || CASE WHEN e.source_id = c.id THEN e.target_id ELSE e.source_id END,
            c.depth + 1
        FROM connected_nodes c
        JOIN edges e ON e.source_id = c.id OR e.target_id = c.id
        WHERE c.depth < 6
          AND instr('|||' || c.path_str || '|||', '|||' || CASE WHEN e.source_id = c.id THEN e.target_id ELSE e.source_id END || '|||') = 0
    )
    SELECT DISTINCT n.properties 
    FROM connected_nodes c
    JOIN nodes n ON c.id = n.id
    WHERE c.id != :entity_id;
    """
    results = repo.execute_query(query, {"entity_id": entity_id})

    adrs = []
    incidents = []

    for r in results:
        properties_json = r["properties"]
        data = json.loads(properties_json)
        node_type = data.get("type")
        cls = ENTITY_TYPE_MAP.get(node_type, Entity)

        if hasattr(cls, "model_validate"):
            entity = cls.model_validate(data)
        else:
            entity = cls.parse_obj(data)

        # Categorize node as ADR or Incident
        is_adr = False
        is_incident = False

        entity_id_lower = entity.id.lower()

        # Check for ADR: DocumentEntity or FileEntity containing "adr" pattern
        if entity.type in (EntityType.DOCUMENT, EntityType.FILE):
            # Check path and title/name properties
            path = entity.properties.get("path", "")
            if not path and hasattr(entity, "path"):
                path = getattr(entity, "path")
            
            title = entity.properties.get("title", "")
            if not title and hasattr(entity, "title"):
                title = getattr(entity, "title")

            if (
                "adr" in entity_id_lower or
                "architecture decision" in entity_id_lower or
                "adr" in str(path).lower() or
                "architecture decision" in str(path).lower() or
                "adr" in str(title).lower() or
                "architecture decision" in str(title).lower()
            ):
                is_adr = True

        # Check for Incident: IssueEntity or TimelineEventEntity representing an outage/alert/bug/incident
        elif entity.type in (EntityType.ISSUE, EntityType.TIMELINE_EVENT):
            title = entity.properties.get("title", "")
            if not title and hasattr(entity, "title"):
                title = getattr(entity, "title")

            body = entity.properties.get("body", "")
            if not body and hasattr(entity, "body"):
                body = getattr(entity, "body")

            desc = entity.properties.get("description", "")
            if not desc and hasattr(entity, "description"):
                desc = getattr(entity, "description")

            event_type = entity.properties.get("event_type", "")
            if not event_type and hasattr(entity, "event_type"):
                event_type = getattr(entity, "event_type")

            incident_keywords = ["incident", "outage", "bug", "failure", "postmortem", "alert"]
            
            search_str = f"{entity_id_lower} {str(title).lower()} {str(body).lower()} {str(desc).lower()} {str(event_type).lower()}"
            if any(kw in search_str for kw in incident_keywords):
                is_incident = True

        if is_adr:
            adrs.append(entity)
        elif is_incident:
            incidents.append(entity)

    return {"adrs": adrs, "incidents": incidents}
