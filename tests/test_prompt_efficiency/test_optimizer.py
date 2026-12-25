from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from pit_toolkit.prompt_efficiency._optimizer import (
    PromptOptimizer,
    PromptFinding,
    analyze_direct_prompt,
    analyze_prompt_text,
    estimate_tokens,
    classify_task_type,
    has_token_saving_intent,
)


class PromptEfficiencyTests(unittest.TestCase):
    def analyze(self, text: str, min_tokens: int = 1) -> dict:
        return analyze_direct_prompt(text, min_tokens=min_tokens)

    def test_min_tokens_ignores_short_prompt(self):
        result = self.analyze("make it better", min_tokens=999)
        self.assertTrue(result.get("ignored", False))

    def test_vague_prompt_is_high(self):
        result = self.analyze("make it better", min_tokens=1)
        self.assertEqual(result["severity"], "high")

    def test_translation_prompt_not_high_by_default(self):
        result = self.analyze("Translate this Dutch sentence to English: Hallo wereld.", min_tokens=1)
        self.assertNotEqual(result["severity"], "high")

    def test_simple_prompts_not_high(self):
        for prompt in (
            "What is 2+2?",
            "Write a haiku about rain.",
            "Tell me the capital of France.",
            "Summarize this text: The cat sat on the mat.",
            "Explain OAuth tokens to a beginner.",
            "Write a short story about a lost robot.",
            "Explain what a short circuit is.",
            "Compare compact cameras for travel.",
            "Bereken de korting op een product van 50 euro.",
            "What is a postcode?",
            "Explain barcode scanners.",
            "Explain prefix notation.",
            "Write a preview caption.",
            "How does a fixed mortgage work?",
        ):
            with self.subTest(prompt=prompt):
                result = self.analyze(prompt, min_tokens=1)
                self.assertNotEqual(result["severity"], "high")

    def test_vague_prompt_expansion(self):
        vague_prompts = [
            "Create the entire application for me.",
            "Build a complete SaaS platform with authentication and payments.",
            "Design and implement a secure production-ready website.",
            "Develop a multiplayer mobile game from scratch.",
            "Make the system faster and more secure.",
            "Please make it better.",
            "Can you make it better?",
            "Make this better.",
            "Maak dit beter.",
            "Maak het veel beter.",
        ]
        for prompt in vague_prompts:
            with self.subTest(prompt=prompt):
                result = self.analyze(prompt, min_tokens=1)
                self.assertEqual(result["severity"], "high", f"'{prompt}' should be high")

    def test_clarity_assessed_in_output(self):
        result = self.analyze("Hello world", min_tokens=1)
        self.assertFalse(result.get("clarity_assessed", True))

    def test_estimate_tokens(self):
        self.assertEqual(estimate_tokens("hello"), 2)
        self.assertEqual(estimate_tokens("hello world"), 3)

    def test_has_token_saving_intent(self):
        self.assertTrue(has_token_saving_intent("bespaar tokens in deze prompt"))
        self.assertTrue(has_token_saving_intent("reduce tokens please"))
        self.assertFalse(has_token_saving_intent("normal prompt here"))

    def test_extract_prompts_from_python_file(self):
        with tempfile.TemporaryDirectory() as td:
            path = Path(td) / "sample.py"
            path.write_text(
                'SYSTEM_PROMPT = "You are a helpful assistant. Return JSON."\n'
                'x = "normal variable"\n',
                encoding="utf-8",
            )
            optimizer = PromptOptimizer(td, min_tokens=1)
            optimizer.run()
            texts = [f.prompt_text for f in optimizer.findings]
            self.assertTrue(any("helpful assistant" in t for t in texts))

    def test_extract_prompts_from_markdown_file(self):
        with tempfile.TemporaryDirectory() as td:
            path = Path(td) / "readme.md"
            path.write_text(
                "# Title\n\n" + "x" * 3000 + "\n",
                encoding="utf-8",
            )
            optimizer = PromptOptimizer(td, min_tokens=1)
            optimizer.run()
            self.assertGreater(len(optimizer.findings), 0)

    def test_skips_excluded_folders(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            (root / "psi-out").mkdir()
            (root / "psi-out" / "prompts.py").write_text(
                'SYSTEM_PROMPT = "excluded prompt"\n', encoding="utf-8"
            )
            (root / "real.py").write_text(
                'SYSTEM_PROMPT = "real prompt"\n', encoding="utf-8"
            )
            optimizer = PromptOptimizer(root, min_tokens=1)
            optimizer.run()
            texts = [f.prompt_text for f in optimizer.findings]
            self.assertTrue(any("real prompt" in t for t in texts))
            self.assertFalse(any("excluded prompt" in t for t in texts))


if __name__ == "__main__":
    unittest.main()
