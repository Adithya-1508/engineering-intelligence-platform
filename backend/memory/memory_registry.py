from typing import Dict, List
from backend.graph.ontology import EntityType

# Define formal mapping from Memory Type to allowed Graph EntityTypes
MEMORY_ENTITY_MAPPING: Dict[str, List[EntityType]] = {
    "structural": [
        EntityType.REPOSITORY,
        EntityType.FILE,
        EntityType.CLASS_DEF,
        EntityType.FUNCTION_DEF
    ],
    "architectural": [
        EntityType.DOCUMENT  # Filtered by properties["document_type"] == "adr"
    ],
    "operational": [
        EntityType.TIMELINE_EVENT  # Filtered by event_type not in ("incident", "outage")
    ],
    "failure": [
        EntityType.ISSUE,
        EntityType.TIMELINE_EVENT  # Filtered by event_type in ("incident", "outage")
    ],
    "human": [
        EntityType.DEVELOPER,
        EntityType.COMMIT,
        EntityType.PULL_REQUEST
    ],
    "documentation": [
        EntityType.DOCUMENT  # Filtered by properties["document_type"] != "adr"
    ]
}

class MemoryRegistry:
    """
    Registry detailing the formal mapping of Engineering Memory categories
    to underlying Graph Database EntityTypes.
    Allows memory-aware semantic search filtering.
    """
    
    @staticmethod
    def get_entity_types_for_memory(memory_name: str) -> List[EntityType]:
        """
        Returns the list of EntityType enums associated with a given engineering memory category.
        """
        name_clean = memory_name.lower().strip()
        
        # Mapping variants (e.g. 'architecture' vs 'architectural')
        if name_clean in ("architectural", "architecture", "adr"):
            return MEMORY_ENTITY_MAPPING["architectural"]
        elif name_clean in ("structural", "structure", "code"):
            return MEMORY_ENTITY_MAPPING["structural"]
        elif name_clean in ("operational", "operations", "deployment"):
            return MEMORY_ENTITY_MAPPING["operational"]
        elif name_clean in ("failure", "incidents", "bugs"):
            return MEMORY_ENTITY_MAPPING["failure"]
        elif name_clean in ("human", "authorship", "ownership"):
            return MEMORY_ENTITY_MAPPING["human"]
        elif name_clean in ("documentation", "docs"):
            return MEMORY_ENTITY_MAPPING["documentation"]
            
        return MEMORY_ENTITY_MAPPING.get(name_clean, [])

    @staticmethod
    def get_all_registered_memories() -> List[str]:
        return list(MEMORY_ENTITY_MAPPING.keys())
