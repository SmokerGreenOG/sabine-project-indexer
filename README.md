# Sabine Project Indexer

Map imports and find which files depend on a helper.

**First run** · Python 3.10+. From the source checkout in an activated environment run `python -m pip install .`. Then use the commands below in the [sample shop](https://github.com/SmokerGreenOG/SmokerGreenOG/blob/main/docs/WALKTHROUGH.md) or a fresh copy of a project you trust. PowerShell and POSIX shells use the same commands.

```sh
project-intelligence index . -o psi-out --llm-context
```

In the shop, graph.json contains a `depends_on` edge from `file:main.py` to `file:prices.py`. Confirm it in the import statement. Dynamic imports may be missed.

Keep local reports and caches private. To report a problem, include your OS, tool version and a sanitized reproducer. Run the linked example after changing the integration. See [LICENSE](LICENSE) for terms.

[Choose a tool](https://github.com/SmokerGreenOG/SmokerGreenOG/blob/main/docs/ECOSYSTEM.md) · [Run the four-file example](https://github.com/SmokerGreenOG/SmokerGreenOG/blob/main/docs/WALKTHROUGH.md)

Build a local dependency graph and compact reading guide for a source tree. The Project Intelligence Toolkit CLI supports Python, JavaScript, TypeScript, Markdown and selected text and configuration formats. Requires Python 3.10 or later.

## Quick start

Download the wheel from [Releases](https://github.com/SmokerGreenOG/sabine-project-indexer/releases) and install it in a virtual environment. From a source checkout, use `python -m pip install .` instead.

```sh
python -m pip install project_intelligence_toolkit-1.3.0-py3-none-any.whl
project-intelligence doctor
project-intelligence index . -o psi-out --llm-context
```

Run the index command again after editing files. Read `psi-out/LLM_CONTEXT.md`, `GRAPH_REPORT.md` and `INCREMENTAL_REPORT.md` in the output directory. Review skipped file counts before interpreting deletions. The incremental report compares scanned files. The scanner still reads and hashes every eligible file.

Use `.psiignore` to exclude private or irrelevant paths. Keep generated graphs and reports private. Run [Sabine Context Cache](https://github.com/SmokerGreenOG/sabine-context-cache) after indexing to prepare focused context packs.

## Changes in 1.3.0

* Indexing keeps external imports and symbol declarations. Local file references add separate `depends_on` edges. File nodes carry SHA-256 digests and static resolution hints. A previous graph is disposable and will be regenerated when the parser version changes.
* An unchanged scan can reuse the complete graph after validating its signature and every input digest. Its generation time remains the time of the last graph change. Changes in file membership trigger local resolution again, including for unchanged importers. JSON replacement is atomic.
* Use `project-intelligence index . --extended` for additional Lua, C/C++, Rust, SQL, XML, HTML and CSS files. This expands the input set. Review ignore rules first. For large trees check the file and byte limits.
* Python uses the AST. Other language hints are heuristic and may include false positives. Recognized examples include literal FiveM events and manifests, quoted C++ includes, Rust modules, relative JS/TS imports, SQL table names and named XML/JSON entries. Dynamic imports, compiler aliases, binary Unreal Blueprint assets and runtime call paths need independent checks. The index never evaluates project code.
* The imported-files overview counts incoming local dependencies. The full graph and reports retain symbol containment and external edges.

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
