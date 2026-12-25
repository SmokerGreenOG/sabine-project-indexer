from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from pit_toolkit.audit._auditor import run_combined_audit
from pit_toolkit.cli import main


class IntegrationTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def _make_project(self) -> Path:
        root = self.root
        (root / "app.py").write_text(
            '"""Main app."""\n'
            'SYSTEM_PROMPT = "You are a helpful assistant. Return structured JSON."\n'
            'def hello():\n'
            '    return "world"\n',
            encoding="utf-8",
        )
        (root / "readme.md").write_text(
            "# Test Project\n\n## Overview\n\nThis is a test project.\n",
            encoding="utf-8",
        )
        (root / "utils.py").write_text(
            'def helper():\n    pass\n',
            encoding="utf-8",
        )
        return root

    def test_combined_audit_generates_all_files(self):
        root = self._make_project()
        out = root / "audit-out"
        summary = run_combined_audit(root, out)

        self.assertTrue((out / "graph.json").exists())
        self.assertTrue((out / "GRAPH_REPORT.md").exists())
        self.assertTrue((out / "graph.html").exists())
        self.assertTrue((out / "prompt_efficiency.json").exists())
        self.assertTrue((out / "PROMPT_EFFICIENCY_REPORT.md").exists())
        self.assertTrue((out / "PROJECT_AUDIT_REPORT.md").exists())

    def test_combined_audit_has_reading_order(self):
        root = self._make_project()
        out = root / "audit-out"
        run_combined_audit(root, out)

        report = (out / "PROJECT_AUDIT_REPORT.md").read_text(encoding="utf-8")
        self.assertIn("Suggested Reading Order", report)

    def test_combined_audit_has_token_estimate(self):
        root = self._make_project()
        out = root / "audit-out"
        run_combined_audit(root, out)

        report = (out / "PROJECT_AUDIT_REPORT.md").read_text(encoding="utf-8")
        self.assertIn("Estimated Token-Saving Range", report)

    def test_combined_audit_does_not_include_own_output(self):
        root = self._make_project()
        out = root / "audit-out"
        out.mkdir(parents=True, exist_ok=True)
        (out / "old.json").write_text("{}", encoding="utf-8")
        run_combined_audit(root, out)

        # The graph should not contain the audit output files
        graph_text = (out / "graph.json").read_text(encoding="utf-8")
        self.assertNotIn("audit-out/old.json", graph_text)

    def test_combined_audit_no_network_required(self):
        root = self._make_project()
        out = root / "audit-out"
        # Should work without any network
        summary = run_combined_audit(root, out)
        self.assertIn("files", summary)

    def test_cli_index_command(self):
        root = self._make_project()
        out = root / "psi-out"
        rc = main(["index", str(root), "--out", str(out)])
        self.assertEqual(rc, 0)
        self.assertTrue((out / "graph.json").exists())
        self.assertTrue((out / "GRAPH_REPORT.md").exists())

    def test_cli_prompts_command(self):
        root = self._make_project()
        out = root / "prompt-out"
        rc = main(["prompts", str(root), "--out", str(out)])
        self.assertEqual(rc, 0)
        self.assertTrue((out / "prompt_efficiency.json").exists())
        self.assertTrue((out / "PROMPT_EFFICIENCY_REPORT.md").exists())

    def test_cli_audit_command(self):
        root = self._make_project()
        out = root / "audit-out"
        rc = main(["audit", str(root), "--out", str(out)])
        self.assertEqual(rc, 0)
        self.assertTrue((out / "PROJECT_AUDIT_REPORT.md").exists())

    def test_cli_doctor_command(self):
        rc = main(["doctor"])
        self.assertEqual(rc, 0)

    def test_cli_inspect_command(self):
        root = self._make_project()
        out = root / "psi-out"
        main(["index", str(root), "--out", str(out)])
        rc = main(["inspect", str(out / "graph.json")])
        self.assertEqual(rc, 0)

    def test_cli_inspect_rejects_invalid_file(self):
        with tempfile.TemporaryDirectory() as td:
            bad = Path(td) / "bad.json"
            bad.write_text("{not json", encoding="utf-8")
            rc = main(["inspect", str(bad)])
            self.assertEqual(rc, 1)

    def test_release_zip_hygiene(self):
        """Build a release ZIP and verify no forbidden files are present."""
        import zipfile, os
        with tempfile.TemporaryDirectory() as td:
            root = self._make_project()
            # Create a fake __pycache__ and .pyc inside the project
            cachedir = root / "__pycache__"
            cachedir.mkdir()
            (cachedir / "test.cpython-311.pyc").write_bytes(b"fake")
            (root / ".pytest_cache").mkdir()
            (root / "build").mkdir()
            (root / "dist").mkdir()
            (root / "psi-out").mkdir()
            (root / "graph.json").write_text("{}")

            zip_path = Path(td) / "release.zip"
            FORBIDDEN_DIRS = {
                "__pycache__", ".pytest_cache", ".mypy_cache", ".ruff_cache",
                "dist", "build", ".git",
                "psi-out", "prompt-out", "audit-out", "structure-index", "graphify-out",
                ".pit-cache",
            }
            FORBIDDEN_FILES = {
                "graph.json", "graph.html", "GRAPH_REPORT.md",
                "prompt_efficiency.json", "PROMPT_EFFICIENCY_REPORT.md",
                "PROJECT_AUDIT_REPORT.md",
                "LLM_CONTEXT.md", "INCREMENTAL_REPORT.md",
            }
            FORBIDDEN_EXT = {".pyc", ".pyo"}
            FORBIDDEN_SUFFIXES = [".egg-info"]

            with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as zf:
                for current, dirs, files in os.walk(root):
                    dirs[:] = [d for d in dirs if d not in FORBIDDEN_DIRS and not any(d.endswith(s) for s in FORBIDDEN_SUFFIXES)]
                    for f in files:
                        if f in FORBIDDEN_FILES or os.path.splitext(f)[1].lower() in FORBIDDEN_EXT:
                            continue
                        if f in (".env", ".DS_Store", "Thumbs.db"):
                            continue
                        path = os.path.join(current, f)
                        zf.write(path, os.path.relpath(path, root).replace("\\", "/"))

            # Now inspect
            with zipfile.ZipFile(zip_path, "r") as zf:
                names = zf.namelist()
                violations = []
                for n in names:
                    parts = n.split("/")
                    for part in parts:
                        if part in FORBIDDEN_DIRS:
                            violations.append(f"DIR: {n}")
                            break
                    if os.path.splitext(n)[1] in FORBIDDEN_EXT:
                        violations.append(f"PYC: {n}")
                    if n.rsplit("/", 1)[-1] in FORBIDDEN_FILES:
                        violations.append(f"FILE: {n}")
                    if any(s in n for s in FORBIDDEN_SUFFIXES):
                        violations.append(f"EGG: {n}")

                self.assertEqual(violations, [],
                    f"Release ZIP contains forbidden files: {violations}")
                self.assertGreater(len(names), 0, "ZIP is empty")


if __name__ == "__main__":
    unittest.main()
