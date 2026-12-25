"""Project Intelligence Toolkit — Indexing module.

Provides local-only project structure scanning, parsing, graph building,
importance scoring, incremental caching, and export.
"""

from .scanner import (
    scan,
    scan_with_stats,
    ScannedFile,
    ScanResult,
    DEFAULT_MAX_FILES,
    DEFAULT_MAX_TOTAL_BYTES,
)
from .parser import parse_symbols, file_node_id
from .graph import build_graph, inspect_graph
from .export_json import write_json, read_json
from .export_markdown import write_report
from .export_html import write_html
from .export_llm import write_llm_context
from .cache import CachedIndex, CacheDiff, CacheEntry, write_changed_report
from .scoring import score_importance, rank_files, label_for_score

__all__ = [
    "scan", "scan_with_stats", "ScannedFile", "ScanResult",
    "DEFAULT_MAX_FILES", "DEFAULT_MAX_TOTAL_BYTES", "parse_symbols",
    "file_node_id", "build_graph", "inspect_graph", "write_json",
    "read_json", "write_report", "write_html", "write_llm_context",
    "CachedIndex", "CacheDiff", "CacheEntry", "write_changed_report",
    "score_importance", "rank_files", "label_for_score",
]
