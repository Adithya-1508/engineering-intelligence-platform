import pytest
from datetime import datetime, timezone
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
from backend.memory import (
    StructuralMemory,
    ArchitectureMemory,
    OperationalMemory,
    FailureMemory,
    HumanMemory
)

@pytest.fixture
def provider():
    # Use SQLite memory database for tests
    prov = SQLiteSessionProvider("sqlite:///:memory:")
    yield prov
    if prov._keepalive_conn:
        prov._keepalive_conn.close()

def test_structural_memory(provider):
    """
    Verifies StructuralMemory AST indexing, dependency retrieval, and blast radius calculation.
    """
    with provider.get_session() as session:
        repo = session.repository
        struct_mem = StructuralMemory(repo)

        # 1. Prepare dummy AST elements
        file_ent = FileEntity(
            id="src/utils.py",
            type=EntityType.FILE,
            path="src/utils.py",
            extension="py",
            size_bytes=1024,
            content_hash="abc123hash"
        )
        
        class_ent = ClassEntity(
            id="src/utils.py::CacheManager",
            type=EntityType.CLASS_DEF,
            name="CacheManager",
            start_line=10,
            end_line=50,
            file_path="src/utils.py"
        )
        
        func_ent_1 = FunctionEntity(
            id="src/utils.py::CacheManager::get_val",
            type=EntityType.FUNCTION_DEF,
            name="get_val",
            signature="def get_val(key)",
            start_line=15,
            end_line=25,
            file_path="src/utils.py"
        )

        func_ent_2 = FunctionEntity(
            id="src/utils.py::format_date",
            type=EntityType.FUNCTION_DEF,
            name="format_date",
            signature="def format_date(dt)",
            start_line=55,
            end_line=60,
            file_path="src/utils.py"
        )

        # Parser returns containment from CacheManager to get_val
        contains_edge = Edge(
            source_id="src/utils.py::CacheManager",
            target_id="src/utils.py::CacheManager::get_val",
            type=RelationshipType.CONTAINS
        )

        parser_result = {
            "classes": [class_ent],
            "functions": [func_ent_1, func_ent_2],
            "imports": ["os", "sys", "src/config.py"],
            "edges": [contains_edge]
        }

        # 2. Index AST
        struct_mem.index_ast_result(file_ent, parser_result)

        # Verify File node is present
        assert repo.get_node("src/utils.py", FileEntity) is not None

        # Verify Class and Function nodes are present
        assert repo.get_node("src/utils.py::CacheManager", ClassEntity) is not None
        assert repo.get_node("src/utils.py::CacheManager::get_val", FunctionEntity) is not None
        assert repo.get_node("src/utils.py::format_date", FunctionEntity) is not None

        # Verify import placeholders exist
        assert repo.get_node("os", Entity) is not None
        assert repo.get_node("src/config.py", Entity) is not None

        # Verify direct dependencies (DEPENDS_ON edges from file)
        deps = struct_mem.fetch_dependencies("src/utils.py")
        dep_ids = {d.id for d in deps}
        assert "os" in dep_ids
        assert "sys" in dep_ids
        assert "src/config.py" in dep_ids

        # Verify containment edges
        # File contains Class
        contains_edges = repo.get_edges(source_id="src/utils.py", rel_type=RelationshipType.CONTAINS)
        targets = {e.target_id for e in contains_edges}
        assert "src/utils.py::CacheManager" in targets
        # format_date is top-level function, should be contained in File
        assert "src/utils.py::format_date" in targets
        # get_val is inside class, should NOT be directly in File containment list (it's in class containment list)
        assert "src/utils.py::CacheManager::get_val" not in targets

        # 3. Test blast radius
        # Let's add a chain of dependencies: fileA depends on fileB, fileB depends on fileC
        file_a = FileEntity(id="fileA", type=EntityType.FILE, path="fileA.py", extension="py", size_bytes=5, content_hash="a")
        file_b = FileEntity(id="fileB", type=EntityType.FILE, path="fileB.py", extension="py", size_bytes=5, content_hash="b")
        file_c = FileEntity(id="fileC", type=EntityType.FILE, path="fileC.py", extension="py", size_bytes=5, content_hash="c")
        
        repo.add_node(file_a)
        repo.add_node(file_b)
        repo.add_node(file_c)

        repo.add_edge(Edge(source_id="fileA", target_id="fileB", type=RelationshipType.DEPENDS_ON))
        repo.add_edge(Edge(source_id="fileB", target_id="fileC", type=RelationshipType.DEPENDS_ON))

        # Blast radius from fileA should find fileB and fileC
        blast = struct_mem.fetch_blast_radius("fileA")
        blast_ids = {b.id for b in blast}
        assert "fileB" in blast_ids
        assert "fileC" in blast_ids

def test_architecture_memory(provider):
    """
    Verifies ArchitectureMemory ingests ADRs and links them correctly to file nodes.
    """
    with provider.get_session() as session:
        repo = session.repository
        arch_mem = ArchitectureMemory(repo)

        # 1. Ingest ADR
        adr_doc = DocumentEntity(
            id="docs/adr/001-use-sqlite.md",
            type=EntityType.DOCUMENT,
            title="ADR-001: Use SQLite for Development Database",
            path="docs/adr/001-use-sqlite.md",
            content_hash="hash123",
            mime_type="text/markdown",
            properties={
                "document_type": "adr",
                "status": "accepted",
                "context": "Need lightweight db",
                "decision": "Use SQLite",
                "consequences": "Zero config"
            }
        )

        arch_mem.ingest_adr(adr_doc, linked_files=["src/db.py", "backend/config.py"])

        # 2. Retrieve ADR for specific file
        adrs = arch_mem.retrieve_adrs_for_file("src/db.py")
        assert len(adrs) == 1
        assert adrs[0].id == "docs/adr/001-use-sqlite.md"
        assert adrs[0].title == "ADR-001: Use SQLite for Development Database"
        assert adrs[0].properties["status"] == "accepted"

        # Verify another linked file works
        adrs_config = arch_mem.retrieve_adrs_for_file("backend/config.py")
        assert len(adrs_config) == 1
        assert adrs_config[0].id == "docs/adr/001-use-sqlite.md"

        # Check random file returns empty list
        assert len(arch_mem.retrieve_adrs_for_file("random_file.py")) == 0

def test_operational_memory(provider):
    """
    Verifies OperationalMemory records and retrieves active deployments and configs.
    """
    with provider.get_session() as session:
        repo = session.repository
        op_mem = OperationalMemory(repo)

        # 1. Record Deployments
        t1 = datetime(2026, 6, 26, 12, 0, 0, tzinfo=timezone.utc)
        op_mem.record_deployment(
            service_name="api-gateway",
            environment="production",
            version="1.0.0",
            status="active",
            config_data={"max_connections": 1000},
            timestamp=t1
        )

        t2 = datetime(2026, 6, 26, 12, 30, 0, tzinfo=timezone.utc)
        op_mem.record_deployment(
            service_name="api-gateway",
            environment="staging",
            version="1.1.0-rc1",
            status="active",
            config_data={"max_connections": 200},
            timestamp=t2
        )

        # Record inactive/previous deployment
        op_mem.record_deployment(
            service_name="api-gateway",
            environment="production",
            version="0.9.9",
            status="inactive",
            timestamp=t1
        )

        # 2. Retrieve active deployments
        active = op_mem.retrieve_active_deployments("api-gateway")
        assert len(active) == 2
        active_versions = {a.properties["version"] for a in active}
        assert "1.0.0" in active_versions
        assert "1.1.0-rc1" in active_versions
        assert "0.9.9" not in active_versions

        # 3. Record & Retrieve Config
        op_mem.record_config("api-gateway", {"port": 8080, "timeout": 30})
        cfg = op_mem.retrieve_config("api-gateway")
        assert cfg is not None
        assert cfg.properties["config_data"]["port"] == 8080
        assert cfg.properties["config_data"]["timeout"] == 30

def test_failure_memory(provider):
    """
    Verifies FailureMemory ingests incident postmortems, links them to code nodes,
    and supports keyword-based similarity search.
    """
    with provider.get_session() as session:
        repo = session.repository
        fail_mem = FailureMemory(repo)

        # 1. Ingest incident
        inc_doc = DocumentEntity(
            id="docs/incidents/inc-01.md",
            type=EntityType.DOCUMENT,
            title="Incident: Redis connection leak",
            path="docs/incidents/inc-01.md",
            content_hash="dochash",
            properties={
                "document_type": "incident",
                "root_cause": "Unclosed client sessions in Redis client",
                "mitigated_by": "Add context manager for Redis client pool"
            }
        )

        inc_event = TimelineEventEntity(
            id="incident::inc-01",
            type=EntityType.TIMELINE_EVENT,
            event_type="incident",
            description="Production system experienced out-of-memory errors due to Redis client leaks",
            timestamp=datetime(2026, 6, 26, 10, 0, 0),
            properties={
                "root_cause": "Unclosed client sessions in Redis client",
                "mitigated_by": "Add context manager for Redis client pool"
            }
        )

        fail_mem.ingest_incident(inc_doc, inc_event, linked_code_nodes=["src/cache.py", "src/client.py"])

        # 2. Retrieve incident for code node
        linked_incidents = fail_mem.retrieve_incidents_for_code("src/cache.py")
        assert len(linked_incidents) == 2  # document and event
        ids = {i.id for i in linked_incidents}
        assert "docs/incidents/inc-01.md" in ids
        assert "incident::inc-01" in ids

        # 3. Retrieve similar incidents by keywords
        similar = fail_mem.retrieve_similar_incidents(["Redis", "connection"])
        assert len(similar) > 0
        similar_ids = {s.id for s in similar}
        assert "docs/incidents/inc-01.md" in similar_ids

        # Search by unrelated keyword
        no_matches = fail_mem.retrieve_similar_incidents(["PostgreSQL", "deadlock"])
        assert len(no_matches) == 0

def test_human_memory(provider):
    """
    Verifies HumanMemory records developers, PRs, review comments, code ownership,
    and supports ownership and review history queries.
    """
    with provider.get_session() as session:
        repo = session.repository
        human_mem = HumanMemory(repo)

        # 1. Setup Developer and PR
        dev = DeveloperEntity(
            id="developer::octocat",
            type=EntityType.DEVELOPER,
            username="octocat",
            email="octocat@github.com",
            name="The Octo Cat"
        )
        pr = PullRequestEntity(
            id="pr::42",
            type=EntityType.PULL_REQUEST,
            number=42,
            title="feat: add cache pool optimization",
            state="merged",
            source_branch="cache-pool",
            target_branch="main"
        )
        human_mem.record_developer(dev)
        human_mem.record_pull_request(pr)

        # 2. Record ownership
        human_mem.record_ownership("developer::octocat", "src/cache.py", ownership_level="primary")

        # Query ownership
        owners = human_mem.query_ownership("src/cache.py")
        assert len(owners) == 1
        assert owners[0]["developer"].username == "octocat"
        assert owners[0]["ownership_level"] == "primary"

        # 3. Record review comment
        comment_node = human_mem.record_review_comment(
            comment_id="comment::101",
            pr_number=42,
            developer_id="developer::octocat",
            code_node_id="src/cache.py",
            comment_text="Consider increasing default pool size."
        )

        assert comment_node is not None

        # Query review history
        history = human_mem.query_review_history("src/cache.py")
        assert len(history) == 1
        assert history[0]["comment_id"] == "comment::101"
        assert history[0]["comment_text"] == "Consider increasing default pool size."
        assert history[0]["developer"].username == "octocat"
        assert history[0]["pull_request"].title == "feat: add cache pool optimization"
