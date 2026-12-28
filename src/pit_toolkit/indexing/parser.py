from __future__ import annotations

import ast
import re
from collections import deque

from .scanner import ScannedFile

_JS_IMPORT_RE = re.compile(
    r"""(?:import\s+.*?\s+from\s+|import\s*\(|require\s*\()\s*["']([^"']+)["']"""
)
_JS_FUNCTION_RE = re.compile(
    r"\b(?:function\s+([A-Za-z_$][\w$]*)|class\s+([A-Za-z_$][\w$]*)|const\s+([A-Za-z_$][\w$]*)\s*=\s*(?:async\s*)?\()"
)
_HEADING_RE = re.compile(r"^(#{1,6})\s+(.+?)\s*$", re.MULTILINE)


class _ImportEdges(list):
    """Keep local resolution hints alongside the original public edge list."""
    def __init__(self):
        super().__init__()
        self.references = []


def parse_symbols(file: ScannedFile) -> tuple[list[dict], list[dict]]:
    if file.extension == ".py":
        return _parse_python(file)
    if file.extension in {".js", ".jsx", ".ts", ".tsx"}:
        return _parse_javascript(file)
    if file.extension in {".md", ".rst", ".txt"}:
        return _parse_document(file)
    return [], []


def _parse_python(file: ScannedFile) -> tuple[list[dict], list[dict]]:
    nodes: list[dict] = []
    edges = _ImportEdges()
    refs = edges.references
    try:
        tree = ast.parse(file.text, filename=file.relative_path)
    except SyntaxError:
        return nodes, edges

    file_id = file_node_id(file.relative_path)
    # Match ast.walk breadth-first order. Python expressions cannot contain
    # a def, class or import statement. Keep handlers and match cases.
    pending = deque([tree])
    while pending:
        item = pending.popleft()
        pending.extend(child for child in ast.iter_child_nodes(item)
                       if not isinstance(child, ast.expr))
        if isinstance(item, ast.Import):
            refs.extend(("py", a.name) for a in item.names)
        elif isinstance(item, ast.ImportFrom):
            kind = "relative" if item.level else "py"
            module = "." * item.level + (item.module or "")
            if item.module:
                refs.append((kind, module))
            for alias in item.names:
                if alias.name != "*":
                    refs.append((kind, module + ("." if item.module else "") + alias.name))
        if isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            kind = "class" if isinstance(item, ast.ClassDef) else "function"
            node_id = f"{file_id}:{kind}:{item.name}:{getattr(item, 'lineno', 0)}"
            nodes.append(
                {
                    "id": node_id,
                    "kind": kind,
                    "label": item.name,
                    "source_file": file.relative_path,
                    "line": getattr(item, "lineno", None),
                }
            )
            edges.append({"source": file_id, "target": node_id, "relation": "contains"})
        elif isinstance(item, ast.Import):
            for alias in item.names:
                edges.append(
                    {
                        "source": file_id,
                        "target": f"external:python:{alias.name.split('.')[0]}",
                        "relation": "imports",
                    }
                )
        elif isinstance(item, ast.ImportFrom) and item.module:
            edges.append(
                {
                    "source": file_id,
                    "target": f"external:python:{item.module.split('.')[0]}",
                    "relation": "imports",
                }
            )
    return nodes, edges


def _parse_javascript(file: ScannedFile) -> tuple[list[dict], list[dict]]:
    nodes: list[dict] = []
    edges: list[dict] = []
    file_id = file_node_id(file.relative_path)
    for match in _JS_FUNCTION_RE.finditer(file.text):
        name = next(group for group in match.groups() if group)
        line = file.text.count("\n", 0, match.start()) + 1
        node_id = f"{file_id}:symbol:{name}:{line}"
        nodes.append(
            {
                "id": node_id,
                "kind": "symbol",
                "label": name,
                "source_file": file.relative_path,
                "line": line,
            }
        )
        edges.append({"source": file_id, "target": node_id, "relation": "contains"})
    for match in _JS_IMPORT_RE.finditer(file.text):
        edges.append(
            {
                "source": file_id,
                "target": f"external:js:{match.group(1)}",
                "relation": "imports",
            }
        )
    return nodes, edges


def _parse_document(file: ScannedFile) -> tuple[list[dict], list[dict]]:
    nodes: list[dict] = []
    edges: list[dict] = []
    file_id = file_node_id(file.relative_path)
    for match in _HEADING_RE.finditer(file.text):
        label = match.group(2).strip()[:120]
        line = file.text.count("\n", 0, match.start()) + 1
        node_id = f"{file_id}:heading:{line}"
        nodes.append(
            {
                "id": node_id,
                "kind": "heading",
                "label": label,
                "source_file": file.relative_path,
                "line": line,
            }
        )
        edges.append({"source": file_id, "target": node_id, "relation": "contains"})
    return nodes, edges


def file_node_id(relative_path: str) -> str:
    return "file:" + relative_path.replace("\\", "/")
