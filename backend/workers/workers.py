import os
import logging
from datetime import datetime
from typing import List, Dict, Any, Optional

from backend.database.repository_interface import GraphRepository
from backend.graph.ontology import (
    Entity,
    Edge,
    EntityType,
    RelationshipType,
    FileEntity,
    RepositoryEntity
)
from backend.parsers.python_ast import parse_file as parse_py_file
from backend.parsers.ts_ast import parse_ts_file
from backend.parsers.git_parser import parse_git_log
from backend.parsers.markdown_parser import parse_adr_file, parse_incident_file

logger = logging.getLogger(__name__)

class ASTWorker:
    """Worker responsible for parsing Python and JavaScript/TypeScript source code files."""
    def __init__(self, repo: GraphRepository):
        self.repo = repo

    def process_file(self, file_path: str, workspace_root: str) -> None:
        """Parses a single source code file and inserts definitions and containment edges."""
        # Convert path to relative representation from the workspace root
        rel_path = os.path.relpath(file_path, workspace_root).replace("\\", "/")
        
        # Determine file size
        try:
            size_bytes = os.path.getsize(file_path)
        except Exception:
            size_bytes = 0

        # Create basic file node
        ext = os.path.splitext(file_path)[1].lstrip('.').lower()
        file_node = FileEntity(
            id=rel_path,
            type=EntityType.FILE,
            path=rel_path,
            extension=ext,
            size_bytes=size_bytes,
            content_hash="",  # placeholder
            properties={"scanned_at": datetime.utcnow().isoformat()}
        )
        self.repo.add_node(file_node)

        # Parse AST definitions
        if ext == 'py':
            result = parse_py_file(file_path, workspace_root)
        elif ext in ('ts', 'tsx', 'js', 'jsx'):
            result = parse_ts_file(file_path, workspace_root)
        else:
            return

        # Commit extracted classes & functions
        for cls in result.get("classes", []):
            self.repo.add_node(cls)
            # Add containment link: File contains Class
            self.repo.add_edge(Edge(
                source_id=rel_path,
                target_id=cls.id,
                type=RelationshipType.CONTAINS,
                properties={}
            ))

        for func in result.get("functions", []):
            self.repo.add_node(func)
            # If function is not nested inside a class (top-level), link to File
            # Otherwise, class-function edge is already linked in the result edges
            has_parent_class = "::" in func.id.replace(f"{rel_path}::", "")
            if not has_parent_class:
                self.repo.add_edge(Edge(
                    source_id=rel_path,
                    target_id=func.id,
                    type=RelationshipType.CONTAINS,
                    properties={}
                ))

        # Commit AST relationship edges
        for edge in result.get("edges", []):
            # Resolve target path if it's relative
            if edge.type == RelationshipType.DEPENDS_ON:
                target_id = edge.target_id
                if target_id.startswith('.'):
                    dir_path = os.path.dirname(rel_path)
                    resolved_rel = os.path.normpath(os.path.join(dir_path, target_id)).replace("\\", "/")
                    
                    # Try matching extensions
                    matched_file = None
                    for possible_ext in ('', '.ts', '.tsx', '.js', '.jsx', '.py'):
                        candidate = resolved_rel + possible_ext
                        if os.path.exists(os.path.join(workspace_root, candidate)) and os.path.isfile(os.path.join(workspace_root, candidate)):
                            matched_file = candidate
                            break
                    
                    if matched_file:
                        edge.target_id = matched_file
                    else:
                        edge.target_id = resolved_rel

            # Ensure source and target nodes exist in the repository
            for node_id in (edge.source_id, edge.target_id):
                if not self.repo.get_node(node_id, Entity):
                    ext = os.path.splitext(node_id)[1].lstrip('.').lower()
                    placeholder_file = FileEntity(
                        id=node_id,
                        type=EntityType.FILE,
                        path=node_id,
                        extension=ext or "unknown",
                        size_bytes=0,
                        content_hash="",
                        properties={"placeholder": True, "created_at_ingest": datetime.utcnow().isoformat()}
                    )
                    self.repo.add_node(placeholder_file)

            self.repo.add_edge(edge)


class GitWorker:
    """Worker responsible for parsing VCS git history logs."""
    def __init__(self, repo: GraphRepository):
        self.repo = repo

    def process_history(self, workspace_root: str, max_commits: int = 100) -> None:
        """Parses git commits and creates Commit/Developer entities and MODIFIED/AUTHORED edges."""
        result = parse_git_log(workspace_root, max_commits=max_commits)
        
        # Commit developers
        for dev in result.get("developers", []):
            self.repo.add_node(dev)

        # Commit commits
        for commit in result.get("commits", []):
            self.repo.add_node(commit)

        # Commit git relationship edges
        for edge in result.get("edges", []):
            # Check target node (the file path) exists, or create placeholder
            target_id = edge.target_id
            if edge.type == RelationshipType.MODIFIED:
                node = self.repo.get_node(target_id, Entity)
                if not node:
                    # Create placeholder FileEntity
                    ext = os.path.splitext(target_id)[1].lstrip('.').lower()
                    placeholder_file = FileEntity(
                        id=target_id,
                        type=EntityType.FILE,
                        path=target_id,
                        extension=ext or "unknown",
                        size_bytes=0,
                        content_hash="",
                        properties={"placeholder": True}
                    )
                    self.repo.add_node(placeholder_file)
            self.repo.add_edge(edge)


class ADRWorker:
    """Worker responsible for parsing Markdown ADRs and Incident report logs."""
    def __init__(self, repo: GraphRepository):
        self.repo = repo

    def process_directory(self, docs_dir: str, workspace_root: str) -> None:
        """Scans docs folder and extracts ADR and Incident logs."""
        if not os.path.exists(docs_dir):
            return

        for root, _, files in os.walk(docs_dir):
            for file in files:
                if not file.endswith('.md'):
                    continue
                file_path = os.path.join(root, file)
                rel_path = os.path.relpath(file_path, workspace_root).replace("\\", "/")
                
                # Check path conventions to classify as ADR or Incident
                file_lower = file.lower()
                parent_dir = os.path.basename(root).lower()
                
                is_adr = "adr" in file_lower or "adr" in parent_dir or "architecture" in file_lower
                is_incident = "incident" in file_lower or "incident" in parent_dir or "postmortem" in file_lower
                
                if is_adr:
                    res = parse_adr_file(file_path, workspace_root)
                    doc_node = res.get("document")
                    if doc_node:
                        self.repo.add_node(doc_node)
                elif is_incident:
                    res = parse_incident_file(file_path, workspace_root)
                    doc_node = res.get("document")
                    evt_node = res.get("event")
                    if doc_node:
                        self.repo.add_node(doc_node)
                    if evt_node:
                        self.repo.add_node(evt_node)
                        # Link incident event to its documentation
                        self.repo.add_edge(Edge(
                            source_id=evt_node.id,
                            target_id=doc_node.id,
                            type=RelationshipType.ASSOCIATED_WITH,
                            properties={}
                        ))


class MemoryUpdaterWorker:
    """Worker responsible for maintaining specialized memory structures in the knowledge graph."""
    def __init__(self, repo: GraphRepository):
        self.repo = repo

    def update_memories(self) -> None:
        """Compiles structural, architectural, and operational memory summaries from fresh graph details."""
        # Query total node and edge details to create a standard global platform summary
        nodes = self.repo.search_nodes_by_property(limit=1000000)
        edges = self.repo.get_edges()

        # Build repository level node and contains links
        repo_name = "default_repo"
        repo_node = RepositoryEntity(
            id="repo::default",
            type=EntityType.REPOSITORY,
            name=repo_name,
            owner="organization",
            properties={
                "scanned_at": datetime.utcnow().isoformat(),
                "node_count": len(nodes),
                "edge_count": len(edges)
            }
        )
        self.repo.add_node(repo_node)

        # Link all source files as CONTAINS from repo
        for node in nodes:
            if node.type == EntityType.FILE:
                self.repo.add_edge(Edge(
                    source_id=repo_node.id,
                    target_id=node.id,
                    type=RelationshipType.CONTAINS,
                    properties={}
                ))


class PipelineCoordinator:
    """Coordinates the execution sequence of all pipeline workers."""
    def __init__(self, repo: GraphRepository):
        self.repo = repo
        self.ast_worker = ASTWorker(repo)
        self.git_worker = GitWorker(repo)
        self.adr_worker = ADRWorker(repo)
        self.memory_worker = MemoryUpdaterWorker(repo)

    def ingest_repository(self, workspace_root: str) -> Dict[str, Any]:
        """Runs the entire ingestion pipeline over a workspace path."""
        logger.info(f"Triggering ingestion pipeline for repository path: {workspace_root}")
        
        # Set workspace root in environment so downstream AST parsers use relative paths aligned with the root
        old_env_val = os.environ.get("PLATFORM_WORKSPACE_ROOT")
        os.environ["PLATFORM_WORKSPACE_ROOT"] = os.path.abspath(workspace_root)
        
        try:
            # Step 1: Scan and process git history
            self.git_worker.process_history(workspace_root)
            if hasattr(self.repo, "_conn"):
                self.repo._conn.commit()

            # Step 2: Scan and process AST node definitions
            exclude_dirs = {'.git', 'node_modules', 'venv', 'dist', '.pytest_cache', '__pycache__', 'frontend'}
            for root, dirs, files in os.walk(workspace_root):
                dirs[:] = [d for d in dirs if d not in exclude_dirs]
                for file in files:
                    ext = os.path.splitext(file)[1].lstrip('.').lower()
                    if ext in ('py', 'ts', 'tsx', 'js', 'jsx'):
                        file_path = os.path.join(root, file)
                        self.ast_worker.process_file(file_path, workspace_root)
            if hasattr(self.repo, "_conn"):
                self.repo._conn.commit()

            # Step 3: Scan and process docs (ADRs and Incident reports)
            docs_dir = os.path.join(workspace_root, 'docs')
            if os.path.exists(docs_dir):
                self.adr_worker.process_directory(docs_dir, workspace_root)
            if hasattr(self.repo, "_conn"):
                self.repo._conn.commit()

            # Step 4: Update high-level structural database memory nodes
            self.memory_worker.update_memories()
            if hasattr(self.repo, "_conn"):
                self.repo._conn.commit()

            # Step 5: Compute and save embeddings for all parsed nodes in node_embeddings table
            from backend.embeddings.embedding_service import EmbeddingService
            from backend.config.settings import settings
            
            target_types = {
                EntityType.FILE,
                EntityType.DOCUMENT,
                EntityType.ISSUE,
                EntityType.TIMELINE_EVENT,
                EntityType.CLASS_DEF,
                EntityType.FUNCTION_DEF
            }
            
            logger.info("Computing embeddings for newly ingested graph nodes...")
            all_nodes = self.repo.search_nodes_by_property(limit=100000)
            nodes_to_embed = [n for n in all_nodes if n.type in target_types]
            
            chunk_size = 32
            for i in range(0, len(nodes_to_embed), chunk_size):
                chunk = nodes_to_embed[i:i+chunk_size]
                texts = []
                for node in chunk:
                    props_desc = []
                    for k, v in node.properties.items():
                        if k not in ("embedding", "placeholder"):
                            props_desc.append(f"{k}: {v}")
                    props_str = ", ".join(props_desc)
                    node_type_val = node.type.value if hasattr(node.type, "value") else str(node.type)
                    texts.append(f"Entity ID: {node.id} | Type: {node_type_val} | Properties: [{props_str}]")
                
                try:
                    vectors = EmbeddingService.get_embeddings(texts)
                    for idx, node in enumerate(chunk):
                        self.repo.save_node_embedding(
                            entity_id=node.id,
                            model=settings.EMBEDDING_MODEL,
                            version=settings.EMBEDDING_VERSION,
                            vector=vectors[idx]
                        )
                    if hasattr(self.repo, "_conn"):
                        self.repo._conn.commit()
                except Exception as emb_err:
                    logger.warning(f"Failed to generate embedding for node chunk starting at index {i}: {emb_err}")

            # Compute summary stats
            nodes = self.repo.search_nodes_by_property(limit=1000000)
            edges = self.repo.get_edges()

            return {
                "status": "completed",
                "nodes_indexed": len(nodes),
                "edges_linked": len(edges),
                "timestamp": datetime.utcnow().isoformat()
            }
        finally:
            if old_env_val is not None:
                os.environ["PLATFORM_WORKSPACE_ROOT"] = old_env_val
            else:
                os.environ.pop("PLATFORM_WORKSPACE_ROOT", None)
