from __future__ import annotations

import unittest
from pathlib import Path

from pit_toolkit.indexing.parser import file_node_id, parse_symbols
from pit_toolkit.indexing.scanner import ScannedFile


class ParserTests(unittest.TestCase):
    def test_python_syntax_error_returns_no_symbols(self) -> None:
        nodes, edges = parse_symbols(_file("bad.py", "def broken(:\n"))
        self.assertEqual(nodes, [])
        self.assertEqual(edges, [])

    def test_python_async_function_and_from_import(self) -> None:
        nodes, edges = parse_symbols(
            _file("worker.py", "from pathlib import Path\n\nasync def run():\n    pass\n")
        )
        self.assertIn("run", {node["label"] for node in nodes})
        self.assertIn("external:python:pathlib", {edge["target"] for edge in edges})

    def test_python_nested_class_and_function_are_reported(self) -> None:
        text = "class Outer:\n    def method(self):\n        def inner():\n            return 1\n"
        nodes, _edges = parse_symbols(_file("nested.py", text))
        self.assertEqual({"Outer", "method", "inner"}, {node["label"] for node in nodes})

    def test_javascript_import_and_exported_function(self) -> None:
        nodes, edges = parse_symbols(
            _file("app.js", "import x from 'pkg';\nexport function start() {}\n")
        )
        self.assertIn("start", {node["label"] for node in nodes})
        self.assertIn("external:js:pkg", {edge["target"] for edge in edges})

    def test_javascript_arrow_function_with_parentheses(self) -> None:
        nodes, _edges = parse_symbols(_file("app.js", "const handle = (value) => value;\n"))
        self.assertEqual(["handle"], [node["label"] for node in nodes])

    def test_typescript_class_symbol(self) -> None:
        nodes, _edges = parse_symbols(_file("view.ts", "class Screen {}\n"))
        self.assertEqual(["Screen"], [node["label"] for node in nodes])

    def test_markdown_headings_are_reported(self) -> None:
        nodes, _edges = parse_symbols(_file("README.md", "# Title\n\n## Details\n"))
        self.assertEqual(["Title", "Details"], [node["label"] for node in nodes])

    def test_file_node_id_normalizes_windows_separators(self) -> None:
        self.assertEqual(file_node_id("src\\app.py"), "file:src/app.py")


def _file(relative_path: str, text: str) -> ScannedFile:
    path = Path(relative_path)
    return ScannedFile(
        path=path,
        relative_path=relative_path,
        size=len(text.encode("utf-8")),
        extension=path.suffix.lower(),
        text=text,
    )


if __name__ == "__main__":
    unittest.main()
