import pytest
from datetime import datetime, timedelta

from backend.config import settings
from backend.database.sqlite_repository import SQLiteSessionProvider
from backend.graph.ontology import (
    RepositoryEntity,
    FileEntity,
    CommitEntity,
    DeveloperEntity,
    IssueEntity,
    PullRequestEntity,
    DocumentEntity,
    TimelineEventEntity,
    Edge,
    EntityType,
    RelationshipType,
)
from backend.timeline.timeline_engine import TimelineEngine


@pytest.fixture
def provider():
    prov = SQLiteSessionProvider(settings.DATABASE_URL)
    yield prov
    if prov._keepalive_conn:
        prov._keepalive_conn.close()


def test_timeline_engine_get_timeline(provider):
    """
    Validates chronological event stream compilation, mapping, filters, ordering, and limits.
    """
    with provider.get_session() as session:
        repo = session.repository
        engine = TimelineEngine(repo)

        # 1. Add Commit
        commit = CommitEntity(
            id="commit::1",
            type=EntityType.COMMIT,
            sha="sha111",
            message="Initial feature implementation",
            author_name="Dev One",
            author_email="dev1@company.com",
            committed_at=datetime(2026, 6, 1, 12, 0, 0)
        )
        repo.add_node(commit)

        # 2. Add Merged Pull Request
        pr = PullRequestEntity(
            id="pr::1",
            type=EntityType.PULL_REQUEST,
            number=1,
            title="Feature merge request",
            body="Implements feature",
            state="merged",
            source_branch="feat",
            target_branch="main",
            merged_at=datetime(2026, 6, 2, 14, 0, 0)
        )
        repo.add_node(pr)

        # 3. Add Incident Issue (has incident keyword in title)
        incident = IssueEntity(
            id="issue::1",
            type=EntityType.ISSUE,
            number=101,
            title="Incident: CPU Spike on prod",
            body="High usage reported",
            state="closed",
            created_by="dev1",
            closed_at=datetime(2026, 6, 4, 18, 0, 0)
        )
        repo.add_node(incident)
        # Update incident node's created_at since default is utcnow()
        # In SQLite, we can override created_at when adding a node, but the model has a default.
        # Let's set it explicitly on the model.
        incident.created_at = datetime(2026, 6, 4, 15, 0, 0)
        repo.add_node(incident)

        # 4. Add ADR Document (has adr in path)
        adr = DocumentEntity(
            id="doc::adr-01",
            type=EntityType.DOCUMENT,
            title="ADR-01: Architecture Decision",
            path="docs/adr/001-architecture.md",
            content_hash="h1"
        )
        adr.created_at = datetime(2026, 6, 5, 9, 0, 0)
        repo.add_node(adr)

        # 5. Add Native Deployment Event (TimelineEventEntity)
        deploy = TimelineEventEntity(
            id="deploy::1",
            type=EntityType.TIMELINE_EVENT,
            event_type="deployment",
            description="Deployed v1.0.0 to prod",
            timestamp=datetime(2026, 6, 3, 10, 0, 0)
        )
        repo.add_node(deploy)

        # Commit transaction to ensure data is written
        session.commit()

    # Query timeline
    with provider.get_session() as session:
        repo = session.repository
        engine = TimelineEngine(repo)

        # Retrieve all events (ascending chronological order)
        events = engine.get_timeline(ascending=True)
        assert len(events) == 5

        # Check sorting (oldest first: Commit -> PR -> Deploy -> Incident -> ADR)
        assert events[0].event_type == "commit"
        assert events[0].timestamp == datetime(2026, 6, 1, 12, 0, 0)

        assert events[1].event_type == "pr_merged"
        assert events[1].timestamp == datetime(2026, 6, 2, 14, 0, 0)

        assert events[2].event_type == "deployment"
        assert events[2].timestamp == datetime(2026, 6, 3, 10, 0, 0)

        assert events[3].event_type == "incident"
        assert events[3].timestamp == datetime(2026, 6, 4, 15, 0, 0)

        assert events[4].event_type == "adr"
        assert events[4].timestamp == datetime(2026, 6, 5, 9, 0, 0)

        # Test limit and descending order
        events_desc = engine.get_timeline(limit=2, ascending=False)
        assert len(events_desc) == 2
        assert events_desc[0].event_type == "adr"
        assert events_desc[1].event_type == "incident"

        # Test event_types filtering
        commits_only = engine.get_timeline(event_types=["commit"])
        assert len(commits_only) == 1
        assert commits_only[0].event_type == "commit"

        incidents_and_adrs = engine.get_timeline(event_types=["incident", "adr"])
        assert len(incidents_and_adrs) == 2

        # Test time range filtering
        range_events = engine.get_timeline(
            start_time=datetime(2026, 6, 2, 0, 0, 0),
            end_time=datetime(2026, 6, 4, 12, 0, 0)
        )
        # Should contain PR (June 2) and Deploy (June 3), but not Incident (June 4 15:00)
        assert len(range_events) == 2
        types = [e.event_type for e in range_events]
        assert "pr_merged" in types
        assert "deployment" in types


def test_timeline_for_file(provider):
    """
    Validates reconstruction of file history: commits modifying it, PRs modifying it,
    incidents referencing it, ADRs linked to it.
    """
    with provider.get_session() as session:
        repo = session.repository
        
        # Add a file
        file_node = FileEntity(
            id="file::src/main.py",
            type=EntityType.FILE,
            path="src/main.py",
            extension="py",
            size_bytes=1024,
            content_hash="hhash"
        )
        repo.add_node(file_node)

        # Add commit modifying the file
        commit = CommitEntity(
            id="commit::1",
            type=EntityType.COMMIT,
            sha="sha111",
            message="Change main function",
            author_name="Dev",
            author_email="dev@company.com",
            committed_at=datetime(2026, 6, 1, 12, 0, 0)
        )
        repo.add_node(commit)
        repo.add_edge(Edge(source_id="commit::1", target_id="file::src/main.py", type=RelationshipType.MODIFIED))

        # Add PR modifying the file
        pr = PullRequestEntity(
            id="pr::1",
            type=EntityType.PULL_REQUEST,
            number=1,
            title="Update main.py config",
            body="desc",
            state="merged",
            source_branch="feat",
            target_branch="main",
            merged_at=datetime(2026, 6, 2, 12, 0, 0)
        )
        repo.add_node(pr)
        repo.add_edge(Edge(source_id="pr::1", target_id="file::src/main.py", type=RelationshipType.MODIFIED))

        # Add ADR linked to the file
        adr = DocumentEntity(
            id="doc::adr-02",
            type=EntityType.DOCUMENT,
            title="ADR-02: Use new configuration layout",
            path="docs/adr/002-config.md",
            content_hash="hhash2"
        )
        adr.created_at = datetime(2026, 6, 3, 9, 0, 0)
        repo.add_node(adr)
        repo.add_edge(Edge(source_id="file::src/main.py", target_id="doc::adr-02", type=RelationshipType.ASSOCIATED_WITH))

        # Add Incident referenced by the PR
        incident = IssueEntity(
            id="issue::bug-99",
            type=EntityType.ISSUE,
            number=99,
            title="Incident: main.py syntax crash",
            body="crash trace",
            state="closed",
            created_by="dev"
        )
        incident.created_at = datetime(2026, 6, 4, 10, 0, 0)
        repo.add_node(incident)
        repo.add_edge(Edge(source_id="pr::1", target_id="issue::bug-99", type=RelationshipType.REFERENCES))

        session.commit()

    with provider.get_session() as session:
        repo = session.repository
        engine = TimelineEngine(repo)

        # Get history for the file
        file_events = engine.get_timeline_for_file("file::src/main.py")
        
        # Should retrieve: Commit (1 hop), PR (1 hop), ADR (1 hop), Incident (2 hops: file <-- pr --> incident)
        assert len(file_events) == 4
        
        event_types = [e.event_type for e in file_events]
        assert "commit" in event_types
        assert "pr_merged" in event_types
        assert "adr" in event_types
        assert "incident" in event_types


def test_timeline_for_developer(provider):
    """
    Validates reconstruction of developer history based on both graph connections
    and property matching (author name/email).
    """
    with provider.get_session() as session:
        repo = session.repository

        # Add developer
        dev = DeveloperEntity(
            id="developer::dev1",
            type=EntityType.DEVELOPER,
            username="dev1",
            email="dev1@company.com",
            name="Developer One"
        )
        repo.add_node(dev)

        # Add commit matching by email (no explicit graph edge)
        commit = CommitEntity(
            id="commit::1",
            type=EntityType.COMMIT,
            sha="sha111",
            message="Some work",
            author_name="Dev",
            author_email="dev1@company.com",
            committed_at=datetime(2026, 6, 1, 12, 0, 0)
        )
        repo.add_node(commit)

        # Add PR connected via AUTHORED edge
        pr = PullRequestEntity(
            id="pr::2",
            type=EntityType.PULL_REQUEST,
            number=2,
            title="PR two",
            state="merged",
            source_branch="b2",
            target_branch="main",
            merged_at=datetime(2026, 6, 2, 12, 0, 0)
        )
        repo.add_node(pr)
        repo.add_edge(Edge(source_id="developer::dev1", target_id="pr::2", type=RelationshipType.AUTHORED))

        # Add Issue matching by created_by
        incident = IssueEntity(
            id="issue::bug-3",
            type=EntityType.ISSUE,
            number=3,
            title="Incident: bug report",
            state="open",
            created_by="dev1"
        )
        incident.created_at = datetime(2026, 6, 3, 12, 0, 0)
        repo.add_node(incident)

        session.commit()

    with provider.get_session() as session:
        repo = session.repository
        engine = TimelineEngine(repo)

        dev_events = engine.get_timeline_for_developer("developer::dev1")
        assert len(dev_events) == 3
        
        event_types = [e.event_type for e in dev_events]
        assert "commit" in event_types
        assert "pr_merged" in event_types
        assert "incident" in event_types


def test_timeline_for_service(provider):
    """
    Validates reconstruction of service history via repository nodes and explicit properties.
    """
    with provider.get_session() as session:
        repo = session.repository

        # Add repository representing the service
        repo_node = RepositoryEntity(
            id="repo::payments-service",
            type=EntityType.REPOSITORY,
            name="payments-service",
            owner="company"
        )
        repo.add_node(repo_node)

        # Add commit inside repository (graph-connected)
        commit = CommitEntity(
            id="commit::pay-1",
            type=EntityType.COMMIT,
            sha="paysha1",
            message="Upgrade payment processing",
            author_name="Dev",
            author_email="dev@company.com",
            committed_at=datetime(2026, 6, 1, 10, 0, 0)
        )
        repo.add_node(commit)
        repo.add_edge(Edge(source_id="repo::payments-service", target_id="commit::pay-1", type=RelationshipType.CONTAINS))

        # Add deployment explicitly tagged with service name (not connected directly to repo in graph)
        deploy = TimelineEventEntity(
            id="deploy::pay-1",
            type=EntityType.TIMELINE_EVENT,
            event_type="deployment",
            description="Deployed payments-service to staging",
            timestamp=datetime(2026, 6, 1, 11, 0, 0),
            properties={"service": "payments-service"}
        )
        repo.add_node(deploy)

        # Add incident tagged with service_name in nested properties
        incident = IssueEntity(
            id="issue::pay-err",
            type=EntityType.ISSUE,
            number=404,
            title="Incident: Payment webhook failures",
            state="open",
            created_by="system",
            properties={"service_name": "payments-service"}
        )
        incident.created_at = datetime(2026, 6, 2, 10, 0, 0)
        repo.add_node(incident)

        session.commit()

    with provider.get_session() as session:
        repo = session.repository
        engine = TimelineEngine(repo)

        service_events = engine.get_timeline_for_service("payments-service")
        assert len(service_events) == 3
        
        types = [e.event_type for e in service_events]
        assert "commit" in types
        assert "deployment" in types
        assert "incident" in types
