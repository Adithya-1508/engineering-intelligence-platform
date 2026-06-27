import ast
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


def _safe_unparse(node: ast.AST) -> str:
    """Safely unparses an AST node back to source code string, with support for older Python versions."""
    try:
        return ast.unparse(node)
    except Exception:
        if isinstance(node, ast.Name):
            return node.id
        elif isinstance(node, ast.Constant):
            return repr(node.value)
        elif isinstance(node, ast.Attribute):
            return f"{_safe_unparse(node.value)}.{node.attr}"
        return "Any"

def _get_signature(node: ast.AST) -> str:
    """Reconstructs the function signature as a readable string."""
    if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
        return ""
    
    parts = []
    
    # Position-only arguments (Python 3.8+)
    if hasattr(node.args, "posonlyargs") and node.args.posonlyargs:
        for arg in node.args.posonlyargs:
            arg_str = arg.arg
            if arg.annotation:
                arg_str += f": {_safe_unparse(arg.annotation)}"
            parts.append(arg_str)
        parts.append("/")
    
    # Positional/keyword arguments
    # Defaults align with the right-hand side of positional arguments
    defaults_offset = len(node.args.args) - len(node.args.defaults)
    for i, arg in enumerate(node.args.args):
        arg_str = arg.arg
        if arg.annotation:
            arg_str += f": {_safe_unparse(arg.annotation)}"
        if i >= defaults_offset:
            default_val = node.args.defaults[i - defaults_offset]
            arg_str += f"={_safe_unparse(default_val)}"
        parts.append(arg_str)
        
    # *args
    if node.args.vararg:
        arg_str = f"*{node.args.vararg.arg}"
        if node.args.vararg.annotation:
            arg_str += f": {_safe_unparse(node.args.vararg.annotation)}"
        parts.append(arg_str)
        
    # Keyword-only arguments
    for i, arg in enumerate(node.args.kwonlyargs):
        arg_str = arg.arg
        if arg.annotation:
            arg_str += f": {_safe_unparse(arg.annotation)}"
        default_val = node.args.kw_defaults[i]
        if default_val is not None:
            arg_str += f"={_safe_unparse(default_val)}"
        parts.append(arg_str)
        
    # **kwargs
    if node.args.kwarg:
        arg_str = f"**{node.args.kwarg.arg}"
        if node.args.kwarg.annotation:
            arg_str += f": {_safe_unparse(node.args.kwarg.annotation)}"
        parts.append(arg_str)
        
    args_signature = ", ".join(parts)
    prefix = "async def" if isinstance(node, ast.AsyncFunctionDef) else "def"
    ret_annotation = ""
    if node.returns:
        ret_annotation = f" -> {_safe_unparse(node.returns)}"
        
    return f"{prefix} {node.name}({args_signature}){ret_annotation}"

class PythonASTVisitor(ast.NodeVisitor):
    def __init__(self, file_path: str):
        self.file_path = file_path
        self.classes: List[ClassEntity] = []
        self.functions: List[FunctionEntity] = []
        self.imports: List[str] = []
        self.edges: List[Edge] = []
        # Scope stack: elements are (name, type) where type is "class" or "function"
        self.scope: List[tuple[str, str]] = []
        
    def visit_Import(self, node: ast.Import):
        for name in node.names:
            self.imports.append(name.name)
        self.generic_visit(node)
        
    def visit_ImportFrom(self, node: ast.ImportFrom):
        level_prefix = "." * node.level if node.level else ""
        module_name = node.module or ""
        for name in node.names:
            self.imports.append(f"{level_prefix}{module_name}.{name.name}")
        self.generic_visit(node)
        
    def _get_current_scope_id(self) -> str:
        # Build path based on current stack
        suffix = "::".join(item[0] for item in self.scope)
        return f"{self.file_path}::{suffix}" if suffix else self.file_path

    def _get_parent_class_id(self) -> Optional[str]:
        # Walk backwards through the stack to find the nearest class context
        prefix_parts = []
        for name, kind in self.scope:
            prefix_parts.append(name)
            if kind == "class":
                # Return the full ID of this class
                return f"{self.file_path}::" + "::".join(prefix_parts)
        return None

    def visit_ClassDef(self, node: ast.ClassDef):
        class_name = node.name
        self.scope.append((class_name, "class"))
        
        class_id = self._get_current_scope_id()
        docstring = ast.get_docstring(node) or ""
        
        # Determine containing scope
        # If the parent is a class, we add a CONTAINS relationship
        parent_class_id = None
        if len(self.scope) > 1:
            # Look at parent elements in scope
            parent_parts = [item[0] for item in self.scope[:-1]]
            parent_kinds = [item[1] for item in self.scope[:-1]]
            if "class" in parent_kinds:
                # Find the index of the last class
                last_class_idx = len(parent_kinds) - 1 - parent_kinds[::-1].index("class")
                parent_class_id = f"{self.file_path}::" + "::".join(parent_parts[:last_class_idx+1])

        class_entity = ClassEntity(
            id=class_id,
            type=EntityType.CLASS_DEF,
            name=class_name,
            start_line=node.lineno,
            end_line=getattr(node, "end_lineno", node.lineno) or node.lineno,
            file_path=self.file_path,
            properties={"docstring": docstring}
        )
        self.classes.append(class_entity)
        
        if parent_class_id:
            self.edges.append(Edge(
                source_id=parent_class_id,
                target_id=class_id,
                type=RelationshipType.CONTAINS,
                properties={}
            ))
            
        self.generic_visit(node)
        self.scope.pop()
        
    def visit_FunctionDef(self, node: ast.FunctionDef):
        self._handle_function(node)
        
    def visit_AsyncFunctionDef(self, node: ast.AsyncFunctionDef):
        self._handle_function(node)
        
    def _handle_function(self, node: ast.AST):
        func_name = getattr(node, "name")
        self.scope.append((func_name, "function"))
        
        func_id = self._get_current_scope_id()
        docstring = ast.get_docstring(node) or ""
        signature = _get_signature(node)
        
        # Check if defined inside a class
        parent_class_id = None
        if len(self.scope) > 1:
            parent_parts = [item[0] for item in self.scope[:-1]]
            parent_kinds = [item[1] for item in self.scope[:-1]]
            if "class" in parent_kinds:
                last_class_idx = len(parent_kinds) - 1 - parent_kinds[::-1].index("class")
                parent_class_id = f"{self.file_path}::" + "::".join(parent_parts[:last_class_idx+1])

        func_entity = FunctionEntity(
            id=func_id,
            type=EntityType.FUNCTION_DEF,
            name=func_name,
            signature=signature,
            start_line=node.lineno,
            end_line=getattr(node, "end_lineno", node.lineno) or node.lineno,
            file_path=self.file_path,
            properties={"docstring": docstring}
        )
        self.functions.append(func_entity)
        
        if parent_class_id:
            self.edges.append(Edge(
                source_id=parent_class_id,
                target_id=func_id,
                type=RelationshipType.CONTAINS,
                properties={}
            ))
            
        self.generic_visit(node)
        self.scope.pop()

def parse_code(code: str, file_path: str, workspace_root: Optional[str] = None) -> ParserResult:
    """
    Parses the Python code string and extracts entities and relationships.
    Handles errors gracefully by logging and returning an empty ParserResult.
    """
    rel_path = make_relative(file_path, workspace_root)
    try:
        tree = ast.parse(code, filename=file_path)
        visitor = PythonASTVisitor(rel_path)
        visitor.visit(tree)
        return {
            "classes": visitor.classes,
            "functions": visitor.functions,
            "imports": visitor.imports,
            "edges": visitor.edges
        }
    except SyntaxError as e:
        logger.error(f"Syntax error parsing Python file '{file_path}': {e}")
        return {"classes": [], "functions": [], "imports": [], "edges": []}
    except Exception as e:
        logger.error(f"Error parsing Python file '{file_path}': {e}", exc_info=True)
        return {"classes": [], "functions": [], "imports": [], "edges": []}

def parse_file(file_path: str, workspace_root: Optional[str] = None) -> ParserResult:
    """
    Reads a Python file and parses it.
    Handles errors gracefully by logging and returning an empty ParserResult.
    """
    try:
        with open(file_path, "r", encoding="utf-8", errors="ignore") as f:
            code = f.read()
        return parse_code(code, file_path, workspace_root)
    except Exception as e:
        logger.error(f"Failed to read/parse file '{file_path}': {e}")
        return {"classes": [], "functions": [], "imports": [], "edges": []}
