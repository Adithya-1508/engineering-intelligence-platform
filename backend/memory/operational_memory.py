from datetime import datetime
from typing import Any, Dict, List, Optional
from backend.memory.base_memory import BaseMemory
from backend.graph.ontology import TimelineEventEntity, Entity, EntityType

class OperationalMemory(BaseMemory):
    """
    Handles deployments and operational configurations, allowing lookup of active environments.
    """
    def record_deployment(
        self,
        service_name: str,
        environment: str,
        version: str,
        status: str = "active",
        config_data: Optional[Dict[str, Any]] = None,
        timestamp: Optional[datetime] = None
    ) -> TimelineEventEntity:
        """
        Records a deployment as a TimelineEventEntity.
        """
        ts = timestamp or datetime.utcnow()
        deploy_id = f"deployment::{service_name}::{environment}::{version}"
        
        deployment_event = TimelineEventEntity(
            id=deploy_id,
            type=EntityType.TIMELINE_EVENT,
            event_type="deployment",
            description=f"Deployment of {service_name} v{version} to {environment}",
            timestamp=ts,
            properties={
                "service_name": service_name,
                "environment": environment,
                "version": version,
                "status": status,
                "config_data": config_data or {}
            }
        )
        self.repo.add_node(deployment_event)
        return deployment_event

    def retrieve_active_deployments(self, service_name: str) -> List[TimelineEventEntity]:
        """
        Retrieves active deployments by service.
        """
        nodes = self.repo.search_nodes_by_property(
            entity_type=EntityType.TIMELINE_EVENT,
            filters={"service_name": service_name, "status": "active"}
        )
        return [n for n in nodes if isinstance(n, TimelineEventEntity)]

    def record_config(self, service_name: str, config_data: Dict[str, Any]) -> Entity:
        """
        Records operational configuration for a service.
        """
        config_id = f"config::{service_name}"
        config_entity = Entity(
            id=config_id,
            type=EntityType.MEMORY_NODE,
            properties={
                "service_name": service_name,
                "config_data": config_data
            }
        )
        self.repo.add_node(config_entity)
        return config_entity

    def retrieve_config(self, service_name: str) -> Optional[Entity]:
        """
        Retrieves configuration for a service.
        """
        return self.repo.get_node(f"config::{service_name}", Entity)
