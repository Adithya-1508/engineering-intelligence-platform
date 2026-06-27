import pytest
from datetime import datetime
from backend.config import settings
from backend.database.sqlite_repository import SQLiteSessionProvider
from backend.graph.ontology import (
    RepositoryEntity,
    FileEntity,
    CommitEntity,
    DeveloperEntity,
    IssueEntity,
    PullRequestEntity,
    ClassEntity,
    FunctionEntity,
    DocumentEntity,
    TimelineEventEntity,
    Edge,
    EntityType,
    RelationshipType,
    Entity
)
from backend.graph.graph_queries import (
    find_path,
    find_blast_radius,
    find_associated_adr_and_incidents
)

@pytest.fixture
def provider():
    # settings.DATABASE_URL will be 'sqlite:///:memory:' due to conftest.py configuration
    prov = SQLiteSessionProvider(settings.DATABASE_URL)
    yield prov
    if prov._keepalive_conn:
        prov._keepalive_conn.close()

def test_sqlite_repository_crud(provider):
    """
    Validates all CRUD operations (create, read, update, delete) for nodes and edges
    on SQLiteGraphRepository, including property searches and neighbor lookups.
    """
    with provider.get_session() as session:
        repo = session.repository
        
        # 1. Add Repository Node
        repo_node = RepositoryEntity(
            id="repo::test",
            type=EntityType.REPOSITORY,
            name="test-repo",
            owner="test-owner",
            properties={"stars": 42}
        )
        repo.add_node(repo_node)
        
        # Add File Node
        file_node = FileEntity(
            id="file::test",
            type=EntityType.FILE,
            path="src/test.py",
            extension="py",
            size_bytes=2048,
            content_hash="hash123",
            properties={"lines": 100}
        )
        repo.add_node(file_node)
        
        # 2. Get Node (verify specialization casting works)
        retrieved_repo = repo.get_node("repo::test", RepositoryEntity)
        assert retrieved_repo is not None
        assert retrieved_repo.name == "test-repo"
        assert retrieved_repo.owner == "test-owner"
        assert retrieved_repo.properties["stars"] == 42
        
        retrieved_file = repo.get_node("file::test", FileEntity)
        assert retrieved_file is not None
        assert retrieved_file.path == "src/test.py"
        assert retrieved_file.size_bytes == 2048
        
        # Get Node as generic Entity (should still resolve to correct subclass under the hood)
        retrieved_generic = repo.get_node("file::test", Entity)
        assert retrieved_generic is not None
        assert isinstance(retrieved_generic, FileEntity)
        assert retrieved_generic.path == "src/test.py"
        
        # 3. Update Node properties & root keys
        repo.update_node("repo::test", {"name": "updated-repo", "stars": 100, "custom_field": "val"})
        updated_repo = repo.get_node("repo::test", RepositoryEntity)
        assert updated_repo.name == "updated-repo"
        assert updated_repo.properties["stars"] == 100
        assert updated_repo.properties["custom_field"] == "val"
        
        # 4. Add Edge
        edge = Edge(
            source_id="repo::test",
            target_id="file::test",
            type=RelationshipType.CONTAINS,
            properties={"git_tracked": True}
        )
        repo.add_edge(edge)
        
        # 5. Get Edges
        edges = repo.get_edges(source_id="repo::test")
        assert len(edges) == 1
        assert edges[0].source_id == "repo::test"
        assert edges[0].target_id == "file::test"
        assert edges[0].type == RelationshipType.CONTAINS
        assert edges[0].properties["git_tracked"] is True
        
        # 6. Find Neighbors
        neighbors = repo.find_neighbors("repo::test", rel_type=RelationshipType.CONTAINS, direction="outgoing")
        assert len(neighbors) == 1
        assert neighbors[0].id == "file::test"
        assert isinstance(neighbors[0], FileEntity)
        
        # 7. Search nodes by property (Exact match)
        searched = repo.search_nodes_by_property(entity_type=EntityType.FILE, filters={"extension": "py"})
        assert len(searched) == 1
        assert searched[0].id == "file::test"
        
        # Search nodes by property (Glob matching)
        searched_glob = repo.search_nodes_by_property(filters={"path": "src/*"})
        assert len(searched_glob) == 1
        assert searched_glob[0].id == "file::test"
        
        # 8. Delete Edge
        repo.delete_edge("repo::test", "file::test", RelationshipType.CONTAINS)
        edges = repo.get_edges(source_id="repo::test")
        assert len(edges) == 0
        
        # 9. Delete Node
        repo.delete_node("file::test")
        assert repo.get_node("file::test", FileEntity) is None

def test_sqlite_transaction_rollback_and_commit(provider):
    """
    Validates transactional consistency (commit/rollback) inside GraphSession.
    """
    # Verify rollback discards modifications
    with provider.get_session() as session:
        repo = session.repository
        repo_node = RepositoryEntity(
            id="repo::rollback",
            type=EntityType.REPOSITORY,
            name="rollback-repo",
            owner="owner",
            properties={}
        )
        repo.add_node(repo_node)
        assert repo.get_node("repo::rollback", RepositoryEntity) is not None
        
        session.rollback()
        
    with provider.get_session() as session:
        assert session.repository.get_node("repo::rollback", RepositoryEntity) is None

    # Verify commit persists modifications
    with provider.get_session() as session:
        repo = session.repository
        repo_node = RepositoryEntity(
            id="repo::commit",
            type=EntityType.REPOSITORY,
            name="commit-repo",
            owner="owner",
            properties={}
        )
        repo.add_node(repo_node)
        session.commit()
        
    with provider.get_session() as session:
        assert session.repository.get_node("repo::commit", RepositoryEntity) is not None

def test_cascade_delete(provider):
    """
    Verifies cascade deletions of incoming/outgoing edges when a node is deleted.
    """
    with provider.get_session() as session:
        repo = session.repository
        
        r = RepositoryEntity(id="r", type=EntityType.REPOSITORY, name="r", owner="o")
        f1 = FileEntity(id="f1", type=EntityType.FILE, path="p1.py", extension="py", size_bytes=10, content_hash="h1")
        f2 = FileEntity(id="f2", type=EntityType.FILE, path="p2.py", extension="py", size_bytes=20, content_hash="h2")
        
        repo.add_node(r)
        repo.add_node(f1)
        repo.add_node(f2)
        
        # Add edges:
        # r --CONTAINS--> f1
        # r --CONTAINS--> f2
        # f1 --DEPENDS_ON--> f2
        repo.add_edge(Edge(source_id="r", target_id="f1", type=RelationshipType.CONTAINS))
        repo.add_edge(Edge(source_id="r", target_id="f2", type=RelationshipType.CONTAINS))
        repo.add_edge(Edge(source_id="f1", target_id="f2", type=RelationshipType.DEPENDS_ON))
        
        # Verify edge counts before delete
        assert len(repo.get_edges(source_id="r")) == 2
        assert len(repo.get_edges(source_id="f1")) == 1
        
        # Delete f1 node
        repo.delete_node("f1")
        
        # Assert node itself is gone
        assert repo.get_node("f1", FileEntity) is None
        
        # Assert outgoing and incoming edges linked to f1 are gone
        r_edges = repo.get_edges(source_id="r")
        assert len(r_edges) == 1
        assert r_edges[0].target_id == "f2"
        
        assert len(repo.get_edges(source_id="f1")) == 0

def test_recursive_cte_pathfinding(provider):
    """
    Validates the reachability pathfinder with a recursive CTE, cycle prevention,
    and disconnected paths.
    """
    with provider.get_session() as session:
        repo = session.repository
        
        # Create path A -> B -> C -> D, and disconnected X -> Y
        for name in ["A", "B", "C", "D", "X", "Y"]:
            node = FileEntity(id=name, type=EntityType.FILE, path=f"{name}.py", extension="py", size_bytes=10, content_hash=name)
            repo.add_node(node)
            
        repo.add_edge(Edge(source_id="A", target_id="B", type=RelationshipType.DEPENDS_ON))
        repo.add_edge(Edge(source_id="B", target_id="C", type=RelationshipType.DEPENDS_ON))
        repo.add_edge(Edge(source_id="C", target_id="D", type=RelationshipType.DEPENDS_ON))
        repo.add_edge(Edge(source_id="X", target_id="Y", type=RelationshipType.DEPENDS_ON))
        
        # Short path
        assert find_path(repo, "A", "B") == ["A", "B"]
        
        # Multi-hop path
        assert find_path(repo, "A", "D") == ["A", "B", "C", "D"]
        
        # Unreachable path
        assert find_path(repo, "A", "X") == []
        
        # Self-reachability
        assert find_path(repo, "A", "A") == ["A"]
        
        # Cycle handling (A -> B -> C -> A)
        repo.add_edge(Edge(source_id="C", target_id="A", type=RelationshipType.DEPENDS_ON))
        assert find_path(repo, "A", "D") == ["A", "B", "C", "D"]

def test_blast_radius(provider):
    """
    Validates blast radius impact checker for recursive dependencies (DEPENDS_ON / CONTAINS).
    """
    with provider.get_session() as session:
        repo = session.repository
        
        # Tree:
        # A depends on B, B depends on C, C depends on D
        # A contains A_func
        # X is independent
        nodes = {
            "A": FileEntity(id="A", type=EntityType.FILE, path="A.py", extension="py", size_bytes=10, content_hash="A"),
            "B": FileEntity(id="B", type=EntityType.FILE, path="B.py", extension="py", size_bytes=10, content_hash="B"),
            "C": FileEntity(id="C", type=EntityType.FILE, path="C.py", extension="py", size_bytes=10, content_hash="C"),
            "D": FileEntity(id="D", type=EntityType.FILE, path="D.py", extension="py", size_bytes=10, content_hash="D"),
            "A_func": FunctionEntity(id="A_func", type=EntityType.FUNCTION_DEF, name="af", signature="def af()", start_line=1, end_line=5, file_path="A.py"),
            "X": FileEntity(id="X", type=EntityType.FILE, path="X.py", extension="py", size_bytes=10, content_hash="X")
        }
        for n in nodes.values():
            repo.add_node(n)
            
        repo.add_edge(Edge(source_id="A", target_id="B", type=RelationshipType.DEPENDS_ON))
        repo.add_edge(Edge(source_id="B", target_id="C", type=RelationshipType.DEPENDS_ON))
        repo.add_edge(Edge(source_id="C", target_id="D", type=RelationshipType.DEPENDS_ON))
        repo.add_edge(Edge(source_id="A", target_id="A_func", type=RelationshipType.CONTAINS))
        
        # Blast radius from A should find descendants: B, C, D, A_func
        blast_a = find_blast_radius(repo, "A")
        blast_ids = {n.id for n in blast_a}
        assert blast_ids == {"B", "C", "D", "A_func"}
        
        # Blast radius from B should find: C, D
        blast_b = find_blast_radius(repo, "B")
        assert {n.id for n in blast_b} == {"C", "D"}
        
        # Blast radius from D should be empty
        assert len(find_blast_radius(repo, "D")) == 0

def test_entity_incident_adr_tracker(provider):
    """
    Validates multi-hop entity tracking of ADR documents and Incident reports.
    """
    with provider.get_session() as session:
        repo = session.repository
        
        # Setup graph links:
        # my_func is in my_class
        # my_class is in my_file.py
        # my_file.py is associated with ADR-002
        # my_file.py was modified in PR-1
        # PR-1 references Incident-10 (Issue)
        
        my_func = FunctionEntity(id="my_func", type=EntityType.FUNCTION_DEF, name="my_func", signature="def my_func()", start_line=10, end_line=20, file_path="my_file.py")
        my_class = ClassEntity(id="my_class", type=EntityType.CLASS_DEF, name="MyClass", start_line=1, end_line=30, file_path="my_file.py")
        my_file = FileEntity(id="my_file.py", type=EntityType.FILE, path="my_file.py", extension="py", size_bytes=1000, content_hash="hash")
        
        adr_doc = DocumentEntity(id="doc::adr-002", type=EntityType.DOCUMENT, title="ADR-002: Use PostgreSQL", path="docs/adr/002-postgres.md", content_hash="h1")
        pr = PullRequestEntity(id="pr::1", type=EntityType.PULL_REQUEST, number=1, title="fix bug", state="merged", source_branch="b1", target_branch="main")
        incident_issue = IssueEntity(id="issue::outage-10", type=EntityType.ISSUE, number=10, title="Incident-10: DB Outage during indexing", state="closed", created_by="developer::dev1")
        
        for n in [my_func, my_class, my_file, adr_doc, pr, incident_issue]:
            repo.add_node(n)
            
        repo.add_edge(Edge(source_id="my_class", target_id="my_func", type=RelationshipType.CONTAINS))
        repo.add_edge(Edge(source_id="my_file.py", target_id="my_class", type=RelationshipType.CONTAINS))
        repo.add_edge(Edge(source_id="my_file.py", target_id="doc::adr-002", type=RelationshipType.ASSOCIATED_WITH))
        repo.add_edge(Edge(source_id="pr::1", target_id="my_file.py", type=RelationshipType.MODIFIED))
        repo.add_edge(Edge(source_id="pr::1", target_id="issue::outage-10", type=RelationshipType.REFERENCES))
        
        # Track ADRs and incidents starting from my_func
        tracker_results = find_associated_adr_and_incidents(repo, "my_func")
        
        adrs = tracker_results["adrs"]
        incidents = tracker_results["incidents"]
        
        assert len(adrs) == 1
        assert adrs[0].id == "doc::adr-002"
        assert isinstance(adrs[0], DocumentEntity)
        
        assert len(incidents) == 1
        assert incidents[0].id == "issue::outage-10"
        assert isinstance(incidents[0], IssueEntity)
