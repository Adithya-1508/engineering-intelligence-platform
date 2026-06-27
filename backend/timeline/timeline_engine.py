from datetime import datetime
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
    TimelineEventEntity,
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

class TimelineEngine:
    def __init__(self, repo: GraphRepository):
        self.repo = repo

    def _parse_datetime(self, val: Any) -> datetime:
        if isinstance(val, datetime):
            return val
        if isinstance(val, str):
            try:
                s = val.replace("Z", "+00:00")
                return datetime.fromisoformat(s)
            except Exception:
                pass
        return datetime.utcnow()

    def _is_adr(self, entity: Entity) -> bool:
        if entity.type not in (EntityType.DOCUMENT, EntityType.FILE):
            return False
        entity_id_lower = entity.id.lower()
        path = getattr(entity, "path", "") or entity.properties.get("path", "")
        title = getattr(entity, "title", "") or entity.properties.get("title", "")
        search_str = f"{entity_id_lower} {str(path).lower()} {str(title).lower()}"
        return "adr" in search_str or "architecture decision" in search_str

    def _is_incident(self, entity: Entity) -> bool:
        if entity.type not in (EntityType.ISSUE, EntityType.TIMELINE_EVENT):
            return False
        if entity.type == EntityType.TIMELINE_EVENT and getattr(entity, "event_type", "") == "incident":
            return True
        entity_id_lower = entity.id.lower()
        title = getattr(entity, "title", "") or entity.properties.get("title", "")
        body = getattr(entity, "body", "") or entity.properties.get("body", "")
        desc = getattr(entity, "description", "") or entity.properties.get("description", "")
        event_type = getattr(entity, "event_type", "") or entity.properties.get("event_type", "")
        incident_keywords = ["incident", "outage", "bug", "failure", "postmortem", "alert"]
        search_str = f"{entity_id_lower} {str(title).lower()} {str(body).lower()} {str(desc).lower()} {str(event_type).lower()}"
        return any(kw in search_str for kw in incident_keywords)

    def _map_to_timeline_event(self, entity: Entity) -> Optional[TimelineEventEntity]:
        if isinstance(entity, TimelineEventEntity):
            # Ensure properties has source_id
            props = dict(entity.properties) if entity.properties else {}
            if "source_id" not in props:
                props["source_id"] = entity.id
            return TimelineEventEntity(
                id=entity.id,
                type=EntityType.TIMELINE_EVENT,
                event_type=entity.event_type,
                description=entity.description,
                timestamp=self._parse_datetime(entity.timestamp),
                properties=props,
                created_at=entity.created_at,
                updated_at=entity.updated_at
            )

        if isinstance(entity, CommitEntity):
            props = dict(entity.properties) if entity.properties else {}
            props.update({
                "source_id": entity.id,
                "author_name": entity.author_name,
                "author_email": entity.author_email,
                "sha": entity.sha
            })
            return TimelineEventEntity(
                id=f"timeline::commit::{entity.sha}",
                type=EntityType.TIMELINE_EVENT,
                event_type="commit",
                description=entity.message,
                timestamp=self._parse_datetime(entity.committed_at),
                properties=props,
                created_at=entity.created_at,
                updated_at=entity.updated_at
            )

        if isinstance(entity, PullRequestEntity):
            if entity.merged_at is not None:
                props = dict(entity.properties) if entity.properties else {}
                props.update({
                    "source_id": entity.id,
                    "number": entity.number,
                    "state": entity.state,
                    "source_branch": entity.source_branch,
                    "target_branch": entity.target_branch
                })
                return TimelineEventEntity(
                    id=f"timeline::pr::{entity.number}",
                    type=EntityType.TIMELINE_EVENT,
                    event_type="pr_merged",
                    description=entity.title,
                    timestamp=self._parse_datetime(entity.merged_at),
                    properties=props,
                    created_at=entity.created_at,
                    updated_at=entity.updated_at
                )
            return None

        if isinstance(entity, IssueEntity):
            if self._is_incident(entity):
                props = dict(entity.properties) if entity.properties else {}
                props.update({
                    "source_id": entity.id,
                    "number": entity.number,
                    "state": entity.state,
                    "created_by": entity.created_by,
                    "closed_at": entity.closed_at.isoformat() if entity.closed_at else None
                })
                return TimelineEventEntity(
                    id=f"timeline::issue::{entity.number}",
                    type=EntityType.TIMELINE_EVENT,
                    event_type="incident",
                    description=entity.title,
                    timestamp=self._parse_datetime(entity.created_at),
                    properties=props,
                    created_at=entity.created_at,
                    updated_at=entity.updated_at
                )
            return None

        if isinstance(entity, DocumentEntity):
            if self._is_adr(entity):
                props = dict(entity.properties) if entity.properties else {}
                props.update({
                    "source_id": entity.id,
                    "path": entity.path
                })
                return TimelineEventEntity(
                    id=f"timeline::adr::{entity.id}",
                    type=EntityType.TIMELINE_EVENT,
                    event_type="adr",
                    description=entity.title,
                    timestamp=self._parse_datetime(entity.created_at),
                    properties=props,
                    created_at=entity.created_at,
                    updated_at=entity.updated_at
                )
            return None

        return None

    def _parse_entity_from_row(self, row: Dict[str, Any]) -> Optional[Entity]:
        properties_json = row.get("properties")
        if not properties_json:
            return None
        try:
            data = json.loads(properties_json)
            node_type = data.get("type")
            cls = ENTITY_TYPE_MAP.get(node_type, Entity)
            if hasattr(cls, "model_validate"):
                return cls.model_validate(data)
            else:
                return cls.parse_obj(data)
        except Exception:
            return None

    def get_timeline(
        self,
        start_time: Optional[datetime] = None,
        end_time: Optional[datetime] = None,
        event_types: Optional[List[str]] = None,
        limit: int = 100,
        ascending: bool = True
    ) -> List[TimelineEventEntity]:
        """
        Queries the repository for event-based nodes, converts them to standard format,
        and returns them sorted chronologically.
        """
        query = """
        SELECT properties FROM nodes 
        WHERE type IN ('commit', 'pull_request', 'issue', 'document', 'timeline_event')
        """
        rows = self.repo.execute_query(query)
        
        events = []
        for r in rows:
            entity = self._parse_entity_from_row(r)
            if not entity:
                continue
            
            timeline_event = self._map_to_timeline_event(entity)
            if not timeline_event:
                continue
            
            # Filter by event_types
            if event_types is not None:
                matched_type = False
                for et in event_types:
                    if et == "deployment" and timeline_event.event_type in ("deployment", "stage_deploy"):
                        matched_type = True
                        break
                    elif et == timeline_event.event_type:
                        matched_type = True
                        break
                if not matched_type:
                    continue

            # Filter by start_time / end_time
            ts = timeline_event.timestamp
            if ts.tzinfo is not None:
                ts = ts.replace(tzinfo=None)
                
            if start_time is not None:
                st = start_time.replace(tzinfo=None) if start_time.tzinfo is not None else start_time
                if ts < st:
                    continue
            if end_time is not None:
                et = end_time.replace(tzinfo=None) if end_time.tzinfo is not None else end_time
                if ts > et:
                    continue

            events.append(timeline_event)

        # Sort chronologically
        events.sort(key=lambda e: e.timestamp, reverse=not ascending)
        return events[:limit]

    def get_timeline_for_file(
        self,
        file_id: str,
        start_time: Optional[datetime] = None,
        end_time: Optional[datetime] = None,
        event_types: Optional[List[str]] = None,
        limit: int = 100,
        ascending: bool = True
    ) -> List[TimelineEventEntity]:
        """
        Reconstructs history for a specific file (commits modifying it, incidents referencing it, ADRs linked to it).
        """
        # Find all nodes connected to the file up to 3 hops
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
            WHERE c.depth < 3
              AND instr('|||' || c.path_str || '|||', '|||' || CASE WHEN e.source_id = c.id THEN e.target_id ELSE e.source_id END || '|||') = 0
        )
        SELECT DISTINCT n.properties 
        FROM connected_nodes c
        JOIN nodes n ON c.id = n.id;
        """
        rows = self.repo.execute_query(query, {"entity_id": file_id})
        
        events = []
        for r in rows:
            entity = self._parse_entity_from_row(r)
            if not entity:
                continue
            
            timeline_event = self._map_to_timeline_event(entity)
            if not timeline_event:
                continue
            
            # Filter by event_types
            if event_types is not None:
                matched_type = False
                for et in event_types:
                    if et == "deployment" and timeline_event.event_type in ("deployment", "stage_deploy"):
                        matched_type = True
                        break
                    elif et == timeline_event.event_type:
                        matched_type = True
                        break
                if not matched_type:
                    continue

            # Filter by start_time / end_time
            ts = timeline_event.timestamp
            if ts.tzinfo is not None:
                ts = ts.replace(tzinfo=None)
                
            if start_time is not None:
                st = start_time.replace(tzinfo=None) if start_time.tzinfo is not None else start_time
                if ts < st:
                    continue
            if end_time is not None:
                et = end_time.replace(tzinfo=None) if end_time.tzinfo is not None else end_time
                if ts > et:
                    continue

            events.append(timeline_event)

        # Sort chronologically
        events.sort(key=lambda e: e.timestamp, reverse=not ascending)
        return events[:limit]

    def get_timeline_for_developer(
        self,
        developer_id: str,
        start_time: Optional[datetime] = None,
        end_time: Optional[datetime] = None,
        event_types: Optional[List[str]] = None,
        limit: int = 100,
        ascending: bool = True
    ) -> List[TimelineEventEntity]:
        """
        Reconstructs history for a developer (commits they authored, PRs they merged, issues they opened/closed).
        """
        # Fetch developer details to search by email/username/name property matching
        developer = self.repo.get_node(developer_id, DeveloperEntity)
        dev_emails = []
        dev_names = []
        dev_usernames = []
        if developer:
            if developer.email:
                dev_emails.append(developer.email)
            if developer.name:
                dev_names.append(developer.name)
            if developer.username:
                dev_usernames.append(developer.username)
        
        # Add fallback ids
        if "@" in developer_id:
            dev_emails.append(developer_id)
        else:
            dev_usernames.append(developer_id)

        # 1. Gather nodes connected in the graph via CTE up to 3 hops (e.g. Developer --AUTHORED--> Commit)
        query_cte = """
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
            WHERE c.depth < 3
              AND instr('|||' || c.path_str || '|||', '|||' || CASE WHEN e.source_id = c.id THEN e.target_id ELSE e.source_id END || '|||') = 0
        )
        SELECT DISTINCT n.properties 
        FROM connected_nodes c
        JOIN nodes n ON c.id = n.id;
        """
        rows = self.repo.execute_query(query_cte, {"entity_id": developer_id})

        # 2. Gather nodes by scanning all potential event nodes for property matches
        query_all_potential = """
        SELECT properties FROM nodes 
        WHERE type IN ('commit', 'pull_request', 'issue', 'timeline_event')
        """
        rows_all = self.repo.execute_query(query_all_potential)

        seen_event_ids = set()
        events = []

        def process_entity(entity: Entity):
            timeline_event = self._map_to_timeline_event(entity)
            if not timeline_event:
                return
            
            if timeline_event.id in seen_event_ids:
                return

            # Match author properties for developer
            is_match = False
            
            # Check properties dictionary and fields
            author_email = timeline_event.properties.get("author_email")
            author_name = timeline_event.properties.get("author_name")
            created_by = timeline_event.properties.get("created_by")
            
            # Direct check on source entity fields if available
            if isinstance(entity, CommitEntity):
                author_email = entity.author_email
                author_name = entity.author_name
            elif isinstance(entity, IssueEntity):
                created_by = entity.created_by
                
            if author_email and any(email.lower() == author_email.lower() for email in dev_emails):
                is_match = True
            elif author_name and any(name.lower() == author_name.lower() for name in dev_names + dev_usernames):
                is_match = True
            elif created_by and any(username.lower() == created_by.lower() for username in dev_usernames + dev_names):
                is_match = True
            # Also check if it was retrieved via graph connection CTE
            elif entity.id in graph_connected_ids:
                is_match = True

            if not is_match:
                return

            # Filter by event_types
            if event_types is not None:
                matched_type = False
                for et in event_types:
                    if et == "deployment" and timeline_event.event_type in ("deployment", "stage_deploy"):
                        matched_type = True
                        break
                    elif et == timeline_event.event_type:
                        matched_type = True
                        break
                if not matched_type:
                    return

            # Filter by start_time / end_time
            ts = timeline_event.timestamp
            if ts.tzinfo is not None:
                ts = ts.replace(tzinfo=None)
                
            if start_time is not None:
                st = start_time.replace(tzinfo=None) if start_time.tzinfo is not None else start_time
                if ts < st:
                    return
            if end_time is not None:
                et = end_time.replace(tzinfo=None) if end_time.tzinfo is not None else end_time
                if ts > et:
                    return

            seen_event_ids.add(timeline_event.id)
            events.append(timeline_event)

        # Parse graph connected node IDs first
        graph_connected_ids = set()
        graph_connected_entities = []
        for r in rows:
            ent = self._parse_entity_from_row(r)
            if ent:
                graph_connected_ids.add(ent.id)
                graph_connected_entities.append(ent)

        for ent in graph_connected_entities:
            process_entity(ent)

        for r in rows_all:
            ent = self._parse_entity_from_row(r)
            if ent:
                process_entity(ent)

        # Sort chronologically
        events.sort(key=lambda e: e.timestamp, reverse=not ascending)
        return events[:limit]

    def get_timeline_for_service(
        self,
        service_name: str,
        start_time: Optional[datetime] = None,
        end_time: Optional[datetime] = None,
        event_types: Optional[List[str]] = None,
        limit: int = 100,
        ascending: bool = True
    ) -> List[TimelineEventEntity]:
        """
        Reconstructs history for a service (deployments, incidents, related configs/repositories).
        """
        # Find Repository nodes matching the service_name
        repos = self.repo.search_nodes_by_property(entity_type=EntityType.REPOSITORY, filters={"name": service_name})
        
        seed_ids = {f"repo::{service_name}", service_name}
        for repo_node in repos:
            seed_ids.add(repo_node.id)

        # 1. Run CTE from each seed node to gather graph connected entities
        connected_properties = []
        seen_ids = set()

        for seed_id in seed_ids:
            query_cte = """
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
                WHERE c.depth < 3
                  AND instr('|||' || c.path_str || '|||', '|||' || CASE WHEN e.source_id = c.id THEN e.target_id ELSE e.source_id END || '|||') = 0
            )
            SELECT DISTINCT n.properties 
            FROM connected_nodes c
            JOIN nodes n ON c.id = n.id;
            """
            try:
                rows = self.repo.execute_query(query_cte, {"entity_id": seed_id})
                for r in rows:
                    prop_json = r.get("properties")
                    if prop_json:
                        data = json.loads(prop_json)
                        nid = data.get("id")
                        if nid and nid not in seen_ids:
                            seen_ids.add(nid)
                            connected_properties.append(r)
            except Exception:
                # Seed node might not exist in database, ignore
                pass

        # 2. Query nodes explicitly tagged with this service_name in properties
        query_service_prop = """
        SELECT properties FROM nodes WHERE 
        json_extract(properties, '$.service') = :service_name OR 
        json_extract(properties, '$.service_name') = :service_name OR
        json_extract(properties, '$.properties.service') = :service_name OR
        json_extract(properties, '$.properties.service_name') = :service_name
        """
        rows_prop = self.repo.execute_query(query_service_prop, {"service_name": service_name})
        for r in rows_prop:
            prop_json = r.get("properties")
            if prop_json:
                data = json.loads(prop_json)
                nid = data.get("id")
                if nid and nid not in seen_ids:
                    seen_ids.add(nid)
                    connected_properties.append(r)

        events = []
        for r in connected_properties:
            entity = self._parse_entity_from_row(r)
            if not entity:
                continue
            
            timeline_event = self._map_to_timeline_event(entity)
            if not timeline_event:
                continue
            
            # Filter by event_types
            if event_types is not None:
                matched_type = False
                for et in event_types:
                    if et == "deployment" and timeline_event.event_type in ("deployment", "stage_deploy"):
                        matched_type = True
                        break
                    elif et == timeline_event.event_type:
                        matched_type = True
                        break
                if not matched_type:
                    continue

            # Filter by start_time / end_time
            ts = timeline_event.timestamp
            if ts.tzinfo is not None:
                ts = ts.replace(tzinfo=None)
                
            if start_time is not None:
                st = start_time.replace(tzinfo=None) if start_time.tzinfo is not None else start_time
                if ts < st:
                    continue
            if end_time is not None:
                et = end_time.replace(tzinfo=None) if end_time.tzinfo is not None else end_time
                if ts > et:
                    continue

            events.append(timeline_event)

        # Sort chronologically
        events.sort(key=lambda e: e.timestamp, reverse=not ascending)
        return events[:limit]
