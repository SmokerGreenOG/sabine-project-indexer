"""Check the statement traversal against the complete standard AST walk."""

import ast

from pit_toolkit.indexing.parser import parse_symbols
from pit_toolkit.indexing.scanner import ScannedFile


def test_nested_statement_order(tmp_path):
    text = """
import outer
@decorator(lambda v: v + 2)
class A:
    async def work(self):
        try:
            from alpha.child import name
        except ValueError:
            def recover():
                import backup
        match self:
            case _ if check(1 + 2):
                class Inner:
                    import beta
def another():
    items = [i for i in range(20) if i > 0]
    if items:
        import gamma
"""
    file = ScannedFile(tmp_path / "test.py", "test.py", len(text), ".py", text)
    nodes, edges = parse_symbols(file)
    tree = list(ast.walk(ast.parse(text)))
    definitions = [(item.name, item.lineno) for item in tree
                   if isinstance(item, (ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef))]
    assert [(node["label"], node["line"]) for node in nodes] == definitions
    imports = [item.module if isinstance(item, ast.ImportFrom) else item.names[0].name
               for item in tree if isinstance(item, (ast.Import, ast.ImportFrom))]
    assert [edge["target"] for edge in edges if edge["relation"] == "imports"] == [
        "external:python:" + name.split(".")[0] for name in imports
    ]
