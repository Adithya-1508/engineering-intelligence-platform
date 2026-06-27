from typing import Any, Dict, List, Optional
from backend.memory.base_memory import BaseMemory
from backend.graph.ontology import (
    DeveloperEntity, 
    PullRequestEntity, 
    Edge, 
    Entity, 
    EntityType, 
    RelationshipType
)

class HumanMemory(BaseMemory):
    """
    Handles developer records, PR discussions, review comments, and code ownership.
    Queries ownership and review history for code symbols or files.
    """
    def record_developer(self, developer: DeveloperEntity) -> None:
        """Records or updates a developer node."""
        self.repo.add_node(developer)

    def record_pull_request(self, pr: PullRequestEntity) -> None:
        """Records or updates a Pull Request node."""
        self.repo.add_node(pr)

    def record_ownership(self, developer_id: str, code_node_id: str, ownership_level: str = "primary") -> None:
        """
        Records code ownership relationship between a developer and a code node.
        """
        self._ensure_developer_exists(developer_id)
        self._ensure_node_exists(code_node_id, EntityType.FILE)

        # Create edge Developer --AUTHORED--> Code Node
        edge = Edge(
            source_id=developer_id,
            target_id=code_node_id,
            type=RelationshipType.AUTHORED,
            properties={"ownership_level": ownership_level, "role": "owner"}
        )
        self.repo.add_edge(edge)

    def record_review_comment(
        self,
        comment_id: str,
        pr_number: int,
        developer_id: str,
        code_node_id: str,
        comment_text: str
    ) -> Entity:
        """
        Records a review comment as a MEMORY_NODE, linking it to the PR, developer, and code node.
        """
        # Ensure PR, Developer, and Code Nodes exist
        pr_id = f"pr::{pr_number}"
        self._ensure_pr_exists(pr_number)
        self._ensure_developer_exists(developer_id)
        self._ensure_node_exists(code_node_id, EntityType.FILE)

        # Create the comment node
        comment_node = Entity(
            id=comment_id,
            type=EntityType.MEMORY_NODE,
            properties={
                "comment_text": comment_text,
                "pr_number": pr_number,
                "developer_id": developer_id,
                "code_node_id": code_node_id
            }
        )
        self.repo.add_node(comment_node)

        # Developer authored Comment
        self.repo.add_edge(Edge(
            source_id=developer_id,
            target_id=comment_id,
            type=RelationshipType.AUTHORED
        ))

        # PR contains Comment
        self.repo.add_edge(Edge(
            source_id=pr_id,
            target_id=comment_id,
            type=RelationshipType.CONTAINS
        ))

        # Comment is associated with Code Node
        self.repo.add_edge(Edge(
            source_id=comment_id,
            target_id=code_node_id,
            type=RelationshipType.ASSOCIATED_WITH
        ))

        return comment_node

    def query_ownership(self, code_node_id: str) -> List[Dict[str, Any]]:
        """
        Queries all ownership details for a code symbol or file.
        Returns a list of dicts with developer details and ownership level.
        """
        # Find incoming AUTHORED edges pointing to code_node_id
        edges = self.repo.get_edges(target_id=code_node_id, rel_type=RelationshipType.AUTHORED)
        ownership_list = []
        for edge in edges:
            if edge.properties.get("role") == "owner":
                dev = self.repo.get_node(edge.source_id, DeveloperEntity)
                if dev:
                    ownership_list.append({
                        "developer": dev,
                        "ownership_level": edge.properties.get("ownership_level", "primary")
                    })
        return ownership_list

    def query_review_history(self, code_node_id: str) -> List[Dict[str, Any]]:
        """
        Queries all review comments and discussion history associated with a code symbol or file.
        """
        # Find neighboring nodes of type MEMORY_NODE associated with code_node_id
        neighbors = self.repo.find_neighbors(code_node_id, rel_type=RelationshipType.ASSOCIATED_WITH, direction="both")
        history = []
        for n in neighbors:
            if n.type == EntityType.MEMORY_NODE and "comment_text" in n.properties:
                dev_id = n.properties.get("developer_id")
                pr_num = n.properties.get("pr_number")
                
                dev = self.repo.get_node(dev_id, DeveloperEntity) if dev_id else None
                pr = self.repo.get_node(f"pr::{pr_num}", PullRequestEntity) if pr_num else None

                history.append({
                    "comment_id": n.id,
                    "comment_text": n.properties.get("comment_text"),
                    "developer": dev,
                    "pull_request": pr
                })
        return history

    def _ensure_developer_exists(self, developer_id: str) -> None:
        if not self.repo.get_node(developer_id, DeveloperEntity):
            # Try to extract a username
            username = developer_id.split("::")[-1] if "::" in developer_id else developer_id
            placeholder = DeveloperEntity(
                id=developer_id,
                type=EntityType.DEVELOPER,
                username=username,
                email=f"{username}@placeholder.org",
                name=username,
                properties={"placeholder": True}
            )
            self.repo.add_node(placeholder)

    def _ensure_pr_exists(self, pr_number: int) -> None:
        pr_id = f"pr::{pr_number}"
        if not self.repo.get_node(pr_id, PullRequestEntity):
            placeholder = PullRequestEntity(
                id=pr_id,
                type=EntityType.PULL_REQUEST,
                number=pr_number,
                title=f"PR #{pr_number}",
                state="open",
                source_branch="unknown",
                target_branch="main",
                properties={"placeholder": True}
            )
            self.repo.add_node(placeholder)

    def _ensure_node_exists(self, node_id: str, default_type: EntityType) -> None:
        if not self.repo.get_node(node_id, Entity):
            placeholder = Entity(
                id=node_id,
                type=default_type,
                properties={"placeholder": True}
            )
            self.repo.add_node(placeholder)
