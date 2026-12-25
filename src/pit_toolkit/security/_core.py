from __future__ import annotations

import os
from pathlib import Path

MAX_FILE_BYTES = 1_000_000

_BLOCKED_OUTPUT_NAMES = {
    ".aws",
    ".azure",
    ".claude",
    ".codex",
    ".config",
    ".gemini",
    ".gnupg",
    ".hermes",
    ".kube",
    ".ssh",
    "appdata",
    "program files",
    "program files (x86)",
    "system32",
    "windows",
}


class SecurityError(ValueError):
    """Raised when a path or file violates the local-only security policy."""


def resolve_root(path: str | os.PathLike[str]) -> Path:
    root = Path(path).expanduser().resolve()
    if not root.exists():
        raise SecurityError(f"path does not exist: {root}")
    if not root.is_dir():
        raise SecurityError(f"path is not a directory: {root}")
    return root


def is_within(path: Path, root: Path) -> bool:
    try:
        path.resolve().relative_to(root.resolve())
        return True
    except ValueError:
        return False


def ensure_inside_root(path: Path, root: Path, label: str = "path") -> Path:
    resolved = path.resolve()
    if not is_within(resolved, root):
        raise SecurityError(f"{label} escapes root: {path}")
    return resolved


def resolve_safe_output_dir(path: str | os.PathLike[str]) -> Path:
    out = Path(path).expanduser().resolve()
    parts = {part.lower() for part in out.parts}
    blocked = sorted(parts & _BLOCKED_OUTPUT_NAMES)
    if blocked:
        raise SecurityError(f"refusing to write into protected config path: {blocked[0]}")
    return out


def validate_output_dir(path: str | os.PathLike[str]) -> Path:
    """Backward-compatible alias for resolve_safe_output_dir()."""
    return resolve_safe_output_dir(path)


def safe_output_path(out_dir: Path, name: str) -> Path:
    if Path(name).is_absolute() or ".." in Path(name).parts:
        raise SecurityError(f"unsafe output name: {name}")
    target = (out_dir / name).resolve()
    if not is_within(target, out_dir):
        raise SecurityError(f"output path escapes output directory: {name}")
    return target


def should_skip_hidden(path: Path, root: Path) -> bool:
    try:
        rel = path.relative_to(root)
    except ValueError:
        return True
    return any(
        part.startswith(".")
        for part in rel.parts
        if part not in {".gitignore", ".graphifyignore", ".psiignore"}
    )


def read_text_limited(path: Path, max_bytes: int = MAX_FILE_BYTES) -> str | None:
    try:
        size = path.stat().st_size
    except OSError:
        return None
    if size > max_bytes:
        return None
    data = path.read_bytes()
    if data.startswith((b"\xff\xfe", b"\xfe\xff")):
        try:
            return data.decode("utf-16")
        except UnicodeDecodeError:
            return None
    if b"\x00" in data:
        return None
    for encoding in ("utf-8", "utf-16"):
        try:
            return data.decode(encoding)
        except UnicodeDecodeError:
            continue
    return data.decode("utf-8", errors="replace")
