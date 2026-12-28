"""Project Intelligence Toolkit CLI: project-intelligence (alias: pit)."""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
from pathlib import Path

from . import __version__
from .indexing.scanner import (
    ALLOWED_EXTENSIONS,
    SKIPPED_DIRS,
    DEFAULT_MAX_FILES,
    DEFAULT_MAX_TOTAL_BYTES,
    _ignored,
    _load_ignore_patterns,
    scan_with_stats,
)
from .indexing.graph import build_graph, inspect_graph
from .indexing.reuse import reusable_symbols
from .indexing.export_json import write_json, read_json
from .indexing.export_markdown import write_report
from .indexing.export_html import write_html
from .indexing.export_llm import write_llm_context
from .indexing.cache import CachedIndex, write_changed_report
from .audit._auditor import run_combined_audit
from .prompt_efficiency._optimizer import PromptOptimizer
from .security._core import (
    SecurityError,
    resolve_safe_output_dir,
    safe_output_path,
)


def main(argv: list[str] | None = None) -> int:
    parser = _parser()
    args = parser.parse_args(argv)
    try:
        return args.func(args)
    except SecurityError as exc:
        print(f"security error: {exc}", file=sys.stderr)
        return 2
    except (OSError, ValueError, json.JSONDecodeError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="project-intelligence",
        description="Project Intelligence Toolkit: local-only modular suite for structure indexing and prompt efficiency analysis",
    )
    parser.add_argument(
        "--version", action="version", version=f"project-intelligence {__version__}"
    )
    sub = parser.add_subparsers(dest="command", required=True)

    # ---- index ----
    index_p = sub.add_parser("index", help="index project structure and build graph")
    index_p.add_argument("--extended", action="store_true", help="Include Lua, C/C++, Rust, SQL, XML, HTML and CSS")
    index_p.add_argument("path", nargs="?", default=".", help="project path (default: .)")
    index_p.add_argument(
        "--out", "-o", default="psi-out", help="output directory (default: psi-out)"
    )
    index_p.add_argument(
        "--max-files",
        type=int,
        default=DEFAULT_MAX_FILES,
        help=f"max files to scan (default: {DEFAULT_MAX_FILES})",
    )
    index_p.add_argument(
        "--max-bytes",
        type=int,
        default=DEFAULT_MAX_TOTAL_BYTES,
        help=f"max total bytes across scanned files (default: {DEFAULT_MAX_TOTAL_BYTES})",
    )
    index_p.add_argument(
        "--llm-context",
        action="store_true",
        default=True,
        help="generate LLM_CONTEXT.md (default: true)",
    )
    index_p.add_argument(
        "--no-cache",
        action="store_true",
        help="skip incremental cache (stored in output dir/.pit-cache/)",
    )
    index_p.set_defaults(func=_cmd_index)

    # ---- watch ----
    watch_p = sub.add_parser(
        "watch", help="keep the project index current after local file changes"
    )
    watch_p.add_argument("path", nargs="?", default=".", help="project path (default: .)")
    watch_p.add_argument(
        "--out", "-o", default="psi-out", help="output directory (default: psi-out)"
    )
    watch_p.add_argument(
        "--interval", type=float, default=2.0, help="poll interval in seconds (default: 2)"
    )
    watch_p.add_argument(
        "--debounce", type=float, default=5.0,
        help="seconds files must be stable before indexing (default: 5)",
    )
    watch_p.add_argument(
        "--max-files", type=int, default=DEFAULT_MAX_FILES,
        help=f"max files to scan (default: {DEFAULT_MAX_FILES})",
    )
    watch_p.add_argument(
        "--max-bytes", type=int, default=DEFAULT_MAX_TOTAL_BYTES,
        help=f"max total bytes across scanned files (default: {DEFAULT_MAX_TOTAL_BYTES})",
    )
    watch_p.add_argument(
        "--no-initial", action="store_true", help="wait for a change before the first index"
    )
    watch_p.add_argument(
        "--max-updates", type=int, default=0,
        help=argparse.SUPPRESS,
    )
    watch_p.set_defaults(func=_cmd_watch, llm_context=True, no_cache=False)

    # ---- prompts ----
    prompts_p = sub.add_parser("prompts", help="analyze prompt efficiency in project files")
    prompts_p.add_argument("path", nargs="?", default=".", help="project path (default: .)")
    prompts_p.add_argument(
        "--out", "-o", default="prompt-out", help="output directory (default: prompt-out)"
    )
    prompts_p.add_argument(
        "--include-prompt-text",
        action="store_true",
        help="include redacted prompt excerpts in output (default: off)",
    )
    prompts_p.set_defaults(func=_cmd_prompts)

    # ---- audit ----
    audit_p = sub.add_parser("audit", help="run combined audit (index + prompt analysis)")
    audit_p.add_argument("path", nargs="?", default=".", help="project path (default: .)")
    audit_p.add_argument(
        "--out", "-o", default="audit-out", help="output directory (default: audit-out)"
    )
    audit_p.add_argument(
        "--max-files",
        type=int,
        default=DEFAULT_MAX_FILES,
        help=f"max files to scan (default: {DEFAULT_MAX_FILES})",
    )
    audit_p.add_argument(
        "--max-bytes",
        type=int,
        default=DEFAULT_MAX_TOTAL_BYTES,
        help=f"max total bytes across scanned files (default: {DEFAULT_MAX_TOTAL_BYTES})",
    )
    audit_p.add_argument(
        "--no-cache", action="store_true", help="skip incremental cache (.pit-cache)"
    )
    audit_p.set_defaults(func=_cmd_audit)

    # ---- inspect ----
    inspect_p = sub.add_parser("inspect", help="inspect a graph.json file")
    inspect_p.add_argument("graph_json", help="path to graph.json")
    inspect_p.set_defaults(func=_cmd_inspect)

    # ---- doctor ----
    doctor_p = sub.add_parser("doctor", help="report local-only security posture")
    doctor_p.set_defaults(func=_cmd_doctor)

    return parser


def _cmd_index(args: argparse.Namespace) -> int:
    return index_project(args)


def index_project(args: argparse.Namespace, *, snapshot=None, on_graph=None) -> int:
    """Optionally pass validated per-run digests and the graph to a local consumer."""
    out_dir = resolve_safe_output_dir(args.out)
    result = scan_with_stats(
        args.path,
        extended=getattr(args, "extended", False), snapshot=snapshot,
        max_files=args.max_files,
        max_total_bytes=args.max_bytes,
    )
    use_cache = not getattr(args, "no_cache", False)
    cache = CachedIndex.load(out_dir) if use_cache else None
    unchanged = []
    reused = reusable_symbols(out_dir, result.files, unchanged=unchanged) if use_cache else {}
    graph = unchanged[0] if unchanged else build_graph(result.files, reused=reused)
    print(f"reused symbol parses: {len(reused)}/{len(result.files)}")
    if unchanged:
        graph_path = out_dir / "graph.json"
        print("reused verified graph")
    else:
        graph_path = write_json(graph, out_dir, files=result.files if use_cache else None,
                                compact=on_graph is not None)
    if on_graph is not None:
        on_graph(graph)
    report_path = write_report(graph, out_dir)
    html_path = write_html(graph, out_dir / "graph.html")

    print(f"built graph: {graph_path}")
    print(f"wrote report: {report_path}")
    print(f"wrote html: {html_path}")
    _print_scan_stats(result.stats)

    # LLM context
    if getattr(args, "llm_context", True):
        llm_path = write_llm_context(graph, result.stats, out_dir)
        print(f"wrote LLM context: {llm_path}")

    # Incremental cache (stored inside the output directory)
    if cache is not None:
        # Diff BEFORE updating to detect what changed
        diff = cache.diff(result.files)
        cache.update_from_scan(result.files)
        cache_path = cache.save()
        print(f"updated cache: {cache_path}")

        incr_path = write_changed_report(diff, out_dir)
        print(f"wrote incremental report: {incr_path}")
        if not diff.changed and not diff.deleted:
            print("incremental: no changes detected since last scan")

    return 0


def _watch_signature(root_path: str | os.PathLike[str]) -> tuple[tuple[str, int, int], ...]:
    """Return a cheap local snapshot without reading or parsing file contents."""
    root = Path(root_path).expanduser().resolve()
    patterns = _load_ignore_patterns(root)
    entries: list[tuple[str, int, int]] = []
    for current, dirnames, filenames in os.walk(root, followlinks=False):
        current_path = Path(current)
        safe_dirs: list[str] = []
        for dirname in dirnames:
            candidate = current_path / dirname
            relative = candidate.relative_to(root).as_posix()
            if dirname in SKIPPED_DIRS or dirname.startswith("."):
                continue
            if candidate.is_symlink() or _ignored(relative + "/", patterns):
                continue
            safe_dirs.append(dirname)
        dirnames[:] = safe_dirs
        for filename in filenames:
            path = current_path / filename
            relative = path.relative_to(root).as_posix()
            if filename.startswith(".") or path.suffix.lower() not in ALLOWED_EXTENSIONS:
                continue
            if path.is_symlink() or _ignored(relative, patterns):
                continue
            try:
                stat = path.stat()
                entries.append((relative, stat.st_mtime_ns, stat.st_size))
            except OSError:
                continue
    return tuple(sorted(entries))


def _cmd_watch(args: argparse.Namespace) -> int:
    if args.interval <= 0 or args.debounce < 0:
        raise ValueError("--interval must be greater than 0 and --debounce cannot be negative")
    if args.max_updates < 0:
        raise ValueError("--max-updates cannot be negative")

    root = Path(args.path).expanduser().resolve()
    updates = 0
    print(f"watching: {root}")
    print(f"poll interval: {args.interval:g}s; debounce: {args.debounce:g}s")

    if not args.no_initial:
        rc = _cmd_index(args)
        if rc:
            return rc
        updates += 1
        if args.max_updates and updates >= args.max_updates:
            return 0

    previous = _watch_signature(root)
    changed_at: float | None = None
    try:
        while True:
            time.sleep(args.interval)
            current = _watch_signature(root)
            if current != previous:
                previous = current
                changed_at = time.monotonic()
                print("change detected; waiting for files to become stable...")
                continue
            if changed_at is not None and time.monotonic() - changed_at >= args.debounce:
                print("files stable; updating index")
                rc = _cmd_index(args)
                if rc:
                    return rc
                updates += 1
                previous = _watch_signature(root)
                changed_at = None
                if args.max_updates and updates >= args.max_updates:
                    return 0
    except KeyboardInterrupt:
        print("watch stopped")
        return 0


def _cmd_prompts(args: argparse.Namespace) -> int:
    out_dir = resolve_safe_output_dir(args.out)
    out_dir.mkdir(parents=True, exist_ok=True)

    optimizer = PromptOptimizer(
        args.path, min_tokens=5, include_prompt_text=getattr(args, "include_prompt_text", False)
    )
    optimizer.run()

    data = optimizer.to_dict()
    json_path = safe_output_path(out_dir, "prompt_efficiency.json")
    json_path.write_text(
        json.dumps(data, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )

    # Write markdown report
    s = data["summary"]
    lines = [
        "# Project Intelligence Toolkit — Prompt Efficiency Report",
        "",
        "## Summary",
        f"- Total findings: {s['total_findings']}",
        f"- High severity: {s['high']}",
        f"- Medium severity: {s['medium']}",
        f"- Low severity: {s['low']}",
        f"- Info: {s['info']}",
        "",
    ]
    for severity in ("high", "medium", "low"):
        sev_findings = [f for f in data["findings"] if f.get("severity") == severity]
        if sev_findings:
            lines.append(f"## {severity.title()} Severity Findings")
            lines.append("")
            for f in sev_findings:
                lines.append(f"- **{f['file']}:{f['line']}** ({f.get('category', '?')})")
                for issue in f.get("issues", []):
                    lines.append(f"  - Issue: {issue}")
                for sug in f.get("suggestions", []):
                    lines.append(f"  - Suggestion: {sug}")
                lines.append("")

    report_path = safe_output_path(out_dir, "PROMPT_EFFICIENCY_REPORT.md")
    report_path.write_text("\n".join(lines) + "\n", encoding="utf-8")

    print(f"wrote prompt efficiency JSON: {json_path}")
    print(f"wrote prompt efficiency report: {report_path}")
    print(
        f"total findings: {s['total_findings']} (high: {s['high']}, medium: {s['medium']}, low: {s['low']}, info: {s['info']})"
    )
    return 0


def _cmd_audit(args: argparse.Namespace) -> int:
    summary = run_combined_audit(
        args.path,
        args.out,
        max_files=args.max_files,
        max_total_bytes=args.max_bytes,
        use_cache=not getattr(args, "no_cache", False),
    )
    print(f"combined audit complete -> {summary['output_dir']}")
    for name, fpath in summary["files"].items():
        print(f"  {name}: {fpath}")
    _print_scan_stats(summary["scan_stats"])
    return 0


def _cmd_inspect(args: argparse.Namespace) -> int:
    summary = inspect_graph(read_json(args.graph_json))
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    return 0


def _cmd_doctor(_args: argparse.Namespace) -> int:
    print("Project Intelligence Toolkit doctor")
    print("- core network: disabled")
    print("- subprocess usage: disabled")
    print("- local file watcher: available via 'project-intelligence watch'")
    print("- LLM/API clients: not implemented")
    print("- default symlink policy: do not follow")
    print("- runtime dependencies: none (stdlib only)")
    return 0


def _print_scan_stats(stats: dict[str, int]) -> None:
    print("scan stats:")
    for key in sorted(stats):
        print(f"- {key.replace('_', ' ')}: {stats[key]}")


if __name__ == "__main__":
    raise SystemExit(main())
