from __future__ import annotations

import json
import os
import tempfile
from pathlib import Path

from ..security._core import resolve_safe_output_dir, safe_output_path


def write_json(graph: dict, out_dir: Path, *, files=None, compact=False) -> Path:
    out_dir = resolve_safe_output_dir(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    target = safe_output_path(out_dir, "graph.json")
    text = json.dumps(graph, ensure_ascii=False, indent=None if compact else 2) + "\n"
    fd, tmp = tempfile.mkstemp(dir=out_dir)
    try:
        with os.fdopen(fd, "w", encoding="utf8") as handle:
            handle.write(text)
        os.replace(tmp, target)
    finally:
        Path(tmp).unlink(missing_ok=True)
    if files is not None:
        from .reuse import record_graph
        record_graph(out_dir, text, files)
    return target


def read_json(path: str | Path) -> dict:
    data = Path(path).read_text(encoding="utf-8")
    return parse_json(data)


def parse_json(data: str) -> dict:
    parsed = json.loads(data)
    schema = parsed.get("schema", "")
    if schema not in ("project-intelligence-toolkit/v1", "project-structure-indexing-skill/v1"):
        raise ValueError(f"unsupported graph schema: {schema}")
    nodes = parsed.get("nodes")
    edges = parsed.get("edges")
    if not isinstance(nodes, list) or not isinstance(edges, list):
        raise ValueError("graph must contain nodes and edges lists")
    for index, node in enumerate(nodes):
        if not isinstance(node, dict) or not isinstance(node.get("id"), str):
            raise ValueError(f"invalid node at index {index}")
    node_ids = {node["id"] for node in nodes}
    for index, edge in enumerate(edges):
        if not isinstance(edge, dict):
            raise ValueError(f"invalid edge at index {index}")
        if not all(isinstance(edge.get(key), str) for key in ("source", "target", "relation")):
            raise ValueError(f"edge {index} must contain string source, target, and relation")
        if edge["source"] not in node_ids and not edge["source"].startswith("external:"):
            raise ValueError(f"edge {index} source is not a known node")
        if edge["target"] not in node_ids and not edge["target"].startswith("external:"):
            raise ValueError(f"edge {index} target is not a known node")
    return parsed
