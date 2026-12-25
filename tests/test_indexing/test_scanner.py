from __future__ import annotations

import os
import tempfile
import unittest
from pathlib import Path

from pit_toolkit.indexing.scanner import scan, scan_with_stats


class ScannerTests(unittest.TestCase):
    def test_scan_respects_psiignore(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / ".psiignore").write_text("ignored/\n*.secret\n", encoding="utf-8")
            (root / "keep.py").write_text("def keep(): pass\n", encoding="utf-8")
            (root / "hidden.secret").write_text("secret\n", encoding="utf-8")
            (root / "ignored").mkdir()
            (root / "ignored" / "drop.py").write_text("def drop(): pass\n", encoding="utf-8")

            paths = {item.relative_path for item in scan(root)}
            self.assertEqual(paths, {"keep.py"})

    def test_ignore_negation_is_not_full_gitignore_semantics(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / ".psiignore").write_text("*.py\n!important.py\n", encoding="utf-8")
            (root / "important.py").write_text("x = 1\n", encoding="utf-8")

            paths = {item.relative_path for item in scan(root)}
            self.assertEqual(paths, set())

    def test_binary_and_large_files_are_skipped(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "binary.py").write_bytes(b"abc\x00def")
            (root / "large.py").write_text("x" * 1_100_000, encoding="utf-8")
            (root / "small.py").write_text("x = 1\n", encoding="utf-8")

            paths = {item.relative_path for item in scan(root)}
            self.assertEqual(paths, {"small.py"})

    def test_scan_reports_skip_statistics(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / ".hidden.py").write_text("x = 1\n", encoding="utf-8")
            (root / "binary.py").write_bytes(b"abc\x00def")
            (root / "large.py").write_text("x" * 20, encoding="utf-8")
            (root / "notes.pdf").write_bytes(b"%PDF")
            (root / "keep.py").write_text("x = 1\n", encoding="utf-8")

            result = scan_with_stats(root, max_file_bytes=10)

            self.assertEqual({item.relative_path for item in result.files}, {"keep.py"})
            self.assertEqual(result.stats["scanned"], 1)
            self.assertEqual(result.stats["skipped_hidden"], 1)
            self.assertEqual(result.stats["skipped_binary"], 1)
            self.assertEqual(result.stats["skipped_too_large"], 1)
            self.assertEqual(result.stats["skipped_unsupported_extension"], 1)

    def test_utf16_text_file_is_scanned(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "utf16.py").write_text("def hello():\n    pass\n", encoding="utf-16")

            result = scan_with_stats(root)
            self.assertEqual([item.relative_path for item in result.files], ["utf16.py"])
            self.assertEqual(result.stats["scanned"], 1)

    def test_symlink_escape_is_skipped(self) -> None:
        if not hasattr(os, "symlink"):
            self.skipTest("symlink not supported")
        with tempfile.TemporaryDirectory() as tmp, tempfile.TemporaryDirectory() as outside:
            root = Path(tmp)
            outside_file = Path(outside) / "outside.py"
            outside_file.write_text("def outside(): pass\n", encoding="utf-8")
            try:
                os.symlink(outside_file, root / "link.py")
            except OSError:
                self.skipTest("symlink creation not permitted")
            self.assertEqual(scan(root), [])

    def test_graphifyignore_legacy_fallback(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / ".graphifyignore").write_text("*.secret\n", encoding="utf-8")
            (root / "keep.py").write_text("x = 1\n", encoding="utf-8")
            (root / "drop.secret").write_text("x\n", encoding="utf-8")
            paths = {item.relative_path for item in scan(root)}
            self.assertEqual(paths, {"keep.py"})

    def test_psiignore_wins_over_graphifyignore(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / ".psiignore").write_text("*.py\n", encoding="utf-8")
            (root / ".graphifyignore").write_text("*.txt\n", encoding="utf-8")
            (root / "keep.py").write_text("x = 1\n", encoding="utf-8")
            (root / "keep.txt").write_text("x\n", encoding="utf-8")
            paths = {item.relative_path for item in scan(root)}
            self.assertEqual(paths, {"keep.txt"})

    def test_skips_generated_output_folders(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "psi-out").mkdir()
            (root / "psi-out" / "graph.json").write_text("{}", encoding="utf-8")
            (root / "audit-out").mkdir()
            (root / "audit-out" / "report.md").write_text("# report", encoding="utf-8")
            (root / "keep.py").write_text("x = 1\n", encoding="utf-8")

            paths = {item.relative_path for item in scan(root)}
            self.assertNotIn("psi-out/graph.json", paths)


if __name__ == "__main__":
    unittest.main()
