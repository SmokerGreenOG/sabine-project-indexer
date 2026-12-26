# Sabine Project Indexer

Build a local dependency graph and compact reading guide for a source tree. The Project Intelligence Toolkit CLI supports Python, JavaScript, TypeScript, Markdown and selected text and configuration formats. Requires Python 3.10 or later.

## Quick start

Download the wheel from [Releases](https://github.com/SmokerGreenOG/sabine-project-indexer/releases) and install it in a virtual environment. From a source checkout, use `python -m pip install .` instead.

```sh
python -m pip install project_intelligence_toolkit-1.2.3-py3-none-any.whl
project-intelligence doctor
project-intelligence index . -o psi-out --llm-context
```

Run the index command again after editing files. Read `psi-out/LLM_CONTEXT.md`, `GRAPH_REPORT.md` and `INCREMENTAL_REPORT.md` in the output directory. Review skipped file counts before interpreting deletions. The incremental report compares scanned files. The scanner still reads and hashes every eligible file.

Use `.psiignore` to exclude private or irrelevant paths. Keep generated graphs and reports private. Run [Sabine Context Cache](https://github.com/SmokerGreenOG/sabine-context-cache) after indexing to prepare focused context packs.

## Changes in 1.2.3

* Resolve each input path against the canonical scan root. File identity checks and hashing remain enabled.
* Skip expression subtrees when collecting Python definitions and imports. The walk keeps statement order, including exception handlers and match cases.

## Changes in 1.2.2

* Reuse unchanged symbol nodes and edges during indexing and audit. File metadata and graph exports are rebuilt on every scan.
* A disposable .pit-cache/graph.ref binds graph.json to its input hashes and parser version. Missing, stale or damaged references trigger a fresh parse. The first run after upgrading creates the reference.
* Use `project-intelligence index . --no-cache` to parse everything without using or refreshing incremental state. Keep generated output in a trusted directory.
* Reports no longer claim a fixed percentage of token savings.

## Changes in 1.2.1

* Reuse the digest of the bytes actually parsed for comparisons and cache updates.
* Replace the local index atomically and refresh the report even on unchanged scans.
* Keep the original Python import path and the `pit` command available.

## Development

Install pytest and run `python -m pytest`. The project is MIT licensed.
