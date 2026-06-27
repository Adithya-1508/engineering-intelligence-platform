import os
from pathlib import Path
from datetime import datetime
import pytest

from backend.parsers.python_ast import parse_file as parse_python_file, parse_code as parse_python_code
from backend.parsers.ts_ast import parse_ts_file, parse_ts_code
from backend.parsers.git_parser import parse_git_log, parse_log_output
from backend.parsers.markdown_parser import (
    parse_adr_file,
    parse_adr,
    parse_incident_file,
    parse_incident
)
from backend.graph.ontology import EntityType, RelationshipType

# Paths to mock data
MOCK_DATA_DIR = Path(__file__).parent / "mock_data"
MOCK_PYTHON_PATH = MOCK_DATA_DIR / "mock_python.py"
MOCK_TS_PATH = MOCK_DATA_DIR / "mock_typescript.ts"
MOCK_ADR_PATH = MOCK_DATA_DIR / "mock_adr.md"
MOCK_INCIDENT_PATH = MOCK_DATA_DIR / "mock_incident.md"


def test_python_ast_parser():
    """
    Verifies that the Python AST parser correctly extracts classes, functions,
    signatures, docstrings, imports, and CONTAINS relationships.
    """
    assert MOCK_PYTHON_PATH.exists(), "Mock Python file does not exist"
    
    result = parse_python_file(str(MOCK_PYTHON_PATH))
    
    # 1. Verify classes
    assert len(result["classes"]) == 1
    cls = result["classes"][0]
    assert cls.name == "DatabaseManager"
    assert cls.type == EntityType.CLASS_DEF
    assert "DatabaseManager" in cls.id
    assert "Main database management class" in cls.properties["docstring"]
    assert cls.start_line == 5
    assert cls.end_line >= 18
    
    # 2. Verify functions (methods & functions)
    func_names = [f.name for f in result["functions"]]
    assert "__init__" in func_names
    assert "execute_query" in func_names
    assert "calculate_metrics" in func_names
    assert "compute_internal" in func_names  # Nested function
    
    # Verify signature
    exec_query_fn = next(f for f in result["functions"] if f.name == "execute_query")
    assert "async def execute_query" in exec_query_fn.signature
    assert "retries: int=3" in exec_query_fn.signature
    assert "query: str" in exec_query_fn.signature
    assert "Executes a database query asynchronously" in exec_query_fn.properties["docstring"]
    
    # 3. Verify imports
    assert "os" in result["imports"]
    assert "datetime.datetime" in result["imports"]
    assert "datetime.timezone" in result["imports"]
    assert "typing.Optional" in result["imports"]
    assert "typing.List" in result["imports"]
    
    # 4. Verify edges
    contains_edges = [edge for edge in result["edges"] if edge.type == RelationshipType.CONTAINS]
    assert len(contains_edges) == 2  # __init__ and execute_query inside Class
    for edge in contains_edges:
        assert edge.source_id == cls.id
        assert edge.target_id in (f"{cls.id}::__init__", f"{cls.id}::execute_query")

    # 5. Verify Graceful SyntaxError Handling
    invalid_code = "class DatabaseManager:\n    def missing_colon(self)\n        pass"
    empty_result = parse_python_code(invalid_code, "invalid.py")
    assert empty_result["classes"] == []
    assert empty_result["functions"] == []
    assert empty_result["imports"] == []
    assert empty_result["edges"] == []


def test_typescript_ast_parser():
    """
    Verifies that the TS AST parser extracts classes, functions,
    JSDoc comments, imports, and sets DEPENDS_ON/CONTAINS edges.
    """
    assert MOCK_TS_PATH.exists(), "Mock TypeScript file does not exist"
    
    result = parse_ts_file(str(MOCK_TS_PATH))
    
    # 1. Verify classes
    assert len(result["classes"]) == 1
    cls = result["classes"][0]
    assert cls.name == "UserService"
    assert "Service for managing user operations" in cls.properties["docstring"]
    
    # 2. Verify functions / methods
    func_names = [f.name for f in result["functions"]]
    assert "getUser" in func_names
    assert "validateEmail" in func_names  # Arrow function
    assert "formatName" in func_names
    
    # Verify method signature and comment
    get_user_fn = next(f for f in result["functions"] if f.name == "getUser")
    assert "async getUser(id: string): Promise<T | null>" in get_user_fn.signature
    assert "Retrieves a user by their unique identifier" in get_user_fn.properties["docstring"]
    
    # 3. Verify imports
    assert "events" in result["imports"]
    assert "path" in result["imports"]
    assert "fs" in result["imports"]
    
    # 4. Verify edges
    contains_edges = [e for e in result["edges"] if e.type == RelationshipType.CONTAINS]
    assert len(contains_edges) == 1
    assert contains_edges[0].source_id == cls.id
    assert contains_edges[0].target_id == f"{cls.id}::getUser"
    
    depends_edges = [e for e in result["edges"] if e.type == RelationshipType.DEPENDS_ON]
    assert len(depends_edges) >= 3


def test_git_parser():
    """
    Verifies the Git Log parser by feeding it mock git log outputs.
    Tests commit detail extraction, author matching, and modified file listings.
    """
    mock_log = (
        "COMMIT:f4b163e9c4c79893d987e812d08311a2f6de578a\n"
        "AUTHOR:Jane Developer\n"
        "EMAIL:jane@engineering.org\n"
        "DATE:2026-06-26T18:15:30+05:30\n"
        "MSG:feat: implement ast indexing engine\n\n"
        "This sets up the initial visitor pattern structure.\n"
        "---END_MSG---\n"
        "42\t12\tbackend/parsers/python_ast.py\n"
        "15\t0\tbackend/tests/test_parsers.py\n"
        "\n"
        "COMMIT:7e108cb92e8fa48c26c117b9b7e74e44f77fbf5d\n"
        "AUTHOR:Bob Admin\n"
        "EMAIL:bob@company.com\n"
        "DATE:2026-06-25T10:00:00-07:00\n"
        "MSG:docs: update development guide\n"
        "---END_MSG---\n"
        "5\t5\tREADME.md\n"
    )
    
    result = parse_log_output(mock_log, workspace_root="/workspace")
    
    # 1. Verify commits
    assert len(result["commits"]) == 2
    c1 = result["commits"][0]
    assert c1.sha == "f4b163e9c4c79893d987e812d08311a2f6de578a"
    assert c1.author_name == "Jane Developer"
    assert c1.author_email == "jane@engineering.org"
    assert c1.committed_at.year == 2026
    assert c1.message == "feat: implement ast indexing engine\n\nThis sets up the initial visitor pattern structure."
    assert len(c1.properties["changed_files"]) == 2
    
    # Verify changed files metrics
    cf = c1.properties["changed_files"][0]
    assert cf["filename"] == "backend/parsers/python_ast.py"
    assert cf["added"] == 42
    assert cf["removed"] == 12
    
    # 2. Verify developers
    assert len(result["developers"]) == 2
    dev_usernames = [d.username for d in result["developers"]]
    assert "jane" in dev_usernames
    assert "bob" in dev_usernames
    
    # 3. Verify relationship edges
    authored_edges = [e for e in result["edges"] if e.type == RelationshipType.AUTHORED]
    assert len(authored_edges) == 2
    assert authored_edges[0].source_id == "developer::jane"
    assert authored_edges[0].target_id == "f4b163e9c4c79893d987e812d08311a2f6de578a"
    
    modified_edges = [e for e in result["edges"] if e.type == RelationshipType.MODIFIED]
    assert len(modified_edges) == 3
    assert modified_edges[0].source_id == "f4b163e9c4c79893d987e812d08311a2f6de578a"
    assert modified_edges[0].properties["added"] == 42
    assert modified_edges[0].properties["removed"] == 12

    # 4. Graceful Execution failure handling
    empty_result = parse_git_log("/invalid/non_existent/path")
    assert empty_result["commits"] == []
    assert empty_result["developers"] == []
    assert empty_result["edges"] == []


def test_markdown_parser():
    """
    Verifies that the Markdown parser successfully handles:
    1. ADR files (frontmatter and standard headings for status, context, decision, consequences).
    2. Incident files (headings/inline parameters for title, date, root cause, mitigated by).
    """
    # 1. ADR parsing test
    assert MOCK_ADR_PATH.exists(), "Mock ADR path does not exist"
    adr_res = parse_adr_file(str(MOCK_ADR_PATH))
    
    assert adr_res["title"] == "ADR-001: Use SQLite for Development Database"
    assert adr_res["status"] == "accepted"
    assert "lightweight, serverless relational database" in adr_res["context"]
    assert "use SQLite as the default database" in adr_res["decision"]
    assert "Zero configuration required" in adr_res["consequences"]
    
    # Verify DocumentEntity mapping
    doc_ent = adr_res["document"]
    assert doc_ent.type == EntityType.DOCUMENT
    assert doc_ent.properties["document_type"] == "adr"
    assert doc_ent.properties["status"] == "accepted"
    assert doc_ent.properties["context"] == adr_res["context"]
    
    # 2. Incident parsing test
    assert MOCK_INCIDENT_PATH.exists(), "Mock Incident path does not exist"
    incident_res = parse_incident_file(str(MOCK_INCIDENT_PATH))
    
    assert incident_res["title"] == "Incident-2026-06-26: Database Deadlock during Ingestion"
    assert incident_res["date"].year == 2026
    assert incident_res["date"].month == 6
    assert "Parallel database transaction locks" in incident_res["root_cause"]
    assert "Introducing query retries" in incident_res["mitigated_by"]
    
    # Verify TimelineEventEntity mapping
    evt = incident_res["event"]
    assert evt.type == EntityType.TIMELINE_EVENT
    assert evt.event_type == "incident"
    assert evt.timestamp == incident_res["date"]
    assert evt.properties["root_cause"] == incident_res["root_cause"]
