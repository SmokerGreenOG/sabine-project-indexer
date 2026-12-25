from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from pit_toolkit.indexing.graph import build_graph, inspect_graph
from pit_toolkit.indexing.scanner import ScannedFile


def _file(relative_path: str, text: str) -> ScannedFile:
    path = Path(relative_path)
    return ScannedFile(
        path=path,
        relative_path=relative_path,
        size=len(text.encode("utf-8")),
        extension=path.suffix.lower(),
        text=text,
    )


class GraphTests(unittest.TestCase):
    def test_build_graph_from_python(self) -> None:
        files = [_file("app.py", "def hello():\n    return 'world'\n")]
        graph = build_graph(files)
        self.assertEqual(graph["schema"], "project-intelligence-toolkit/v1")
        self.assertIn("generated_at", graph)
        self.assertGreater(len(graph["nodes"]), 0)
        self.assertGreater(len(graph["edges"]), 0)

    def test_build_graph_from_markdown(self) -> None:
        files = [_file("readme.md", "# Title\n\n## Section\n")]
        graph = build_graph(files)
        headings = [n for n in graph["nodes"] if n.get("kind") == "heading"]
        self.assertEqual(len(headings), 2)

    def test_inspect_graph_returns_summary(self) -> None:
        files = [_file("app.py", "def hello():\n    pass\n")]
        graph = build_graph(files)
        summary = inspect_graph(graph)
        self.assertIn("nodes", summary)
        self.assertIn("edges", summary)
        self.assertIn("kinds", summary)

    def test_inspect_graph_with_json_write(self) -> None:
        from pit_toolkit.indexing.export_json import write_json, read_json
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "out"
            files = [_file("app.py", "def foo(): pass\n")]
            graph = build_graph(files)
            path = write_json(graph, out)
            self.assertTrue(path.exists())
            loaded = read_json(path)
            self.assertEqual(loaded["schema"], "project-intelligence-toolkit/v1")


if __name__ == "__main__":
    unittest.main()
