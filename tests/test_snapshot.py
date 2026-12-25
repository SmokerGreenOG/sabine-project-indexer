import hashlib
import os

import pytest

from pit_toolkit.cli import main
from pit_toolkit.indexing.cache import CachedIndex
from pit_toolkit.indexing.scanner import scan


def test_cache_uses_original_bytes(tmp_path):
    source = tmp_path / "source.py"
    raw = "# test".encode("utf-16")
    source.write_bytes(raw)
    files = scan(tmp_path)
    source.unlink()
    cache = CachedIndex(tmp_path)
    cache.update_from_scan(files)
    assert cache.entries["source.py"].sha256 == hashlib.sha256(raw).hexdigest()
    assert cache.diff(files).unchanged == ["source.py"]
    assert cache.diff([]).deleted == ["source.py"]


def test_failed_replace_preserves_index(tmp_path, monkeypatch):
    cache = CachedIndex(tmp_path)
    original = cache.save().read_bytes()

    def fail(*args):
        raise OSError("write failed")

    monkeypatch.setattr(os, "replace", fail)
    with pytest.raises(OSError):
        cache.save()
    assert cache.cache_path.read_bytes() == original
    assert list(cache.cache_path.parent.iterdir()) == [cache.cache_path]


def test_no_change_refreshes_report(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    source = tmp_path / "source.py"
    source.write_text("x=1")
    assert main(["index", "."]) == 0
    report = tmp_path / "psi-out/INCREMENTAL_REPORT.md"
    assert "source.py" in report.read_text(encoding="utf-8")
    assert main(["index", "."]) == 0
    assert "No changes detected" in report.read_text(encoding="utf-8")
    stamp = source.stat().st_mtime_ns
    source.write_text("x=2")
    os.utime(source, ns=(stamp, stamp))
    assert main(["index", "."]) == 0
    assert "source.py" in report.read_text(encoding="utf-8")
