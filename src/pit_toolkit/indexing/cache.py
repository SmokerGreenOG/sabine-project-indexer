"""Incremental cache for project scans.

Stores file hashes in `<output-dir>/.pit-cache/index.json` so subsequent scans
can detect changed, unchanged, and deleted files. Enables "only changed files"
reports that highlight what's new or modified since the last scan.

The cache is stored **inside the output directory** (e.g., `psi-out/.pit-cache/`)
to respect the security principle of "no writes outside the output directory."
"""

from __future__ import annotations

import hashlib
import json
import os
import tempfile
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path

from .scanner import ScannedFile

CACHE_DIR_NAME = ".pit-cache"
CACHE_INDEX_NAME = "index.json"


@dataclass
class CacheEntry:
    """A single file's cached state."""

    path: str
    size: int
    sha256: str
    mtime: float  # modification time for quick checks


@dataclass
class CacheDiff:
    """Result of diffing current scan against cache."""

    unchanged: list[str]
    changed: list[str]
    deleted: list[str]
    total_before: int
    total_after: int


@dataclass
class CachedIndex:
    """Persistent cache of file hashes, stored inside the output directory.

    Location: ``<cache_dir>/.pit-cache/index.json``

    Use `load()` and `save()` to read/write from disk. Pass the **output
    directory** (e.g., ``psi-out/``) as ``cache_dir`` — not the project root.
    """

    cache_dir: str
    entries: dict[str, CacheEntry] = field(default_factory=dict)
    created_at: str = ""
    updated_at: str = ""
    _resolved: Path = field(default_factory=lambda: Path())

    def __post_init__(self) -> None:
        self._resolved = Path(self.cache_dir).resolve()

    @property
    def cache_path(self) -> Path:
        """Full path to the cache index file."""
        return self._resolved / CACHE_DIR_NAME / CACHE_INDEX_NAME

    @classmethod
    def load(cls, cache_dir: str | Path) -> CachedIndex:
        """Load cached index from ``<cache_dir>/.pit-cache/index.json``.

        Args:
            cache_dir: The **output directory** where ``.pit-cache/`` lives
                       (e.g., ``psi-out/`` or ``audit-out/``).

        Returns an empty ``CachedIndex`` if no cache exists yet.
        """
        resolved = Path(cache_dir).resolve()
        cache_path = resolved / CACHE_DIR_NAME / CACHE_INDEX_NAME
        if (cache_path.is_symlink() or cache_path.parent.is_symlink()
                or not cache_path.resolve().is_relative_to(resolved)):
            from ..security._core import SecurityError
            raise SecurityError("Unsafe index cache path")
        if not cache_path.exists():
            return cls(cache_dir=str(resolved))
        try:
            data = json.loads(cache_path.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, OSError):
            return cls(cache_dir=str(resolved))
        entries = {}
        for entry in data.get("entries", []):
            e = CacheEntry(**entry)
            entries[e.path] = e
        return cls(
            cache_dir=str(resolved),
            entries=entries,
            created_at=data.get("created_at", ""),
            updated_at=data.get("updated_at", ""),
        )

    def save(self) -> Path:
        """Write the cached index to ``.pit-cache/index.json`` inside *cache_dir*.

        Raises SecurityError if the cache directory is a symlink (prevents escape).
        """
        from ..security._core import SecurityError, is_within

        cache_dir = self._resolved / CACHE_DIR_NAME

        # Harden against symlink escape: if the cache dir already exists
        # and is a symlink, reject it.
        if cache_dir.is_symlink():
            raise SecurityError(f"refusing to write cache: {cache_dir} is a symlink")

        # If the cache dir exists (not a symlink), verify it's still inside
        # the output directory after resolution.
        if cache_dir.exists():
            resolved_cache = cache_dir.resolve()
            if not is_within(resolved_cache, self._resolved):
                raise SecurityError(f"cache directory escapes output dir: {cache_dir}")

        cache_dir.mkdir(parents=True, exist_ok=True)
        cache_path = cache_dir / CACHE_INDEX_NAME
        now = datetime.now(timezone.utc).isoformat()
        if not self.created_at:
            self.created_at = now
        self.updated_at = now
        data = {
            "schema": "project-intelligence-toolkit/cache-v1",
            "cache_dir": str(self.cache_dir),
            "created_at": self.created_at,
            "updated_at": self.updated_at,
            "entries": [
                {"path": e.path, "size": e.size, "sha256": e.sha256, "mtime": e.mtime}
                for e in sorted(self.entries.values(), key=lambda x: x.path)
            ],
        }
        fd, tmp = tempfile.mkstemp(dir=cache_dir)
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as out:
                json.dump(data, out, ensure_ascii=False, indent=2)
                out.write("\n")
                out.flush()
                os.fsync(out.fileno())
            os.replace(tmp, cache_path)
        finally:
            Path(tmp).unlink(missing_ok=True)
        return cache_path

    def update_from_scan(self, files: list[ScannedFile]) -> None:
        """Update cache entries from a scan result.

        Replaces all entries with current scan data, removing stale
        entries for files that no longer exist.
        """
        new_entries: dict[str, CacheEntry] = {}
        for f in files:
            sha = f.sha256 or hashlib.sha256(f.path.read_bytes()).hexdigest()
            new_entries[f.relative_path] = CacheEntry(
                path=f.relative_path,
                size=f.size,
                sha256=sha,
                mtime=f.mtime if f.sha256 else f.path.stat().st_mtime,
            )
        self.entries = new_entries

    def diff(self, files: list[ScannedFile]) -> CacheDiff:
        """Compare current scan files against cached entries.

        Returns lists of unchanged, changed, and deleted relative paths.
        """
        current_paths = {f.relative_path for f in files}
        cached_paths = set(self.entries.keys())

        deleted = sorted(cached_paths - current_paths)
        unchanged: list[str] = []
        changed: list[str] = []

        current_hashes = {
            f.relative_path: f.sha256 or hashlib.sha256(f.path.read_bytes()).hexdigest()
            for f in files
        }

        for rel_path in sorted(current_paths):
            cached = self.entries.get(rel_path)
            current_hash = current_hashes.get(rel_path, "")
            if cached and cached.sha256 == current_hash:
                unchanged.append(rel_path)
            else:
                changed.append(rel_path)

        return CacheDiff(
            unchanged=unchanged,
            changed=changed,
            deleted=deleted,
            total_before=len(cached_paths),
            total_after=len(current_paths),
        )


def write_changed_report(
    diff: CacheDiff,
    out_dir: Path,
    filename: str = "INCREMENTAL_REPORT.md",
) -> Path:
    """Write a report highlighting only what changed since the last scan.

    Uses safe_output_path() to prevent directory escape.
    """
    from ..security._core import safe_output_path

    target = safe_output_path(out_dir, filename)
    lines = [
        "# Incremental Scan Report",
        "",
        f"Generated: {datetime.now(timezone.utc).isoformat()}",
        "",
        f"- Previously cached: {diff.total_before} files",
        f"- Currently scanned: {diff.total_after} files",
        "",
        "## Changed Files",
        "",
    ]
    if diff.changed:
        for p in diff.changed:
            lines.append(f"- `{p}`")
    else:
        lines.append("(none)")

    lines.extend(["", "## Deleted Files", ""])
    if diff.deleted:
        for p in diff.deleted:
            lines.append(f"- `{p}`")
    else:
        lines.append("(none)")

    lines.extend(["", "## Unchanged Files", ""])
    if diff.unchanged:
        lines.append(f"({len(diff.unchanged)} files unchanged — skipped for brevity)")
    else:
        lines.append("(none)")

    lines.append("")
    if diff.changed or diff.deleted:
        lines.append("**Recommendation:** Read only the changed/deleted files listed above.")
    else:
        lines.append("**Recommendation:** No changes detected. Use previous scan results.")

    target.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return target
