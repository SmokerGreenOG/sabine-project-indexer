"""Regression tests for file-scoped graph reuse."""

import json
import os

import pytest

from pit_toolkit.cli import main
from pit_toolkit.indexing import graph, reuse


def index(root, *args):
    assert main(["index", str(root), "-o", str(root / "psi-out"), *args]) == 0
    data = json.loads((root / "psi-out" / "graph.json").read_text("utf-8"))
    data.pop("generated_at")
    return data


def track(monkeypatch):
    calls = []
    original = graph.parse_symbols

    def counted(file):
        calls.append(file.relative_path)
        return original(file)

    monkeypatch.setattr(graph, "parse_symbols", counted)
    return calls


def test_reuse_matches_full_rebuild(tmp_path, monkeypatch):
    source = tmp_path / "demo.py"
    source.write_text("import sys\ndef old(): pass")
    (tmp_path / "app.ts").write_text("import x from 'y'; function launch() {}")
    (tmp_path / "guide.md").write_text("# Title")
    (tmp_path / "other.py").write_text("class Keep: pass")
    first = index(tmp_path)
    calls = track(monkeypatch)
    assert index(tmp_path) == first
    assert calls == []

    stamp = source.stat().st_mtime_ns
    source.write_text("import sys\ndef new(): pass")
    os.utime(source, ns=(stamp, stamp))
    (tmp_path / "guide.md").unlink()
    (tmp_path / "app.ts").rename(tmp_path / "moved.ts")
    changed = index(tmp_path)
    assert calls == ["demo.py", "moved.ts"]
    assert changed == index(tmp_path, "--no-cache")
    assert calls[-3:] == ["demo.py", "moved.ts", "other.py"]


@pytest.mark.parametrize("damage", ["graph", "reference", "parser"])
def test_invalid_reuse_falls_back_to_parser(tmp_path, monkeypatch, damage):
    (tmp_path / "source.py").write_text("def hello(): pass")
    expected = index(tmp_path)
    folder = tmp_path / "psi-out"
    if damage == "graph":
        path = folder / "graph.json"
        path.write_text(path.read_text("utf-8").replace("hello", "other"), encoding="utf-8")
    elif damage == "reference":
        (folder / ".pit-cache" / "graph.ref").write_text("[")
    else:
        monkeypatch.setattr(reuse, "_FORMAT", "incompatible-parser")
    calls = track(monkeypatch)
    assert index(tmp_path) == expected
    assert calls == ["source.py"]
