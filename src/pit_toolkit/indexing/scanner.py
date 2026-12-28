from __future__ import annotations

import fnmatch
import hashlib
import os
from dataclasses import dataclass
from pathlib import Path

from ..security._core import MAX_FILE_BYTES, read_text_limited, resolve_root

EXTENDED = {".lua", ".cpp", ".cc", ".hpp", ".h", ".c", ".rs", ".sql", ".xml", ".html", ".css"}

ALLOWED_EXTENSIONS = {
    ".py",
    ".js",
    ".jsx",
    ".ts",
    ".tsx",
    ".md",
    ".rst",
    ".txt",
    ".json",
    ".toml",
    ".yaml",
    ".yml",
}

SKIPPED_DIRS = {
    ".git",
    "__pycache__",
    ".pytest_cache",
    ".mypy_cache",
    ".ruff_cache",
    ".pit-cache",
    "dist",
    "build",
    "node_modules",
    "psi-out",
    "prompt-out",
    "audit-out",
    "structure-index",
    "graphify-out",
}

# Scan limits — prevent massive projects from producing enormous outputs
DEFAULT_MAX_FILES = 5000
DEFAULT_MAX_TOTAL_BYTES = 500_000_000  # 500 MB


@dataclass(frozen=True)
class ScannedFile:
    path: Path
    relative_path: str
    size: int
    extension: str
    text: str
    sha256: str = ""
    mtime: float = 0.0


@dataclass(frozen=True)
class ScanResult:
    files: list[ScannedFile]
    stats: dict[str, int]


def _load_ignore_patterns(root: Path) -> list[str]:
    patterns: list[str] = []
    psi = root / ".psiignore"
    if psi.exists() and psi.is_file():
        text = read_text_limited(psi, max_bytes=100_000)
        if text:
            for raw in text.splitlines():
                line = raw.strip()
                if not line or line.startswith("#"):
                    continue
                patterns.append(line)
    else:
        legacy = root / ".graphifyignore"
        if legacy.exists() and legacy.is_file():
            text = read_text_limited(legacy, max_bytes=100_000)
            if text:
                for raw in text.splitlines():
                    line = raw.strip()
                    if not line or line.startswith("#"):
                        continue
                    patterns.append(line)
    git = root / ".gitignore"
    if git.exists() and git.is_file():
        text = read_text_limited(git, max_bytes=100_000)
        if text:
            for raw in text.splitlines():
                line = raw.strip()
                if not line or line.startswith("#"):
                    continue
                patterns.append(line)
    return patterns


def _ignored(relative: str, patterns: list[str]) -> bool:
    normalized = relative.replace("\\", "/")
    for pattern in patterns:
        pat = pattern.replace("\\", "/")
        if pat.endswith("/") and normalized.startswith(pat.rstrip("/") + "/"):
            return True
        if fnmatch.fnmatch(normalized, pat) or fnmatch.fnmatch(Path(normalized).name, pat):
            return True
    return False


def scan(
    root_path: str | os.PathLike[str],
    *,
    max_file_bytes: int = MAX_FILE_BYTES,
    max_files: int = DEFAULT_MAX_FILES,
    max_total_bytes: int = DEFAULT_MAX_TOTAL_BYTES,
) -> list[ScannedFile]:
    return scan_with_stats(
        root_path,
        max_file_bytes=max_file_bytes,
        max_files=max_files,
        max_total_bytes=max_total_bytes,
    ).files


def scan_with_stats(
    root_path: str | os.PathLike[str],
    *,
    max_file_bytes: int = MAX_FILE_BYTES,
    max_files: int = DEFAULT_MAX_FILES,
    max_total_bytes: int = DEFAULT_MAX_TOTAL_BYTES,
    extended: bool = False,
    snapshot: dict | None = None,
) -> ScanResult:
    root = resolve_root(root_path)
    extensions = ALLOWED_EXTENSIONS | EXTENDED if extended else ALLOWED_EXTENSIONS
    patterns = _load_ignore_patterns(root)
    files: list[ScannedFile] = []
    total_bytes: int = 0
    stats: dict[str, int] = {
        "scanned": 0,
        "skipped_hidden": 0,
        "skipped_system_dir": 0,
        "skipped_ignored": 0,
        "skipped_too_large": 0,
        "skipped_binary": 0,
        "skipped_symlink": 0,
        "skipped_unsupported_extension": 0,
        "skipped_error": 0,
        "skipped_limit_files": 0,
        "skipped_limit_bytes": 0,
    }

    for current, dirnames, filenames in os.walk(root, followlinks=False):
        current_path = Path(current)
        safe_dirs: list[str] = []
        for dirname in dirnames:
            candidate = current_path / dirname
            relative = candidate.relative_to(root).as_posix()
            if dirname in SKIPPED_DIRS:
                stats["skipped_system_dir"] += 1
                continue
            if dirname.startswith("."):
                stats["skipped_hidden"] += 1
                continue
            if _ignored(relative + "/", patterns):
                stats["skipped_ignored"] += 1
                continue
            if candidate.is_symlink() or _is_junction(candidate):
                stats["skipped_symlink"] += 1
                continue
            safe_dirs.append(dirname)
        dirnames[:] = safe_dirs

        for filename in filenames:
            path = current_path / filename
            try:
                relative = path.relative_to(root).as_posix()
            except ValueError:
                stats["skipped_error"] += 1
                continue
            if filename.startswith("."):
                stats["skipped_hidden"] += 1
                continue
            if _ignored(relative, patterns):
                stats["skipped_ignored"] += 1
                continue
            if path.suffix.lower() not in extensions:
                stats["skipped_unsupported_extension"] += 1
                continue
            if path.is_symlink():
                stats["skipped_symlink"] += 1
                continue
            try:
                # resolve_root already canonicalized the root for this scan.
                resolved = path.resolve(strict=True)
                resolved.relative_to(root)
                info = resolved.stat()
                size = info.st_size
            except (OSError, ValueError):
                stats["skipped_error"] += 1
                continue
            if size > max_file_bytes:
                stats["skipped_too_large"] += 1
                continue
            # Enforce scan limits after file validation
            if len(files) >= max_files:
                stats["skipped_limit_files"] += 1
                continue
            if total_bytes + size > max_total_bytes:
                stats["skipped_limit_bytes"] += 1
                continue
            try:
                with resolved.open("rb") as stream:
                    data = stream.read(size + 1)
                    after = os.fstat(stream.fileno())
                if (len(data) != size or after.st_mtime_ns != info.st_mtime_ns
                        or not os.path.samestat(info, after)):
                    stats["skipped_error"] += 1
                    continue
            except OSError:
                stats["skipped_error"] += 1
                continue
            text, skip_reason = _decode_text(data)
            if text is None:
                stats[skip_reason] += 1
                continue
            stats["scanned"] += 1
            files.append(
                ScannedFile(
                    path=resolved,
                    relative_path=relative,
                    size=size,
                    extension=resolved.suffix.lower(),
                    text=text,
                    sha256=hashlib.sha256(data).hexdigest(),
                    mtime=info.st_mtime,
                )
            )
            if snapshot is not None and info.st_nlink == 1 and resolved == path:
                snapshot[relative] = (info, b"\x00" in data[:1024], files[-1].sha256)
            total_bytes += size

    return ScanResult(files=sorted(files, key=lambda item: item.relative_path), stats=stats)


def _decode_text(data: bytes) -> tuple[str | None, str]:
    if data.startswith((b"\xff\xfe", b"\xfe\xff")):
        try:
            return data.decode("utf-16"), ""
        except UnicodeDecodeError:
            return None, "skipped_binary"
    if b"\x00" in data:
        return None, "skipped_binary"
    for encoding in ("utf-8", "utf-16"):
        try:
            return data.decode(encoding), ""
        except UnicodeDecodeError:
            continue
    return data.decode("utf-8", errors="replace"), ""

def _is_junction(path: Path) -> bool:
    """Also skip directory reparse points on Windows before Python 3.12."""
    if os.name != "nt":
        return False
    import stat
    try:
        return bool(path.lstat().st_file_attributes & stat.FILE_ATTRIBUTE_REPARSE_POINT)
    except OSError:
        return True
