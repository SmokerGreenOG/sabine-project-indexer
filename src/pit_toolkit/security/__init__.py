"""Project Intelligence Toolkit shared security module."""

from ._core import (
    SecurityError,
    MAX_FILE_BYTES,
    resolve_root,
    is_within,
    ensure_inside_root,
    resolve_safe_output_dir,
    validate_output_dir,
    safe_output_path,
    should_skip_hidden,
    read_text_limited,
)

__all__ = [
    "SecurityError", "MAX_FILE_BYTES", "resolve_root", "is_within",
    "ensure_inside_root", "resolve_safe_output_dir", "validate_output_dir",
    "safe_output_path", "should_skip_hidden", "read_text_limited",
]
