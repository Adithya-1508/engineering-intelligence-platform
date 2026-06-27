from datetime import datetime
from enum import Enum
from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field

class EntityType(str, Enum):
    """Enumeration of all node types supported in the platform graph."""
    REPOSITORY = "repository"
    FILE = "file"
    COMMIT = "commit"
    DEVELOPER = "developer"
    ISSUE = "issue"
    PULL_REQUEST = "pull_request"
    CLASS_DEF = "class_def"
    FUNCTION_DEF = "function_def"
    DOCUMENT = "document"
    MEMORY_NODE = "memory_node"
    TIMELINE_EVENT = "timeline_event"

class RelationshipType(str, Enum):
    """Enumeration of all directed relationship (edge) types in the platform graph."""
    CONTAINS = "CONTAINS"          # e.g., Repository contains File, Class contains Function
    MODIFIED = "MODIFIED"          # e.g., Commit modified File
    AUTHORED = "AUTHORED"          # e.g., Developer authored Commit/PR/Issue
    REFERENCES = "REFERENCES"      # e.g., Pull Request references Issue, Function references Function
    DEPENDS_ON = "DEPENDS_ON"      # e.g., File depends on File, Repository depends on Repository
    RESOLVED = "RESOLVED"          # e.g., Commit or Pull Request resolved Issue
    PART_OF = "PART_OF"            # e.g., Class is part of File
    ASSOCIATED_WITH = "ASSOCIATED_WITH" # e.g., Memory/Timeline associated with Entity

class Entity(BaseModel):
    """Base class for all nodes in the property graph."""
    id: str = Field(..., description="Unique identifier for the entity (e.g., URI, Git SHA, UUID, or Path)")
    type: EntityType = Field(..., description="The type classification of the entity")
    properties: Dict[str, Any] = Field(default_factory=dict, description="Arbitrary metadata attributes associated with the entity")
    created_at: datetime = Field(default_factory=datetime.utcnow, description="Timestamp when the entity was indexed")
    updated_at: datetime = Field(default_factory=datetime.utcnow, description="Timestamp of the last metadata update")

    class Config:
        use_enum_values = True
        populate_by_name = True

# --- Specialized Entity Models ---

class RepositoryEntity(Entity):
    """Represents a VCS repository."""
    name: str = Field(..., description="Name of the repository")
    owner: str = Field(..., description="Owner or organization name")
    url: Optional[str] = Field(None, description="Web URL of the repository")
    description: Optional[str] = Field(None, description="Repository description")
    primary_language: Optional[str] = Field(None, description="Dominant programming language")

class FileEntity(Entity):
    """Represents a code or documentation file."""
    path: str = Field(..., description="Relative path from repository root")
    extension: str = Field(..., description="File extension (without dot)")
    size_bytes: int = Field(..., description="File size in bytes")
    content_hash: str = Field(..., description="SHA-256 hash of the file content for change tracking")
    mime_type: Optional[str] = Field(None, description="Detected MIME type")

class CommitEntity(Entity):
    """Represents a Git commit."""
    sha: str = Field(..., description="Full git commit SHA")
    message: str = Field(..., description="Commit message")
    author_name: str = Field(..., description="Commit author name")
    author_email: str = Field(..., description="Commit author email")
    committed_at: datetime = Field(..., description="Commit timestamp")

class DeveloperEntity(Entity):
    """Represents a developer (author, committer, assignee)."""
    username: str = Field(..., description="VCS system username")
    email: str = Field(..., description="Primary email address")
    name: Optional[str] = Field(None, description="Display name")

class IssueEntity(Entity):
    """Represents a task, bug, or feature issue."""
    number: int = Field(..., description="Issue number in repository tracking")
    title: str = Field(..., description="Title of the issue")
    body: Optional[str] = Field(None, description="Issue markdown body content")
    state: str = Field(..., description="Status (e.g., 'open', 'closed')")
    created_by: str = Field(..., description="Identifier of developer who created the issue")
    closed_at: Optional[datetime] = Field(None, description="Timestamp when closed")

class PullRequestEntity(Entity):
    """Represents a merge request or pull request."""
    number: int = Field(..., description="PR number")
    title: str = Field(..., description="Title of the PR")
    body: Optional[str] = Field(None, description="PR body content")
    state: str = Field(..., description="PR status (e.g., 'open', 'closed', 'merged')")
    source_branch: str = Field(..., description="Name of the source branch")
    target_branch: str = Field(..., description="Name of the destination branch")
    merged_at: Optional[datetime] = Field(None, description="Timestamp when PR was merged")

class ClassEntity(Entity):
    """Represents a parsed Class definition within a source file."""
    name: str = Field(..., description="Class name")
    start_line: int = Field(..., description="1-indexed starting line number")
    end_line: int = Field(..., description="1-indexed ending line number")
    file_path: str = Field(..., description="Relative path to file containing class definition")

class FunctionEntity(Entity):
    """Represents a parsed Function or Method definition."""
    name: str = Field(..., description="Function/Method name")
    signature: str = Field(..., description="Complete method signature details")
    start_line: int = Field(..., description="1-indexed starting line number")
    end_line: int = Field(..., description="1-indexed ending line number")
    file_path: str = Field(..., description="Relative path to file containing function definition")

class DocumentEntity(Entity):
    """Represents documentation, wikis, or readmes."""
    title: str = Field(..., description="Document title")
    path: str = Field(..., description="Path to the document file")
    content_hash: str = Field(..., description="SHA-256 hash of document contents")
    mime_type: str = Field("text/markdown", description="MIME type of document content")

class MemoryEntity(Entity):
    """Represents an agent's episodic/semantic memory item."""
    content: str = Field(..., description="Structured memory text or insight")
    importance: float = Field(0.5, description="Importance weighting (0.0 to 1.0) for decay algorithms")
    last_accessed: datetime = Field(default_factory=datetime.utcnow, description="Timestamp of last recall")
    embedding_vector: Optional[List[float]] = Field(None, description="High-dimensional embedding for vector search")

class TimelineEventEntity(Entity):
    """Represents a serialized historical event for timeline visualization."""
    event_type: str = Field(..., description="Type of event (e.g., 'commit_push', 'alert', 'stage_deploy')")
    description: str = Field(..., description="Description summary of what occurred")
    timestamp: datetime = Field(..., description="Time when the event occurred")

# --- Relationship Representation ---

class Edge(BaseModel):
    """Represents a directed link connecting two Entities in the graph."""
    source_id: str = Field(..., description="The unique ID of the starting node")
    target_id: str = Field(..., description="The unique ID of the ending node")
    type: RelationshipType = Field(..., description="Type of connection/relationship")
    properties: Dict[str, Any] = Field(default_factory=dict, description="Metadata dictionary for edge properties")
    created_at: datetime = Field(default_factory=datetime.utcnow, description="Timestamp when edge was created")

    class Config:
        use_enum_values = True
