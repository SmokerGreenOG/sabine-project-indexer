from __future__ import annotations

from collections import Counter
from datetime import datetime, timezone

from .local_refs import dependencies, extra_symbols
from .parser import file_node_id, parse_symbols
from .scanner import ScannedFile
from .scoring import score_importance, label_for_score


def build_graph(files: list[ScannedFile], *, reused: dict | None = None) -> dict:
    nodes: dict[str, dict] = {}
    edges: list[dict] = []

    references = {}
    for file in files:
        node_id = file_node_id(file.relative_path)
        importance = score_importance(file.relative_path, file.size)
        nodes[node_id] = {
            "id": node_id,
            "kind": "file",
            "label": file.relative_path,
            "source_file": file.relative_path,
            "size": file.size,
            "extension": file.extension,
            "importance": round(importance, 1),
            "importance_label": label_for_score(importance),
        }
        if reused and file.relative_path in reused:
            parsed_nodes, parsed_edges, refs = reused[file.relative_path]
        else:
            parsed_nodes, parsed_edges = parse_symbols(file)
            refs = getattr(parsed_edges, "references", [])
            if file.extension not in {".py", ".md", ".rst", ".txt"}:
                more_nodes, more_edges = extra_symbols(file, refs)
                parsed_nodes.extend(more_nodes)
                parsed_edges.extend(more_edges)
        references[file.relative_path] = refs
        if refs:
            nodes[node_id]["references"] = refs
        if file.sha256:
            nodes[node_id]["sha256"] = file.sha256
        for node in parsed_nodes:
            nodes[node["id"]] = node
        edges.extend(parsed_edges)

    edges.extend(dependencies(references))
    return {
        "schema": "project-intelligence-toolkit/v1",
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "nodes": list(nodes.values()),
        "edges": _dedupe_edges(edges),
    }


def inspect_graph(graph: dict) -> dict:
    nodes = graph.get("nodes", [])
    edges = graph.get("edges", [])
    incoming = Counter(edge.get("target") for edge in edges)
    outgoing = Counter(edge.get("source") for edge in edges)
    ids = [node.get("id") for node in nodes]
    orphan_nodes = [node_id for node_id in ids if incoming[node_id] == 0 and outgoing[node_id] == 0]
    kinds = Counter(node.get("kind", "unknown") for node in nodes)

    # Find most important files (file nodes sorted by importance score)
    file_nodes = [n for n in nodes if n.get("kind") == "file"]
    file_nodes.sort(key=lambda n: -n.get("importance", 0))
    top_important = [
        {
            "id": n["id"],
            "label": n.get("label", ""),
            "importance": n.get("importance", 0),
            "label_name": n.get("importance_label", ""),
        }
        for n in file_nodes[:10]
    ]

    return {
        "nodes": len(nodes),
        "edges": len(edges),
        "kinds": dict(sorted(kinds.items())),
        "orphan_nodes": len(orphan_nodes),
        "top_connected": _top_connected(ids, incoming, outgoing),
        "top_important": top_important,
    }


def _top_connected(ids: list[str], incoming: Counter, outgoing: Counter) -> list[dict]:
    ranked = sorted(
        ((incoming[node_id] + outgoing[node_id], node_id) for node_id in ids), reverse=True
    )
    return [{"id": node_id, "degree": degree} for degree, node_id in ranked[:10] if degree > 0]


def _dedupe_edges(edges: list[dict]) -> list[dict]:
    seen: set[tuple[str, str, str]] = set()
    unique: list[dict] = []
    for edge in edges:
        key = (edge.get("source", ""), edge.get("target", ""), edge.get("relation", ""))
        if key in seen:
            continue
        seen.add(key)
        unique.append(edge)
    return unique
