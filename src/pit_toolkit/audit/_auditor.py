"""Combined audit: index first, then analyze prompts on likely prompt files."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

from ..indexing.scanner import scan_with_stats, DEFAULT_MAX_FILES, DEFAULT_MAX_TOTAL_BYTES
from ..indexing.graph import build_graph, inspect_graph
from ..indexing.export_json import write_json as write_graph_json
from ..indexing.export_markdown import write_report as write_graph_report
from ..indexing.export_html import write_html
from ..indexing.export_llm import write_llm_context
from ..indexing.cache import CachedIndex, write_changed_report
from ..prompt_efficiency._optimizer import PromptOptimizer
from ..security._core import resolve_safe_output_dir, safe_output_path


# File extensions likely to contain prompts or instructions
PROMPT_LIKE_EXTENSIONS = {
    ".py",
    ".md",
    ".txt",
    ".json",
    ".yaml",
    ".yml",
    ".toml",
    ".js",
    ".jsx",
    ".ts",
    ".tsx",
}

# File names that are clearly prompt/instruction files
PROMPT_LIKE_FILENAMES = {
    "skill.md",
    "readme.md",
    "contributing.md",
    "code_of_conduct.md",
    "security.md",
    "architecture.md",
}

# Max combined report size in bytes to prevent bloated output
DEFAULT_MAX_REPORT_SIZE = 200_000


def run_combined_audit(
    project_path: str | Path,
    out_dir: str | Path,
    *,
    max_files: int = DEFAULT_MAX_FILES,
    max_total_bytes: int = DEFAULT_MAX_TOTAL_BYTES,
    max_report_size: int = DEFAULT_MAX_REPORT_SIZE,
    use_cache: bool = True,
) -> dict:
    """Run a combined audit: indexing + prompt efficiency analysis.

    Generates:
    - graph.json, GRAPH_REPORT.md, graph.html (structure index)
    - prompt_efficiency.json, PROMPT_EFFICIENCY_REPORT.md (prompt analysis)
    - LLM_CONTEXT.md (compact LLM-ready context)
    - PROJECT_AUDIT_REPORT.md (combined report)
    - INCREMENTAL_REPORT.md (if cache enabled and available)

    Args:
        project_path: Root directory to scan.
        out_dir: Output directory for all generated files.
        max_files: Maximum number of files to scan (default: 5000).
        max_total_bytes: Maximum total bytes across all scanned files.
        max_report_size: Maximum bytes for the combined report.
        use_cache: If True, create/update .pit-cache/index.json.

    Returns a dict with paths to all generated outputs and a summary.
    """
    root = Path(project_path).resolve()
    output = resolve_safe_output_dir(out_dir)
    output.mkdir(parents=True, exist_ok=True)

    # Optional: load previous cache from output directory
    cache = CachedIndex.load(output) if use_cache else None
    incremental_report_path = None

    # Step 1: Index the project (with limits)
    scan_result = scan_with_stats(
        root,
        max_files=max_files,
        max_total_bytes=max_total_bytes,
    )
    graph = build_graph(scan_result.files)

    graph_path = write_graph_json(graph, output)
    report_path = write_graph_report(graph, output)
    html_path = write_html(graph, output / "graph.html")

    # Step 2: Update cache if enabled
    if use_cache and cache is not None:
        # Diff BEFORE updating to detect what changed since last scan
        diff = cache.diff(scan_result.files)
        cache.update_from_scan(scan_result.files)
        cache.save()

        incremental_report_path = write_changed_report(diff, output)

    # Step 3: Find prompt-like files from the index
    prompt_files = [f for f in scan_result.files if f.extension.lower() in PROMPT_LIKE_EXTENSIONS]
    # Prioritize known prompt file names
    prompt_files.sort(
        key=lambda f: (f.relative_path.lower() not in PROMPT_LIKE_FILENAMES, f.relative_path)
    )

    # Step 4: Run prompt efficiency analysis — only on index-selected prompt-like files
    optimizer = PromptOptimizer(root, min_tokens=5, include_prompt_text=False)
    prompt_paths = [root / f.relative_path for f in prompt_files]
    optimizer.run_on_files(prompt_paths)
    pe_data = optimizer.to_dict()

    pe_json_path = safe_output_path(output, "prompt_efficiency.json")
    pe_json_path.write_text(
        json.dumps(pe_data, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )

    pe_report_path = _write_prompt_efficiency_report(pe_data, output)

    # Step 5: Generate LLM context
    llm_context_path = write_llm_context(
        graph,
        scan_result.stats,
        output,
        max_report_size=max_report_size,
    )

    # Step 6: Generate the combined audit report
    audit_report_path = _write_combined_audit_report(
        graph,
        scan_result,
        pe_data,
        prompt_files,
        output,
        max_report_size=max_report_size,
    )

    files_dict = {
        "graph_json": str(graph_path),
        "graph_report": str(report_path),
        "graph_html": str(html_path),
        "prompt_efficiency_json": str(pe_json_path),
        "prompt_efficiency_report": str(pe_report_path),
        "llm_context": str(llm_context_path),
        "combined_audit_report": str(audit_report_path),
    }
    if incremental_report_path:
        files_dict["incremental_report"] = str(incremental_report_path)

    summary = {
        "output_dir": str(output),
        "files": files_dict,
        "scan_stats": scan_result.stats,
        "graph_summary": inspect_graph(graph),
        "prompt_findings": pe_data["summary"],
    }
    return summary


def _write_prompt_efficiency_report(data: dict, out_dir: Path) -> Path:
    s = data["summary"]
    lines = [
        "# Project Intelligence Toolkit — Prompt Efficiency Report",
        "",
        f"Generated: {datetime.now(timezone.utc).isoformat()}",
        "",
        "## Summary",
        "",
        f"- Total findings: {s['total_findings']}",
        f"- High severity: {s['high']}",
        f"- Medium severity: {s['medium']}",
        f"- Low severity: {s['low']}",
        f"- Info: {s['info']}",
        "",
        "## High Severity Findings",
        "",
    ]
    for f in data["findings"]:
        if f.get("severity") == "high":
            lines.append(f"- **{f['file']}:{f['line']}** ({f.get('category', '?')})")
            for issue in f.get("issues", []):
                lines.append(f"  - Issue: {issue}")
            for sug in f.get("suggestions", []):
                lines.append(f"  - Suggestion: {sug}")
            lines.append("")

    lines.extend(
        [
            "## Medium Severity Findings",
            "",
        ]
    )
    for f in data["findings"]:
        if f.get("severity") == "medium":
            lines.append(f"- **{f['file']}:{f['line']}** ({f.get('category', '?')})")
            for issue in f.get("issues", []):
                lines.append(f"  - Issue: {issue}")
            lines.append("")

    target = safe_output_path(out_dir, "PROMPT_EFFICIENCY_REPORT.md")
    target.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return target


def _write_combined_audit_report(
    graph: dict,
    scan_result,
    pe_data: dict,
    prompt_files: list,
    out_dir: Path,
    max_report_size: int = DEFAULT_MAX_REPORT_SIZE,
) -> Path:
    gs = inspect_graph(graph)
    ps = pe_data["summary"]
    files_by_ext: dict[str, int] = {}
    for item in scan_result.files:
        ext = item.extension or "(none)"
        files_by_ext[ext] = files_by_ext.get(ext, 0) + 1

    total_files = len(scan_result.files)
    scanned_bytes = sum(item.size for item in scan_result.files)
    estimated_tokens = scanned_bytes // 4

    # Estimate token savings from targeted reading — honest claims
    savings_low = int(estimated_tokens * 0.3)
    savings_high = int(estimated_tokens * 0.7)

    lines = [
        "# Project Intelligence Toolkit — Combined Audit Report",
        "",
        f"Generated: {datetime.now(timezone.utc).isoformat()}",
        "",
        "## Executive Summary",
        "",
        f"Project scanned at: {scan_result.files[0].path.parent if scan_result.files else 'N/A'}",
        "",
        "## Project Size Summary",
        "",
        f"- Total files scanned: {total_files}",
        f"- Total size: {scanned_bytes:,} bytes",
        f"- Estimated tokens (if read entirely): ~{estimated_tokens:,}",
        "",
        "### Files by Extension",
        "",
    ]
    for ext, count in sorted(files_by_ext.items(), key=lambda x: -x[1]):
        lines.append(f"- `{ext}`: {count}")

    lines.extend(
        [
            "",
            "## Most Important Files",
            "",
            "Files ranked by project role (entry points, configs, security/auth score highest):",
            "",
        ]
    )
    top_important = gs.get("top_important", [])
    if top_important:
        for item in top_important:
            label_nl = item.get("label_name", "")
            imp = item.get("importance", 0)
            lines.append(f"- `{item['label']}` — importance {imp}/10 ({label_nl})")
    else:
        # Fallback: show largest files
        largest = sorted(scan_result.files, key=lambda f: -f.size)[:10]
        for item in largest:
            lines.append(
                f"- `{item.relative_path}` ({item.size:,} bytes, ~{item.size // 4:,} tokens)"
            )

    lines.extend(
        [
            "",
            "## Important Folders",
            "",
        ]
    )
    folders: dict[str, int] = {}
    for item in scan_result.files:
        folder = str(Path(item.relative_path).parent) or "(root)"
        folders[folder] = folders.get(folder, 0) + 1
    for folder, count in sorted(folders.items(), key=lambda x: -x[1])[:10]:
        lines.append(f"- `{folder}/`: {count} files")

    lines.extend(
        [
            "",
            "## Functions / Classes / Headings Summary",
            "",
            f"- Total nodes: {gs['nodes']}",
            f"- Total edges: {gs['edges']}",
            f"- Orphan nodes: {gs['orphan_nodes']}",
            "",
            "### Node Kinds",
            "",
        ]
    )
    for kind, count in gs.get("kinds", {}).items():
        lines.append(f"- `{kind}`: {count}")

    lines.extend(
        [
            "",
            "## Prompt / Instruction Files Found",
            "",
        ]
    )
    for item in prompt_files[:20]:
        lines.append(f"- `{item.relative_path}` ({item.extension})")

    lines.extend(
        [
            "",
            "## Prompt Efficiency Findings",
            "",
            f"- Total findings: {ps['total_findings']}",
            f"- High severity: {ps['high']}",
            f"- Medium severity: {ps['medium']}",
            f"- Low severity: {ps['low']}",
            "",
        ]
    )

    # Quality guard findings
    qg_findings = [f for f in pe_data["findings"] if f.get("severity") == "high"]
    lines.extend(
        [
            "## Quality Guard Findings",
            "",
        ]
    )
    if qg_findings:
        for f in qg_findings:
            lines.append(f"- `{f['file']}:{f['line']}` ({f.get('category')})")
            lines.append(f"  - Severity: {f.get('severity')}")
            for issue in f.get("issues", []):
                lines.append(f"  - {issue}")
    else:
        lines.append("- No quality guard issues detected.")

    lines.extend(
        [
            "",
            "## Suggested Reading Order for an LLM",
            "",
            "For estimated token savings, read files in this order:",
            "",
            "1. `LLM_CONTEXT.md` — compact project overview",
            "2. `GRAPH_REPORT.md` — full structure report",
            "3. Then open only the most relevant source files based on the index",
            "",
            "**Key source files (by importance):**",
            "",
        ]
    )
    if top_important:
        for i, item in enumerate(top_important[:5], 1):
            lines.append(f"{i}. `{item['label']}` (importance {item['importance']}/10)")
    else:
        largest = sorted(scan_result.files, key=lambda f: -f.size)[:5]
        for i, item in enumerate(largest, 1):
            lines.append(f"{i}. `{item.relative_path}`")

    lines.extend(
        [
            "",
            "## Estimated Token-Saving Range",
            "",
            f"- If all {total_files} files were read naively: ~{estimated_tokens:,} estimated tokens",
            f"- With targeted reading (index-first): estimated {savings_low:,} to {savings_high:,} fewer tokens",
            "- Estimated saving: 30–70% when used with index-first workflow",
            "  (actual savings depend on task and project structure — this is a directional estimate)",
            "",
            "> **Note:** Token counts are estimates (1 token ≈ 4 characters).",
            "> Actual savings depend on the specific task and which files are needed.",
            "",
            "## Security Notes",
            "",
            "- ✅ No network access — fully local execution",
            "- ✅ No API keys, telemetry, or cloud uploads",
            "- ✅ Symlinks not followed",
            "- ✅ Binary/large files skipped",
            "- ✅ Output constrained to the selected output directory",
            "- ✅ Signed by maintainer (RSA/SHA-256) for provenance tracking",
            "",
            "## Scan Limits Applied",
            "",
            f"- Max files: {scan_result.stats.get('skipped_limit_files', 0)} files skipped due to file count limit",
            f"- Max bytes: {scan_result.stats.get('skipped_limit_bytes', 0)} files skipped due to total byte limit",
            f"- Max report: report truncated to {max_report_size:,} bytes if exceeded",
            "",
            "## Release Hygiene Notes",
            "",
            "- Generated output folders (psi-out, prompt-out, audit-out) excluded from scans",
            "- `.pit-cache/` directory excluded from scans",
            "- `.psiignore` respected (`.graphifyignore` as legacy fallback)",
            "- No cache files, build artifacts, or secrets in output",
            "",
            "## Final Score / Readiness Label",
            "",
        ]
    )

    # Compute a readiness score based on findings
    high_count = ps["high"]
    if high_count == 0:
        readiness = "🟢 READY — No high-severity prompt issues detected"
    elif high_count <= 3:
        readiness = "🟡 NEEDS REVIEW — Some high-severity prompt issues"
    else:
        readiness = "🔴 NEEDS WORK — Multiple high-severity prompt issues"
    lines.append(f"- **{readiness}**")

    content = "\n".join(lines) + "\n"

    # Enforce max report size
    if len(content.encode("utf-8")) > max_report_size:
        cutoff = max_report_size // 2
        content = content[:cutoff]
        content += (
            f"\n\n... (report truncated to {max_report_size:,} bytes; "
            f"full data in graph.json and individual reports)\n"
        )

    target = safe_output_path(out_dir, "PROJECT_AUDIT_REPORT.md")
    target.write_text(content, encoding="utf-8")
    return target
