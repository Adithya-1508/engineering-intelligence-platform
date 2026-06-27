import re
import os
import logging
from typing import TypedDict, List, Dict, Any, Optional
from backend.graph.ontology import ClassEntity, FunctionEntity, Edge, EntityType, RelationshipType

logger = logging.getLogger(__name__)

class ParserResult(TypedDict):
    classes: List[ClassEntity]
    functions: List[FunctionEntity]
    imports: List[str]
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

def get_line_number(content: str, index: int) -> int:
    """Returns the 1-based line number for a character index in content."""
    return content.count('\n', 0, index) + 1

def clean_code_preserve_lines(content: str) -> str:
    """
    Cleans code by masking comments and string literals with spaces.
    Preserves line breaks and exact character positions so indices and line numbers
    match the original content perfectly.
    """
    length = len(content)
    result = []
    i = 0
    in_string = False
    string_char = None
    in_line_comment = False
    in_block_comment = False
    
    while i < length:
        char = content[i]
        
        # State machine for comments and strings
        if in_line_comment:
            if char == '\n':
                in_line_comment = False
                result.append('\n')
            else:
                result.append(' ')
        elif in_block_comment:
            if char == '/' and i > 0 and content[i-1] == '*':
                in_block_comment = False
            if char == '\n':
                result.append('\n')
            else:
                result.append(' ')
        elif in_string:
            if char == string_char:
                # Check for escaped quote
                escaped = False
                k = i - 1
                while k >= 0 and content[k] == '\\':
                    escaped = not escaped
                    k -= 1
                if not escaped:
                    in_string = False
                    string_char = None
                result.append(char)
            elif char == '\n':
                result.append('\n')
            else:
                result.append(' ')
        else:
            # Check comment start
            if char == '/' and i + 1 < length and content[i+1] == '/':
                in_line_comment = True
                result.append(' ')
                result.append(' ')
                i += 1
            elif char == '/' and i + 1 < length and content[i+1] == '*':
                in_block_comment = True
                result.append(' ')
                result.append(' ')
                i += 1
            # Check string start
            elif char in ('"', "'", '`'):
                in_string = True
                string_char = char
                result.append(char)
            else:
                result.append(char)
        i += 1
        
    return "".join(result)

def find_closing_char(content: str, start_index: int, open_char: str, close_char: str) -> int:
    """
    Finds the index of the matching closing character (e.g. '}', ')') starting from start_index.
    Assumes content has been cleaned (no strings/comments with conflicting braces).
    """
    depth = 1
    i = start_index + 1
    length = len(content)
    while i < length:
        c = content[i]
        if c == open_char:
            depth += 1
        elif c == close_char:
            depth -= 1
            if depth == 0:
                return i
        i += 1
    return -1

def extract_preceding_comment(content: str, start_index: int) -> str:
    """Looks backward from start_index to extract preceding block/line comments."""
    prefix = content[:start_index].rstrip()
    
    # Strip keywords and modifiers that might sit between comment and name/definition
    while True:
        changed = False
        for kw in ("export", "default", "declare", "async"):
            if prefix.endswith(kw):
                prefix = prefix[:-len(kw)].rstrip()
                changed = True
        if not changed:
            break
            
    if not prefix:
        return ""
        
    # Check for block comment end
    if prefix.endswith("*/"):
        block_start = prefix.rfind("/*")
        if block_start != -1:
            # Strip comment markers and clean line prefix spaces
            raw = prefix[block_start+2 : -2].strip()
            # Remove leading * on lines
            lines = [line.strip().lstrip('*').strip() for line in raw.splitlines()]
            return "\n".join(lines).strip()
            
    # Or check line comments
    lines = prefix.splitlines()
    comment_lines = []
    for line in reversed(lines):
        trimmed = line.strip()
        if trimmed.startswith("//"):
            comment_lines.append(trimmed[2:].strip())
        elif not trimmed:
            if comment_lines:
                break
        else:
            break
            
    if comment_lines:
        return "\n".join(reversed(comment_lines))
        
    return ""

def parse_ts_code(content: str, file_path: str, workspace_root: Optional[str] = None) -> ParserResult:
    """
    Parses JavaScript/TypeScript code string to extract classes, functions, imports, and dependencies.
    Returns typed dictionaries conforming to backend/graph/ontology.py.
    """
    rel_path = make_relative(file_path, workspace_root)
    
    # 1. Static/Dynamic imports and CommonJS requirements
    import_pattern = re.compile(
        r'(?:import\s+(?:[\w\s{},*]*\s+from\s+)?[\'"]([^\'"]+)[\'"])|'
        r'(?:import\(\s*[\'"]([^\'"]+)[\'"]\s*\))|'
        r'(?:require\(\s*[\'"]([^\'"]+)[\'"]\s*\))'
    )
    imports = []
    for m in import_pattern.finditer(content):
        val = m.group(1) or m.group(2) or m.group(3)
        if val:
            imports.append(val)
            
    # 2. Get cleaned version of code to avoid false positives in comments/strings
    cleaned = clean_code_preserve_lines(content)
    
    classes: List[ClassEntity] = []
    functions: List[FunctionEntity] = []
    edges: List[Edge] = []
    seen_function_ids = set()
    
    # 3. Parse Class Definitions
    class_regex = re.compile(r'\bclass\s+(\w+)\b')
    for m in class_regex.finditer(cleaned):
        class_name = m.group(1)
        # Find the opening brace {
        brace_idx = cleaned.find('{', m.end())
        if brace_idx != -1:
            close_idx = find_closing_char(cleaned, brace_idx, '{', '}')
            if close_idx != -1:
                start_line = get_line_number(content, m.start())
                end_line = get_line_number(content, close_idx)
                class_id = f"{rel_path}::{class_name}"
                docstring = extract_preceding_comment(content, m.start())
                
                classes.append(ClassEntity(
                    id=class_id,
                    type=EntityType.CLASS_DEF,
                    name=class_name,
                    start_line=start_line,
                    end_line=end_line,
                    file_path=rel_path,
                    properties={"docstring": docstring}
                ))

    # Helper to check if a function is within a class boundary
    def get_parent_class_id(start_ln: int, end_ln: int) -> Optional[str]:
        for c in classes:
            if c.start_line <= start_ln <= c.end_line:
                return c.id
        return None

    # 4. Parse Functions & Methods
    
    # A. Standard named functions: function name() or async function name()
    fn_regex = re.compile(r'\b(?:async\s+)?function\s+(\w+)\b')
    for m in fn_regex.finditer(cleaned):
        name = m.group(1)
        brace_idx = cleaned.find('{', m.end())
        if brace_idx != -1:
            close_idx = find_closing_char(cleaned, brace_idx, '{', '}')
            if close_idx != -1:
                start_line = get_line_number(content, m.start())
                end_line = get_line_number(content, close_idx)
                parent_class_id = get_parent_class_id(start_line, end_line)
                
                func_id = f"{parent_class_id}::{name}" if parent_class_id else f"{rel_path}::{name}"
                if func_id in seen_function_ids:
                    continue
                seen_function_ids.add(func_id)
                
                sig = content[m.start():brace_idx].strip()
                docstring = extract_preceding_comment(content, m.start())
                
                functions.append(FunctionEntity(
                    id=func_id,
                    type=EntityType.FUNCTION_DEF,
                    name=name,
                    signature=sig,
                    start_line=start_line,
                    end_line=end_line,
                    file_path=rel_path,
                    properties={"docstring": docstring}
                ))
                
                if parent_class_id:
                    edges.append(Edge(
                        source_id=parent_class_id,
                        target_id=func_id,
                        type=RelationshipType.CONTAINS,
                        properties={}
                    ))

    # B. Arrow functions: const name = (...) =>
    arrow_regex = re.compile(r'\b(?:const|let|var)\s+(\w+)\s*=\s*(?:async\s*)?(?:\(|[a-zA-Z_$][\w$]*\b)')
    for m in arrow_regex.finditer(cleaned):
        name = m.group(1)
        # Verify if there is an actual arrow "=>" following
        # Find next occurrence of "=>" after variable definition
        arrow_idx = cleaned.find('=>', m.end() - 1)
        if arrow_idx == -1 or arrow_idx - m.end() > 200:  # safety threshold
            continue
            
        # Find next non-whitespace char after =>
        next_char_idx = -1
        for idx in range(arrow_idx + 2, len(cleaned)):
            if not cleaned[idx].isspace():
                next_char_idx = idx
                break
                
        if next_char_idx != -1:
            if cleaned[next_char_idx] == '{':
                # Block body
                close_idx = find_closing_char(cleaned, next_char_idx, '{', '}')
                if close_idx != -1:
                    start_line = get_line_number(content, m.start())
                    end_line = get_line_number(content, close_idx)
                    parent_class_id = get_parent_class_id(start_line, end_line)
                    
                    func_id = f"{parent_class_id}::{name}" if parent_class_id else f"{rel_path}::{name}"
                    if func_id in seen_function_ids:
                        continue
                    seen_function_ids.add(func_id)
                    
                    sig = content[m.start():next_char_idx].strip()
                    docstring = extract_preceding_comment(content, m.start())
                    
                    functions.append(FunctionEntity(
                        id=func_id,
                        type=EntityType.FUNCTION_DEF,
                        name=name,
                        signature=sig,
                        start_line=start_line,
                        end_line=end_line,
                        file_path=rel_path,
                        properties={"docstring": docstring}
                    ))
                    
                    if parent_class_id:
                        edges.append(Edge(
                            source_id=parent_class_id,
                            target_id=func_id,
                            type=RelationshipType.CONTAINS,
                            properties={}
                        ))
            else:
                # Expression body (e.g. const add = (a, b) => a + b;)
                # Find semicolon or newline
                end_idx = cleaned.find(';', arrow_idx)
                if end_idx == -1:
                    end_idx = cleaned.find('\n', arrow_idx)
                if end_idx == -1:
                    end_idx = len(cleaned)
                    
                start_line = get_line_number(content, m.start())
                end_line = get_line_number(content, end_idx)
                parent_class_id = get_parent_class_id(start_line, end_line)
                
                func_id = f"{parent_class_id}::{name}" if parent_class_id else f"{rel_path}::{name}"
                if func_id in seen_function_ids:
                    continue
                seen_function_ids.add(func_id)
                
                sig = content[m.start():end_idx].strip()
                docstring = extract_preceding_comment(content, m.start())
                
                functions.append(FunctionEntity(
                    id=func_id,
                    type=EntityType.FUNCTION_DEF,
                    name=name,
                    signature=sig,
                    start_line=start_line,
                    end_line=end_line,
                    file_path=rel_path,
                    properties={"docstring": docstring}
                ))
                
                if parent_class_id:
                    edges.append(Edge(
                        source_id=parent_class_id,
                        target_id=func_id,
                        type=RelationshipType.CONTAINS,
                        properties={}
                    ))

    # C. Class methods: methodName(...) { or async methodName(...) {
    method_regex = re.compile(
        r'\b(?!(?:if|for|while|switch|catch|function|class|constructor)\b)(?:async\s+)?([a-zA-Z_$][\w$]*)\s*(?:<[^>]+>)?\s*\('
    )
    for m in method_regex.finditer(cleaned):
        name = m.group(1)
        # Find closing parenthesis
        paren_close_idx = find_closing_char(cleaned, m.end() - 1, '(', ')')
        if paren_close_idx == -1:
            continue
            
        # Find the opening brace { or semicolon ;
        brace_idx = -1
        for idx in range(paren_close_idx + 1, len(cleaned)):
            c = cleaned[idx]
            if c == ';':
                break
            elif c == '{':
                brace_idx = idx
                break
                
        if brace_idx != -1:
            close_idx = find_closing_char(cleaned, brace_idx, '{', '}')
            if close_idx != -1:
                start_line = get_line_number(content, m.start())
                end_line = get_line_number(content, close_idx)
                
                parent_class_id = get_parent_class_id(start_line, end_line)
                if parent_class_id:
                    func_id = f"{parent_class_id}::{name}"
                    if func_id in seen_function_ids:
                        continue
                    seen_function_ids.add(func_id)
                    
                    sig = content[m.start():brace_idx].strip()
                    docstring = extract_preceding_comment(content, m.start())
                    
                    functions.append(FunctionEntity(
                        id=func_id,
                        type=EntityType.FUNCTION_DEF,
                        name=name,
                        signature=sig,
                        start_line=start_line,
                        end_line=end_line,
                        file_path=rel_path,
                        properties={"docstring": docstring}
                    ))
                    
                    edges.append(Edge(
                        source_id=parent_class_id,
                        target_id=func_id,
                        type=RelationshipType.CONTAINS,
                        properties={}
                    ))
                    
    # 5. File level DEPENDS_ON relationship based on imports
    # Let's generate file-level dependencies if appropriate
    for imp in imports:
        # Avoid self-dependencies
        if imp == rel_path or imp == "./" + os.path.basename(rel_path):
            continue
        edges.append(Edge(
            source_id=rel_path,
            target_id=imp,
            type=RelationshipType.DEPENDS_ON,
            properties={}
        ))
        
    return {
        "classes": classes,
        "functions": functions,
        "imports": imports,
        "edges": edges
    }

def parse_ts_file(file_path: str, workspace_root: Optional[str] = None) -> ParserResult:
    """Reads a JavaScript/TypeScript file and parses its contents."""
    try:
        with open(file_path, "r", encoding="utf-8", errors="ignore") as f:
            content = f.read()
        return parse_ts_code(content, file_path, workspace_root)
    except Exception as e:
        logger.error(f"Failed to read/parse JS/TS file '{file_path}': {e}")
        return {"classes": [], "functions": [], "imports": [], "edges": []}
