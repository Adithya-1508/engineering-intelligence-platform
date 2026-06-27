import subprocess
import os
import logging
from datetime import datetime
from typing import Dict, List, Any, Optional, TypedDict
from backend.graph.ontology import CommitEntity, DeveloperEntity, Edge, EntityType, RelationshipType

logger = logging.getLogger(__name__)

class GitParserResult(TypedDict):
    commits: List[CommitEntity]
    developers: List[DeveloperEntity]
    edges: List[Edge]

def make_relative(path: str, workspace_root: Optional[str] = None) -> str:
    """Helper to convert a file path to a relative path from the workspace root."""
    if not workspace_root:
        workspace_root = os.getenv("PLATFORM_WORKSPACE_ROOT")
    if not workspace_root:
        try:
            from backend.config.settings import settings
            workspace_root = settings.WORKSPACE_ROOT
        except Exception:
            pass
    if workspace_root:
        abs_root = os.path.abspath(workspace_root)
        abs_path = os.path.abspath(path)
        is_prefix = False
        if os.name == 'nt':
            is_prefix = abs_path.lower().startswith(abs_root.lower())
        else:
            is_prefix = abs_path.startswith(abs_root)
        if is_prefix:
            return os.path.relpath(abs_path, abs_root).replace("\\", "/")
    return os.path.normpath(path).replace("\\", "/")

def parse_log_output(log_content: str, workspace_root: Optional[str] = None) -> GitParserResult:
    """
    Parses the raw text output from a custom git log command.
    Generates CommitEntity, DeveloperEntity, and relationship Edge structures.
    """
    commits: List[CommitEntity] = []
    developers: Dict[str, DeveloperEntity] = {}
    edges: List[Edge] = []
    
    blocks: List[List[str]] = []
    current_block: List[str] = []
    
    # Split the raw output into blocks by commit headers
    for line in log_content.splitlines():
        if line.startswith("COMMIT:"):
            if current_block:
                blocks.append(current_block)
            current_block = [line]
        else:
            current_block.append(line)
    if current_block:
        blocks.append(current_block)
        
    for block in blocks:
        sha = ""
        author = ""
        email = ""
        date_str = ""
        msg_lines = []
        changed_files = []
        
        in_msg = False
        parsed_msg = False
        
        for line in block:
            if line.startswith("COMMIT:"):
                sha = line[7:].strip()
            elif line.startswith("AUTHOR:") and not in_msg:
                author = line[7:].strip()
            elif line.startswith("EMAIL:") and not in_msg:
                email = line[6:].strip()
            elif line.startswith("DATE:") and not in_msg:
                date_str = line[5:].strip()
            elif line.startswith("MSG:") and not in_msg:
                msg_lines.append(line[4:])
                in_msg = True
            elif in_msg:
                if line.rstrip() == "---END_MSG---":
                    in_msg = False
                    parsed_msg = True
                else:
                    msg_lines.append(line)
            elif parsed_msg:
                # Expecting numstat lines: <added> <removed> <filename>
                if not line.strip():
                    continue
                parts = line.split(maxsplit=2)
                if len(parts) == 3:
                    added_str, removed_str, filename = parts
                    try:
                        added = int(added_str) if added_str != "-" else 0
                        removed = int(removed_str) if removed_str != "-" else 0
                    except ValueError:
                        added, removed = 0, 0
                    changed_files.append({
                        "filename": filename,
                        "added": added,
                        "removed": removed
                    })
                    
        if not sha:
            continue
            
        message = "\n".join(msg_lines).strip()
        try:
            committed_at = datetime.fromisoformat(date_str)
        except Exception:
            committed_at = datetime.utcnow()
            
        # Clean username from email/author name
        username = email.split('@')[0] if email else author.lower().replace(" ", "_")
        dev_id = f"developer::{username}"
        
        if dev_id not in developers:
            developers[dev_id] = DeveloperEntity(
                id=dev_id,
                type=EntityType.DEVELOPER,
                username=username,
                email=email or "unknown@example.com",
                name=author,
                properties={}
            )
            
        commit_entity = CommitEntity(
            id=sha,
            type=EntityType.COMMIT,
            sha=sha,
            message=message,
            author_name=author,
            author_email=email,
            committed_at=committed_at,
            properties={
                "changed_files": changed_files
            }
        )
        commits.append(commit_entity)
        
        # Add AUTHORED edge: Developer -> AUTHORED -> Commit
        edges.append(Edge(
            source_id=dev_id,
            target_id=sha,
            type=RelationshipType.AUTHORED,
            properties={}
        ))
        
        # Add MODIFIED edge for each file
        for cf in changed_files:
            rel_file_path = make_relative(cf["filename"], workspace_root)
            file_id = rel_file_path  # The standard is file path as ID
            edges.append(Edge(
                source_id=sha,
                target_id=file_id,
                type=RelationshipType.MODIFIED,
                properties={
                    "added": cf["added"],
                    "removed": cf["removed"]
                }
            ))
            
    return {
        "commits": commits,
        "developers": list(developers.values()),
        "edges": edges
    }

def parse_git_log(repo_path: str, max_commits: int = 100) -> GitParserResult:
    """
    Executes a subprocess to retrieve the git history of the specified repository path
    and parses it into ontology entity and edge relationships.
    Handles errors gracefully by returning empty collections.
    """
    cmd = [
        "git", "log",
        f"-n", str(max_commits),
        "--numstat",
        "--pretty=format:COMMIT:%H%nAUTHOR:%an%nEMAIL:%ae%nDATE:%aI%nMSG:%B%n---END_MSG---"
    ]
    
    try:
        # Verify repo_path is a directory before running
        if not os.path.isdir(repo_path):
            logger.error(f"Provided repository path is not a directory: {repo_path}")
            return {"commits": [], "developers": [], "edges": []}
            
        result = subprocess.run(
            cmd,
            cwd=repo_path,
            capture_output=True,
            text=True,
            check=True,
            encoding='utf-8',
            errors='ignore'
        )
        return parse_log_output(result.stdout, workspace_root=repo_path)
    except subprocess.CalledProcessError as e:
        logger.error(f"Git log execution failed in '{repo_path}': {e.stderr or e.output}")
        return {"commits": [], "developers": [], "edges": []}
    except FileNotFoundError:
        logger.error("Git binary was not found in path. Subprocess failed.")
        return {"commits": [], "developers": [], "edges": []}
    except Exception as e:
        logger.error(f"Unexpected error parsing git log in '{repo_path}': {e}", exc_info=True)
        return {"commits": [], "developers": [], "edges": []}
