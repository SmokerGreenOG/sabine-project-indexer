from __future__ import annotations

from pathlib import Path

from .graph import inspect_graph
from ..security._core import resolve_safe_output_dir, safe_output_path


def write_report(graph: dict, out_dir: Path) -> Path:
    summary = inspect_graph(graph)
    lines = [
        "# Project Intelligence Toolkit — Structure Report",
        "",
        f"- Nodes: {summary['nodes']}",
        f"- Edges: {summary['edges']}",
        f"- Orphan nodes: {summary['orphan_nodes']}",
        "",
        "## Node Kinds",
        "",
    ]
    for kind, count in summary["kinds"].items():
        lines.append(f"- `{_md_code(kind)}`: {count}")

    lines.extend(["", "## Most Important Files", ""])
    for item in summary.get("top_important", []):
        label = item.get("label_name", "")
        imp = item.get("importance", 0)
        lines.append(f"- `{_md_code(item['label'])}` — importance {imp}/10 ({label})")

    lines.extend(["", "## Top Connected Nodes", ""])
    for item in summary["top_connected"]:
        lines.append(f"- `{_md_code(item['id'])}`: degree {item['degree']}")

    out_dir = resolve_safe_output_dir(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    target = safe_output_path(out_dir, "GRAPH_REPORT.md")
    target.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return target


def _md_code(value: object) -> str:
    return str(value).replace("`", "\\`")
