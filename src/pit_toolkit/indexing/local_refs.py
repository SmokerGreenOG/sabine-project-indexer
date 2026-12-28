"""Static local references. Never execute source or follow paths outside the scanned set."""
import posixpath as posix
import re
from collections import defaultdict

# Named declarations only. Pattern matches are hints, not compiler results.
_PATTERNS = {
    "lua": r"""(?:\bfunction\s+|\b(?:RegisterNetEvent|AddEventHandler|RegisterNUICallback|exports)\s*\(?\s*['"])([\w.:/-]+)""",
    "cpp": r"""^\s*(?:(?:class|struct|namespace)\s+(?:\w+_API\s+)?|(?:[\w:*&<>]+\s+){1,6})([\w:]+)\s*(?=[:{(]|$)""",
    "rs": r"\b(?:fn|struct|trait|enum|impl|mod)\s+(\w+)",
    "sql": r"(?i)\bcreate\s+(?:table|view|procedure|function)\s+(?:if\s+not\s+exists\s+)?[^\w\n]?([\w.]+)",
    "xml": r"""<[\w:.-]+[^>]*?\s(?:name|id)=['"]([\w:.-]+)""",
    "ts": r"^\s*(?:export\s+)?(?:declare\s+)?(?:interface|type|enum)\s+([\w$]+)",
    "json": r'^\s*"([\w.:-]{1,80})"\s*:',
}
_DECL = {k: re.compile(v) for k,v in _PATTERNS.items()}
_JS = re.compile(r"""(?:\bfrom\s*|\b(?:import|require)\s*\(?\s*)['"](\.[^'"]+)['"]""")
_INCLUDE = re.compile(r'^\s*#\s*include\s*"([^"]+)"')
_LUA = re.compile(r"""\brequire\s*\(?\s*['"]([\w./-]+)['"]""")
_ASSET = re.compile(r"""['"]([\w./-]+\.(?:xml|json|lua|js|css|html|sql|uasset|umap))['"]""")
_RUST = re.compile(r"\bmod\s+(\w+)\s*;")
_USE = re.compile(r"\buse\s+(crate|self|super)::(\w+)")
_SQL = re.compile(r"(?i)\b(?:from|join|update|into|references)\s+([\w.]+)")
_EVENT = re.compile(r"""\bTrigger(?:Client|Server)?Event\s*\(\s*['"]([\w.:/-]+)['"]""")
_HANDLER = re.compile(r"""\b(?:AddEventHandler|RegisterNetEvent)\s*\(?\s*['"]([\w.:/-]+)['"]""")
_CPP = {".cpp", ".cc", ".c", ".hpp", ".h"}


def extra_symbols(file, refs):
    lang = "cpp" if file.extension in _CPP else file.extension[1:]
    nodes, edges = [], []
    pattern = _DECL.get("ts" if lang == "tsx" else lang)
    source = "file:" + file.relative_path
    for line_no, line in enumerate(file.text.splitlines(), 1):
        if line.lstrip().startswith(("//", "--", "/*")):
            continue
        if lang in ("js", "ts", "tsx", "jsx"):
            refs.extend(("js", m) for m in _JS.findall(line))
        elif lang == "cpp":
            refs.extend(("include", m) for m in _INCLUDE.findall(line))
        elif lang == "lua":
            refs.extend(("lua", m) for m in _LUA.findall(line))
            refs.extend(("event", m) for m in _EVENT.findall(line))
            refs.extend(("handler", m) for m in _HANDLER.findall(line))
        elif lang == "rs":
            refs.extend(("rust", m) for m in _RUST.findall(line))
            refs.extend((scope, name) for scope, name in _USE.findall(line))
        elif lang == "sql":
            refs.extend(("table", m.lower()) for m in _SQL.findall(line))
        if lang in ("lua", "json", "xml", "html"):
            refs.extend(("asset", m) for m in _ASSET.findall(line))
        if not pattern:
            continue
        for match in pattern.finditer(line[:2048]):
            name = match[1]
            if name in {"if", "while", "switch", "for", "return"}:
                continue
            if lang == "sql":
                refs.append(("definition", name.lower()))
            key = f"{source}:symbol:{line_no}:{match.start()}"
            nodes.append(dict(id=key, kind="symbol", label=name, source_file=file.relative_path, line=line_no))
            edges.append(dict(source=source, target=key, relation="contains"))
    return nodes, edges


def dependencies(files):
    """Resolve against current membership on every scan, including additions and deletions."""
    definitions = defaultdict(set)
    headers = defaultdict(set)
    for path, refs in files.items():
        if path.endswith((".h", ".hpp")):
            headers[posix.basename(path)].add(path)
        for kind, value in refs:
            if kind in ("handler", "definition"):
                definitions[kind, value].add(path)
    for path, refs in files.items():
        folder = posix.dirname(path)
        for kind, value in refs:
            local = posix.normpath(posix.join(folder, value))
            targets = ()
            if kind in ("event", "table"):
                key = "handler" if kind == "event" else "definition"
                targets = sorted(definitions.get((key, value), ()))
            elif kind in ("py", "relative"):
                module = value.lstrip(".").replace(".", "/")
                if kind == "relative":
                    depth = len(value) - len(value.lstrip(".")) - 1
                    module = posix.normpath(posix.join(folder, "../" * depth, module))
                roots = ("", "src/") if kind == "py" else ("",)
                targets = [root + module + ext for root in roots for ext in (".py", "/__init__.py")
                           if root + module + ext in files]
                if len(targets) != 1:
                    continue
            elif kind == "js":
                base = posix.splitext(local)[0] if local.endswith(".js") and local not in files else local
                targets = [base + ext for ext in ("", ".ts", ".tsx", ".js", ".jsx", "/index.ts",
                                                   "/index.tsx", "/index.js", "/index.jsx") if base + ext in files][:1]
            elif kind in ("rust", "self", "super", "crate"):
                base = folder if posix.basename(path) in ("lib.rs", "main.rs", "mod.rs") else path[:-3]
                if kind == "super":
                    base = posix.dirname(base)
                elif kind == "crate":
                    base = folder
                    while base and not any(posix.join(base, n) in files for n in ("lib.rs", "main.rs")):
                        base = posix.dirname(base)
                targets = [posix.join(base, value + ext) for ext in (".rs", "/mod.rs")]
            elif kind == "lua":
                module = value.replace(".", "/")
                targets = [posix.join(root, module + ext) for root in (folder, "") for ext in (".lua", "/init.lua")]
            elif kind in ("include", "asset"):
                targets = [p for p in (local, value) if p in files][:1]
                if not targets and kind == "include" and len(headers.get(value, ())) == 1:
                    targets = headers[value]
            for target in targets:
                if target != path and target in files:
                    yield dict(source="file:" + path, target="file:" + target, relation="depends_on")
