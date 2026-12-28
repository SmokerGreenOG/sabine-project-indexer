"""Independent local-link and incremental invalidation fixtures."""
import json

from pit_toolkit.cli import main


def scan(root, *extra):
    assert main(["index", str(root), "-o", str(root / "psi-out"), "--extended", *extra]) == 0
    graph = json.loads((root / "psi-out/graph.json").read_text("utf8"))
    graph.pop("generated_at")
    return graph


def links(graph):
    return {(edge["source"][5:], edge["target"][5:]) for edge in graph["edges"]
            if edge["relation"] == "depends_on"}


def test_membership_invalidates_even_unchanged_importers(tmp_path):
    (tmp_path / "main.py").write_text("import local\nimport sys\n")
    assert links(scan(tmp_path)) == set()
    dep = tmp_path / "local.py"
    dep.write_text("def calculate(): return 42")
    graph = scan(tmp_path)
    assert links(graph) == {("main.py", "local.py")}
    assert graph == scan(tmp_path) == scan(tmp_path, "--no-cache")
    dep.rename(tmp_path / "other.py")
    assert not links(scan(tmp_path))


def test_multi_language_dependencies(tmp_path):
    sources = {
        "pkg/a.py": "from . import b\nfrom .c import work",
        "pkg/b.py": "pass", "pkg/c.py": "def work(): pass",
        "view.ts": "import {run} from './worker.js'",
        "worker.ts": "export interface Result {}\nexport function run() {}",
        "menu.js": "require('./worker')",
        "actor.cpp": '#include "actor.h"\nvoid AHero::Jump() {}',
        "actor.h": "UCLASS()\nclass GAME_API AHero : public AActor {};",
        "fxmanifest.lua": "client_script 'main.lua'",
        "main.lua": "TriggerServerEvent('demo:start')",
        "server.lua": "RegisterNetEvent('demo:start')",
        "lib.rs": "mod helper;", "helper.rs": "trait Cache {}",
        "other.rs": "use crate::helper::Cache;",
        "schema.sql": "CREATE TABLE users (id INT);",
        "query.sql": "SELECT id FROM Users;",
        "asset.xml": '<asset name="Demo" file="config.json"/>',
        "config.json": '{\n  "file": "menu.js"\n}',
    }
    for path, body in sources.items():
        dest = tmp_path / path
        dest.parent.mkdir(exist_ok=True)
        dest.write_text(body)
    graph = scan(tmp_path)
    assert links(graph) == {
        ("pkg/a.py", "pkg/b.py"), ("pkg/a.py", "pkg/c.py"),
        ("view.ts", "worker.ts"), ("menu.js", "worker.ts"),
        ("actor.cpp", "actor.h"), ("fxmanifest.lua", "main.lua"),
        ("main.lua", "server.lua"), ("lib.rs", "helper.rs"), ("other.rs", "helper.rs"),
        ("query.sql", "schema.sql"), ("asset.xml", "config.json"), ("config.json", "menu.js"),
    }
    assert {"Result", "AHero", "AHero::Jump", "Cache", "users", "demo:start", "Demo", "file"} <= {
        n["label"] for n in graph["nodes"] if n["kind"] == "symbol"}
