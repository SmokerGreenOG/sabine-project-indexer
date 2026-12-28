"""Use the last graph as a disposable symbol cache, never as executable data."""

from __future__ import annotations

import hashlib
import json
import os
import sys
import tempfile
from pathlib import Path

from .. import __version__
from ..security._core import SecurityError
from .cache import CACHE_DIR_NAME
from .export_json import parse_json
from .parser import file_node_id
from .scanner import ScannedFile

_FORMAT = f"symbols-v2/{__version__}/{sys.implementation.cache_tag}"


def _reference(out: Path) -> Path:
    path = out / CACHE_DIR_NAME / "graph.ref"
    if path.is_symlink() or path.parent.is_symlink() or path.resolve() != path:
        raise SecurityError("Unsafe graph reference path")
    return path


def _signature(text: str, hashes: dict) -> str:
    digest = hashlib.sha256(text.encode("utf-8"))
    digest.update(json.dumps([_FORMAT, hashes], sort_keys=True).encode("utf-8"))
    return digest.hexdigest()


def record_graph(out: Path, text: str, files: list[ScannedFile]) -> None:
    """Bind the exact graph to its input digests independently of index.json."""
    ref = _reference(out)
    ref.parent.mkdir(exist_ok=True)
    hashes = {f.relative_path: f.sha256 for f in files if f.sha256}
    fd, tmp = tempfile.mkstemp(dir=ref.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as stream:
            json.dump([_signature(text, hashes), hashes], stream)
        os.replace(tmp, ref)
    finally:
        Path(tmp).unlink(missing_ok=True)


def reusable_symbols(out: Path, files: list[ScannedFile], *, unchanged=None) -> dict:
    """Rebuild on a cold start, incompatible parser, interrupted write or corruption."""
    ref = _reference(out)
    graph = out / "graph.json"
    try:
        if not ref.is_file() or graph.is_symlink() or not graph.is_file():
            return {}
        signature, hashes = json.loads(ref.read_text("utf-8"))
        text = graph.read_text("utf-8")
        if not isinstance(hashes, dict) or signature != _signature(text, hashes):
            return {}
        parsed = parse_json(text)
        reused = {f.relative_path: ([], [], []) for f in files
                  if f.sha256 and f.sha256 == hashes.get(f.relative_path)}
        if unchanged is not None and len(reused) == len(files) == len(hashes):
            unchanged.append(parsed)
            return reused
        sources = {file_node_id(path): path for path in reused}
        for node in parsed["nodes"]:
            path = node["source_file"]
            if path in reused and node["kind"] == "file":
                reused[path][2].extend(node.get("references", []))
            elif path in reused:
                reused[path][0].append(node)
        for edge in parsed["edges"]:
            path = sources.get(edge["source"])
            if path is not None and edge["relation"] != "depends_on":
                reused[path][1].append(edge)
        return reused
    except (OSError, ValueError, TypeError, KeyError, AttributeError, RecursionError):
        return {}
