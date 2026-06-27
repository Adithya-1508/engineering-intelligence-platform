import re
import os
import hashlib
import logging
from datetime import datetime
from typing import Dict, Any, Optional, Tuple
from backend.graph.ontology import DocumentEntity, TimelineEventEntity, EntityType

logger = logging.getLogger(__name__)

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

def get_content_hash(content: str) -> str:
    """Computes the SHA-256 hash of the markdown contents."""
    return hashlib.sha256(content.encode('utf-8')).hexdigest()

def parse_frontmatter(content: str) -> Tuple[Dict[str, str], str]:
    """
    Parses YAML-like frontmatter enclosed in --- at the start of a file.
    Returns a dictionary of keys and the remaining content.
    """
    if content.startswith("---"):
        end = content.find("---", 3)
        if end != -1:
            fm_text = content[3:end]
            remaining = content[end+3:]
            fm = {}
            for line in fm_text.splitlines():
                if ":" in line:
                    k, v = line.split(":", 1)
                    fm[k.strip().lower()] = v.strip()
            return fm, remaining
    return {}, content

def parse_markdown_sections(content: str) -> Dict[str, str]:
    """
    Splits markdown by level 2 (##) or level 3 (###) headers.
    Returns a dictionary mapping lowercase heading title to section text.
    """
    heading_matches = list(re.finditer(r'^#{2,3}\s+(.+)$', content, re.MULTILINE))
    sections = {}
    
    for idx, m in enumerate(heading_matches):
        heading_title = m.group(1).strip().lower()
        start_idx = m.end()
        end_idx = heading_matches[idx+1].start() if idx + 1 < len(heading_matches) else len(content)
        section_content = content[start_idx:end_idx].strip()
        sections[heading_title] = section_content
        
    return sections

def parse_adr(content: str, file_path: str, workspace_root: Optional[str] = None) -> Dict[str, Any]:
    """
    Parses the text of an ADR markdown file.
    Extracts status, context, decision, and consequences.
    """
    fm, remaining = parse_frontmatter(content)
    
    # Extract title: look for H1 heading
    title_match = re.search(r'^#\s+(.+)$', remaining, re.MULTILINE)
    title = fm.get("title") or (title_match.group(1).strip() if title_match else "Architectural Decision Record")
    
    # Split content by sections
    sections = parse_markdown_sections(remaining)
    
    status = fm.get("status", "")
    context = fm.get("context", "")
    decision = fm.get("decision", "")
    consequences = fm.get("consequences", "")
    
    # Also support parsing inline bold parameters (e.g. **Status**: accepted)
    inline_fields = {}
    inline_matches = re.findall(
        r'\*\*(Status|Context|Decision|Consequences)\*\*:\s*(.+)', 
        content, 
        re.IGNORECASE
    )
    for k, v in inline_matches:
        inline_fields[k.strip().lower()] = v.strip()
        
    # Match section text if they weren't defined in the frontmatter
    for heading, text in sections.items():
        if "status" in heading and not status:
            status = text
        elif ("context" in heading or "background" in heading) and not context:
            context = text
        elif "decision" in heading and not decision:
            decision = text
        elif "consequence" in heading and not consequences:
            consequences = text
            
    # Fallback to inline bold fields
    if not status: status = inline_fields.get("status", "")
    if not context: context = inline_fields.get("context", "")
    if not decision: decision = inline_fields.get("decision", "")
    if not consequences: consequences = inline_fields.get("consequences", "")
    
    rel_path = make_relative(file_path, workspace_root)
    
    doc_entity = DocumentEntity(
        id=rel_path,
        type=EntityType.DOCUMENT,
        title=title,
        path=rel_path,
        content_hash=get_content_hash(content),
        mime_type="text/markdown",
        properties={
            "document_type": "adr",
            "status": status.strip(),
            "context": context.strip(),
            "decision": decision.strip(),
            "consequences": consequences.strip()
        }
    )
    
    return {
        "document": doc_entity,
        "title": title,
        "status": status.strip(),
        "context": context.strip(),
        "decision": decision.strip(),
        "consequences": consequences.strip()
    }

def parse_adr_file(file_path: str, workspace_root: Optional[str] = None) -> Dict[str, Any]:
    """Reads and parses an ADR markdown file."""
    try:
        with open(file_path, "r", encoding="utf-8", errors="ignore") as f:
            content = f.read()
        return parse_adr(content, file_path, workspace_root)
    except Exception as e:
        logger.error(f"Failed to read/parse ADR file '{file_path}': {e}")
        # Return fallback output to handle errors gracefully
        rel_path = make_relative(file_path, workspace_root)
        fallback_doc = DocumentEntity(
            id=rel_path,
            type=EntityType.DOCUMENT,
            title="Failed to parse ADR",
            path=rel_path,
            content_hash="",
            mime_type="text/markdown",
            properties={"document_type": "adr", "status": "unknown"}
        )
        return {
            "document": fallback_doc,
            "title": "Failed to parse ADR",
            "status": "",
            "context": "",
            "decision": "",
            "consequences": ""
        }

def parse_incident(content: str, file_path: str, workspace_root: Optional[str] = None) -> Dict[str, Any]:
    """
    Parses the text of an Incident Report markdown file.
    Extracts Title, Date, Root Cause, Mitigated By.
    """
    fm, remaining = parse_frontmatter(content)
    
    title_match = re.search(r'^#\s+(.+)$', remaining, re.MULTILINE)
    title = fm.get("title") or (title_match.group(1).strip() if title_match else "Incident Report")
    
    sections = parse_markdown_sections(remaining)
    
    date_str = fm.get("date", "")
    root_cause = fm.get("root_cause", "") or fm.get("root cause", "")
    mitigated_by = fm.get("mitigated_by", "") or fm.get("mitigated by", "")
    
    # Parse inline fields: **Root Cause**: something
    inline_fields = {}
    inline_matches = re.findall(
        r'\*\*(Date|Root Cause|Mitigated By)\*\*:\s*(.+)', 
        content, 
        re.IGNORECASE
    )
    for k, v in inline_matches:
        inline_fields[k.strip().lower().replace(" ", "_")] = v.strip()
        
    for heading, text in sections.items():
        heading_clean = heading.replace(" ", "_")
        if "date" in heading_clean and not date_str:
            date_str = text
        elif ("cause" in heading_clean or "root_cause" in heading_clean) and not root_cause:
            root_cause = text
        elif ("mitigat" in heading_clean or "resolut" in heading_clean) and not mitigated_by:
            mitigated_by = text
            
    # Fallback to inline bold fields
    if not date_str: date_str = inline_fields.get("date", "")
    if not root_cause: root_cause = inline_fields.get("root_cause", "")
    if not mitigated_by: mitigated_by = inline_fields.get("mitigated_by", "")
    
    # Try parsing date into datetime
    date_val = None
    if date_str:
        for fmt in ("%Y-%m-%d", "%Y-%m-%dT%H:%M:%S", "%Y-%m-%d %H:%M:%S", "%B %d, %Y"):
            try:
                date_val = datetime.strptime(date_str.strip(), fmt)
                break
            except ValueError:
                continue
    if not date_val:
        date_val = datetime.utcnow()
        
    rel_path = make_relative(file_path, workspace_root)
    
    doc_entity = DocumentEntity(
        id=rel_path,
        type=EntityType.DOCUMENT,
        title=title,
        path=rel_path,
        content_hash=get_content_hash(content),
        mime_type="text/markdown",
        properties={
            "document_type": "incident",
            "date": date_str,
            "root_cause": root_cause.strip(),
            "mitigated_by": mitigated_by.strip()
        }
    )
    
    event_entity = TimelineEventEntity(
        id=f"incident::{rel_path}",
        type=EntityType.TIMELINE_EVENT,
        event_type="incident",
        description=title,
        timestamp=date_val,
        properties={
            "root_cause": root_cause.strip(),
            "mitigated_by": mitigated_by.strip()
        }
    )
    
    return {
        "document": doc_entity,
        "event": event_entity,
        "title": title,
        "date": date_val,
        "root_cause": root_cause.strip(),
        "mitigated_by": mitigated_by.strip()
    }

def parse_incident_file(file_path: str, workspace_root: Optional[str] = None) -> Dict[str, Any]:
    """Reads and parses an Incident Report markdown file."""
    try:
        with open(file_path, "r", encoding="utf-8", errors="ignore") as f:
            content = f.read()
        return parse_incident(content, file_path, workspace_root)
    except Exception as e:
        logger.error(f"Failed to read/parse Incident file '{file_path}': {e}")
        rel_path = make_relative(file_path, workspace_root)
        fallback_doc = DocumentEntity(
            id=rel_path,
            type=EntityType.DOCUMENT,
            title="Failed to parse Incident Report",
            path=rel_path,
            content_hash="",
            mime_type="text/markdown",
            properties={"document_type": "incident"}
        )
        fallback_event = TimelineEventEntity(
            id=f"incident::{rel_path}",
            type=EntityType.TIMELINE_EVENT,
            event_type="incident",
            description="Failed to parse Incident Report",
            timestamp=datetime.utcnow(),
            properties={}
        )
        return {
            "document": fallback_doc,
            "event": fallback_event,
            "title": "Failed to parse Incident Report",
            "date": fallback_event.timestamp,
            "root_cause": "",
            "mitigated_by": ""
        }
