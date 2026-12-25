from __future__ import annotations

import html
from pathlib import Path

from ..security._core import resolve_safe_output_dir, safe_output_path


def write_html(graph: dict, output_path: str | Path) -> Path:
    target = Path(output_path).expanduser().resolve()
    out_dir = resolve_safe_output_dir(target.parent)
    out_dir.mkdir(parents=True, exist_ok=True)
    target = safe_output_path(out_dir, target.name)

    node_rows = "\n".join(_node_row(node) for node in graph.get("nodes", []))
    edge_rows = "\n".join(_edge_row(edge) for edge in graph.get("edges", []))
    content = f"""<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'">
  <title>Project Intelligence Toolkit Graph</title>
  <style>
    body {{ font-family: system-ui, sans-serif; margin: 2rem; line-height: 1.4; }}
    table {{ border-collapse: collapse; width: 100%; margin: 1rem 0 2rem; }}
    th, td {{ border: 1px solid #d0d7de; padding: .4rem .55rem; text-align: left; }}
    th {{ background: #f6f8fa; }}
    code {{ background: #f6f8fa; padding: .1rem .25rem; }}
  </style>
</head>
<body>
  <h1>Project Intelligence Toolkit Graph</h1>
  <p>Local static export. No external scripts, fonts, tracking, or network access.</p>
  <h2>Nodes</h2>
  <table>
    <thead><tr><th>ID</th><th>Kind</th><th>Label</th><th>Source</th><th>Line</th></tr></thead>
    <tbody>{node_rows}</tbody>
  </table>
  <h2>Edges</h2>
  <table>
    <thead><tr><th>Source</th><th>Relation</th><th>Target</th></tr></thead>
    <tbody>{edge_rows}</tbody>
  </table>
</body>
</html>
"""
    target.write_text(content, encoding="utf-8")
    return target


def _node_row(node: dict) -> str:
    return (
        "<tr>"
        f"<td><code>{_e(node.get('id'))}</code></td>"
        f"<td>{_e(node.get('kind'))}</td>"
        f"<td>{_e(node.get('label'))}</td>"
        f"<td>{_e(node.get('source_file'))}</td>"
        f"<td>{_e(node.get('line'))}</td>"
        "</tr>"
    )


def _edge_row(edge: dict) -> str:
    return (
        "<tr>"
        f"<td><code>{_e(edge.get('source'))}</code></td>"
        f"<td>{_e(edge.get('relation'))}</td>"
        f"<td><code>{_e(edge.get('target'))}</code></td>"
        "</tr>"
    )


def _e(value: object) -> str:
    return html.escape("" if value is None else str(value), quote=True)
