#!/usr/bin/env python3
"""Prompt efficiency analyzer — part of Project Intelligence Toolkit."""

from __future__ import annotations

import ast
import json
import math
import re
import sys
from pathlib import Path
from typing import Optional

from . import _protect

from .. import __version__
__maker__ = "SmokerGreenOG"

if getattr(_protect, "MAKER", None) != __maker__:
    print("Maker integrity check failed.", file=sys.stderr)
    sys.exit(2)

EXCLUDE_DIRS = frozenset(
    {
        "node_modules",
        ".git",
        "__pycache__",
        ".venv",
        "venv",
        ".backups",
        ".self_improve_reports",
        "release",
        "build",
        "dist",
        ".rsi_backups",
        ".rsi_reports",
        "psi-out",
        "prompt-out",
        "audit-out",
        "structure-index",
        "graphify-out",
    }
)
SUPPORTED_SUFFIXES = frozenset(
    (".py", ".js", ".jsx", ".ts", ".tsx", ".json", ".yaml", ".yml", ".toml", ".md")
)
PROMPT_KEY_EXACT = frozenset(
    (
        "prompt",
        "systemprompt",
        "userprompt",
        "developerprompt",
        "system_prompt",
        "user_prompt",
        "developer_prompt",
        "instruction",
        "instructions",
        "system_instruction",
        "user_instruction",
        "task_prompt",
        "goal_prompt",
    )
)
VALID_CHAT_ROLES = frozenset(("system", "user", "assistant", "developer"))
LLM_CALL_SUFFIXES = frozenset(("responses.create", "chat.completions.create", "messages.create"))
PROVIDER_METHODS = {
    "openai": frozenset(("responses.create", "chat.completions.create")),
    "anthropic": frozenset(("messages.create",)),
}
OPENAI_CTORS = frozenset(("openai", "azureopenai", "asyncopenai", "asyncazureopenai"))
ANTHROPIC_CTORS = frozenset(("anthropic", "anthropicbedrock", "anthropicvertex", "asyncanthropic"))
MODEL_NAME_PATTERNS = ("gpt-", "claude-", "gemini-", "o1-", "o3-", "o4-")
MAX_TEXT_LINE_CHARS = 20000
MAX_JS_OBJECTS_PER_FILE = 50000
MAX_JS_OBJECT_DEPTH = 32
MAX_JS_OBJECT_SIZE = 50000
LONG_PROMPT_THRESHOLD = 2000
SHORT_PROMPT_THRESHOLD = 30
TOKEN_SAVING_PHRASES = (
    "bespaar tokens",
    "minder tokens",
    "gebruik minder tokens",
    "reduce tokens",
    "save tokens",
    "fewer tokens",
    "less tokens",
    "token efficient",
    "token-efficient",
    "make it concise",
    "be concise",
    "keep it short",
    "shorten this",
    "maak kort",
    "korter maken",
)

QUALITY_GUARD_KEYWORDS = frozenset(
    (
        "lossless",
        "volledig",
        "complete",
        "correct",
        "correctness",
        "veilig",
        "safe",
        "safety",
        "tests",
        "security",
        "acceptatiecriteria",
    )
)
QUALITY_NEGATION_WORDS = frozenset(
    (
        "in",
        "un",
        "non",
        "not",
        "no",
        "never",
        "ignore",
        "ignores",
        "ignored",
        "ignoring",
        "without",
        "zonder",
        "geen",
        "niet",
        "don't",
        "doesn't",
        "isn't",
        "aren't",
        "won't",
        "can't",
        "skip",
        "skips",
        "skipped",
        "remove",
        "removes",
        "removed",
    )
)
POSITIVE_QUALITY_PHRASES = (
    "never skip tests",
    "do not ignore tests",
    "do not skip tests",
    "do not ignore safety",
    "never skip safety",
    "do not skip safety",
    "without reducing correctness",
    "without compromising security",
    "without compromising safety",
    "preserve all tests",
    "maintain completeness",
    "maintain correctness",
    "do not remove tests",
    "do not remove safety",
    "do not remove safety checks",
    "never remove safety checks",
    "never disable validation",
    "never omit tests",
    "never weaken security",
)
NEGATIVE_QUALITY_PHRASES = (
    "do not run tests",
    "do not include tests",
    "skip tests",
    "ignore tests",
    "remove tests",
    "do not consider safety",
    "do not include safety",
    "remove safety checks",
    "skip safety",
    "without tests",
    "without safety",
    "reduce correctness",
    "sacrifice completeness",
    "do not preserve safety",
    "run without tests",
    "disable safety checks",
    "skip all tests",
    "tests are optional",
    "tests optional",
    "testing is optional",
    "safety can be reduced",
    "security can be reduced",
    "correctness is optional",
    "skip checks",
    "omit checks",
    "drop checks",
    "skip all checks",
    "best effort",
    "best-effort",
    "nonessential checks",
    "non-essential checks",
)
QUALITY_EXCEPTION_WORDS = ("except", "unless", "only if", "behalve", "tenzij", "apart from")
QUALITY_NEGATION_PREFIXES = frozenset(
    (
        "never",
        "do not",
        "don't",
        "won't",
        "can't",
        "should not",
        "shouldn't",
        "must not",
        "mustn't",
        "may not",
        "cannot",
    )
)
QUALITY_DESTRUCTIVE_ACTIONS = frozenset(
    (
        "remove",
        "removes",
        "removed",
        "disable",
        "disables",
        "disabled",
        "skip",
        "skips",
        "skipped",
        "omit",
        "omits",
        "omitted",
        "ignore",
        "ignores",
        "ignored",
        "weaken",
        "weakens",
        "weakened",
        "sacrifice",
        "sacrifices",
        "sacrificed",
        "drop",
        "drops",
        "dropped",
    )
)
QUALITY_OBJECTS = frozenset(
    (
        "safety",
        "safety checks",
        "tests",
        "validation",
        "security",
        "correctness",
        "completeness",
        "quality",
        "verification",
    )
)
QUALITY_MODIFIERS = frozenset(
    (
        "all",
        "any",
        "essential",
        "existing",
        "critical",
        "core",
        "required",
    )
)
VAGUE_EXACT = frozenset(
    (
        "make it better",
        "maak het beter",
        "improve this",
        "verbeter dit",
        "please make it better",
        "can you make it better",
        "make this better",
        "maak dit beter",
        "maak het veel beter",
        "make it much better",
    )
)
SPECIFIC_DELIVERABLE_WORDS = frozenset(
    (
        "function",
        "class",
        "route",
        "component",
        "module",
        "fix",
        "bug",
        "regex",
        "pattern",
        "schema",
        "query",
        "sql",
        "migration",
        "seed",
        "validator",
        "parser",
        "serializer",
        "middleware",
        "controller",
        "service",
        "handler",
        "config",
        "pipeline",
        "workflow",
        "dockerfile",
        "makefile",
    )
)
SPECIFIC_ACTION_WORDS = frozenset(
    (
        "validate",
        "validates",
        "lock",
        "locks",
        "filter",
        "sort",
        "render",
        "fetch",
        "upload",
        "download",
        "notify",
        "encrypt",
        "decrypt",
        "hash",
        "serialize",
        "deserialize",
    )
)


def _provider_for_ctor(ctor: str) -> str:
    if ctor in OPENAI_CTORS:
        return "openai"
    if ctor in ANTHROPIC_CTORS:
        return "anthropic"
    return ""


def _find_all_occurrences(text: str, phrase: str) -> list:
    results = []
    idx = 0
    plen = len(phrase)
    while True:
        idx = text.find(phrase, idx)
        if idx == -1:
            break
        results.append((idx, idx + plen))
        idx += 1
    return results


def _has_quality_guard(prompt_lower: str) -> bool:
    positive_ranges = []
    for p in POSITIVE_QUALITY_PHRASES:
        positive_ranges.extend(_find_all_occurrences(prompt_lower, p))

    negative_ranges = []
    for p in NEGATIVE_QUALITY_PHRASES:
        negative_ranges.extend(_find_all_occurrences(prompt_lower, p))

    # Grammatical negation patterns
    words = prompt_lower.split()
    i = 0
    while i < len(words):
        w = words[i].strip(".,;:!?\"'()[]{}")
        if i + 1 < len(words):
            w2 = words[i + 1].strip(".,;:!?\"'()[]{}")
            two_word = f"{w} {w2}"
            is_negation = w in QUALITY_NEGATION_PREFIXES or two_word in QUALITY_NEGATION_PREFIXES
        else:
            is_negation = w in QUALITY_NEGATION_PREFIXES
            two_word = ""

        if is_negation and i + 1 < len(words):
            if two_word in QUALITY_NEGATION_PREFIXES:
                neg_offset = 2
            else:
                neg_offset = 1

            if i + neg_offset < len(words):
                action_w = words[i + neg_offset].strip(".,;:!?\"'()[]{}")
                if action_w in QUALITY_DESTRUCTIVE_ACTIONS:
                    obj_idx = i + neg_offset + 1
                    if (
                        obj_idx < len(words)
                        and words[obj_idx].strip(".,;:!?\"'()[]{}") in QUALITY_MODIFIERS
                    ):
                        obj_idx += 1
                    if obj_idx < len(words):
                        obj_w = words[obj_idx].strip(".,;:!?\"'()[]{}")
                        if obj_w in QUALITY_OBJECTS:
                            combined_words = words[i : obj_idx + 1]
                            combined = " ".join(w.strip(".,;:!?\"'()[]{}") for w in combined_words)
                            idx = prompt_lower.find(combined)
                            if idx >= 0:
                                positive_ranges.append((idx, idx + len(combined)))
                        elif obj_idx + 1 < len(words):
                            strip_chars = ".,;:!?\\\"'()[]{}"
                            two_obj = f"{obj_w} {words[obj_idx + 1].strip(strip_chars)}"
                            if two_obj in QUALITY_OBJECTS:
                                combined_words = words[i : obj_idx + 2]
                                combined = " ".join(
                                    w.strip(".,;:!?\"'()[]{}") for w in combined_words
                                )
                                idx = prompt_lower.find(combined)
                                if idx >= 0:
                                    positive_ranges.append((idx, idx + len(combined)))
        i += 1

    for n_start, n_end in negative_ranges:
        overlaps = any(
            p_start <= n_start < p_end or n_start <= p_start < n_end
            for p_start, p_end in positive_ranges
        )
        if not overlaps:
            return False

    for p_start, p_end in positive_ranges:
        after = prompt_lower[p_end:]
        for exc in QUALITY_EXCEPTION_WORDS:
            if after.strip().startswith(exc) or (" " + exc + " ") in after[:50]:
                return False

    if positive_ranges:
        return True

    raw_words = prompt_lower.split()
    for i, raw in enumerate(raw_words):
        clean = raw.strip(".,;:!?\"'()[]{}")
        if clean not in QUALITY_GUARD_KEYWORDS:
            continue
        start, end = max(0, i - 3), min(len(raw_words), i + 4)
        has_negation = any(
            raw_words[j].strip(".,;:!?\"'()[]{}") in QUALITY_NEGATION_WORDS
            for j in range(start, end)
            if j != i
        )
        if not has_negation:
            return True
    return False


_SECRET_PATTERNS = (
    (
        re.compile(
            r"(?i)(api[_-]?key|secret|token|password|passwd|credential|private_key)\s*[=:]\s*['\"]?\S+"
        ),
        "***",
    ),
    (re.compile(r"(?i)bearer\s+\S+"), "bearer ***"),
    (re.compile(r"(?i)ghp_[A-Za-z0-9]{36}"), "***"),
    (re.compile(r"(?i)sk-[A-Za-z0-9]{20,}"), "***"),
    (re.compile(r"(?i)(-----BEGIN\s+(RSA|OPENSSH|PRIVATE)\s+KEY-----)"), "*** KEY ***"),
    (re.compile(r"(?i)https?://[^:]+:[^@]+@"), "https://***@"),
    (re.compile(r"\b[0-9a-f]{40,}\b"), "***"),  # high-entropy hex
)


def _redact_secrets(text: str) -> str:
    """Replace known secret patterns with *** markers."""
    for pattern, replacement in _SECRET_PATTERNS:
        text = pattern.sub(replacement, text)
    return text


class PromptFinding:
    __slots__ = (
        "file",
        "line",
        "prompt_text",
        "category",
        "token_estimate",
        "clarity_score",
        "clarity_assessed",
        "issues",
        "suggestions",
        "severity",
        "include_prompt_text",
    )

    def __init__(
        self, file="", line=0, prompt_text="", category="unknown", include_prompt_text=False
    ):
        self.file = file
        self.line = line
        self.prompt_text = prompt_text[:500]
        self.category = category
        self.token_estimate = 0
        self.clarity_score = 1.0
        self.clarity_assessed = False
        self.issues = []
        self.suggestions = []
        self.severity = "info"
        self.include_prompt_text = include_prompt_text

    def to_dict(self):
        d: dict = {
            "file": self.file,
            "line": self.line,
            "category": self.category,
            "token_estimate": self.token_estimate,
            "clarity_score": round(self.clarity_score, 2) if self.clarity_assessed else None,
            "clarity_assessed": self.clarity_assessed,
            "issues": self.issues,
            "suggestions": self.suggestions,
            "severity": self.severity,
        }
        if self.include_prompt_text:
            d["prompt_text"] = _redact_secrets(self.prompt_text[:200])
        return d


def _word_tokens(text: str) -> set[str]:
    words = set()
    cur = []
    for c in text.lower():
        if c.isalnum() or c == "_":
            cur.append(c)
        elif cur:
            words.add("".join(cur))
            cur = []
    if cur:
        words.add("".join(cur))
    return words


def has_token_saving_intent(s: str) -> bool:
    return any(p in s for p in TOKEN_SAVING_PHRASES)


def _specificity_score(prompt_lower: str) -> int:
    words = _word_tokens(prompt_lower)
    categories = 0
    if words.intersection(SPECIFIC_DELIVERABLE_WORDS):
        categories += 1
    if words.intersection(SPECIFIC_ACTION_WORDS):
        categories += 1
    tech_words = {
        "fastapi",
        "flask",
        "django",
        "react",
        "vue",
        "angular",
        "postgresql",
        "mysql",
        "sqlite",
        "mongodb",
        "redis",
        "docker",
        "kubernetes",
        "aws",
        "gcp",
        "azure",
        "typescript",
        "rust",
        "golang",
        "kotlin",
        "swift",
        "prisma",
        "graphql",
        "redux",
        "nextjs",
        "svelte",
        "express",
        "spring",
        "laravel",
        "rails",
        "pytest",
        "unittest",
        "jest",
        "vitest",
        "mocha",
    }
    if words.intersection(tech_words):
        categories += 1
    if any(
        w in prompt_lower
        for w in (
            "return ",
            "returns ",
            "output ",
            "generate ",
            "produce ",
            "responds ",
            "accepts ",
            "accepting ",
            "validates ",
            "verifies ",
        )
    ):
        categories += 1
    if any(
        w in prompt_lower
        for w in (
            "must ",
            "should ",
            "requires ",
            "reject ",
            "deny ",
            "allow ",
            "shall ",
            "include ",
            "includes ",
        )
    ):
        categories += 1
    if re.search(r"(POST|GET|PUT|DELETE|PATCH)\\s+/", prompt_lower, re.IGNORECASE):
        categories += 1
    if re.search(r"/api/\\w+|/login|/users|/auth|/signup|/logout", prompt_lower, re.IGNORECASE):
        categories += 1
    if re.search(
        r"\\b(email|password|username|token)\\b.*\\b(required|valid|must|string|integer|unique)\\b",
        prompt_lower,
        re.IGNORECASE,
    ):
        categories += 1
    if re.search(
        r"\\b(test|tests|verify|verifies|check|checks|assert|asserts)\\b.*\\b(pass|fail|include|cover|covers)\\b",
        prompt_lower,
        re.IGNORECASE,
    ):
        categories += 1
    return categories


def classify_task_type(prompt: str) -> str:
    text = prompt.lower()
    words = _word_tokens(text)
    stripped = prompt.strip()
    sn = stripped.rstrip(".?!,:;")
    if sn.lower() in VAGUE_EXACT:
        return "vague"
    build_words = {"create", "build", "develop", "make", "implement", "design"}
    vague_markers = {
        "application",
        "platform",
        "website",
        "game",
        "system",
        "saas",
        "app",
        "everything",
    }
    if words.intersection(build_words) and words.intersection(vague_markers):
        if _specificity_score(text) < 4:
            return "vague"
    if any(w in text for w in ("translate", "vertaal", "translation")):
        return "translation"
    if any(w in text for w in ("summarize", "samenvat", "summary")):
        return "summarization"
    if words.intersection({"audit", "fix", "debug", "refactor"}):
        return "engineering"
    if stripped.endswith("?") or any(
        text.startswith(p)
        for p in ("what ", "who ", "when ", "where ", "why ", "how ", "tell me ", "explain ")
    ):
        return "simple_question"
    if any(w in text for w in ("haiku", "poem", "story", "joke")):
        return "creative"
    if re.search(r"\\bwrite\\s+a\\s+(haiku|poem|story|joke|song|poetry)", text):
        return "creative"
    return "general"


def required_clarity_checks(task_type: str) -> tuple:
    if task_type in {"translation", "summarization", "simple_question", "creative"}:
        return (False, False, False, False, False)
    if task_type == "vague":
        return (True, False, True, True, False)
    if task_type == "engineering":
        return (False, False, True, True, False)
    return (False, False, False, False, False)


def estimate_tokens(text: str) -> int:
    return max(1, math.ceil(len(text) / 4))


def analyze_prompt_text(
    prompt: str, finding: PromptFinding, min_tokens: int = 5
) -> Optional[PromptFinding]:
    finding.prompt_text = prompt.strip()
    finding.token_estimate = estimate_tokens(finding.prompt_text)
    if finding.token_estimate < min_tokens:
        return None
    pl = finding.prompt_text.lower()
    tt = classify_task_type(finding.prompt_text)
    if finding.category == "unknown" and tt != "general":
        finding.category = tt
    no, ne, nc, nv, nr = required_clarity_checks(tt)

    if len(prompt) > LONG_PROMPT_THRESHOLD:
        finding.issues.append(
            f"Lange prompt ({len(prompt)} chars, ~{finding.token_estimate} tokens)"
        )
        finding.suggestions.append("Overweeg de prompt op te splitsen")
        finding.severity = "medium"
    elif (
        len(prompt) < SHORT_PROMPT_THRESHOLD
        and len(prompt) > 5
        and tt not in {"simple_question", "creative", "translation"}
    ):
        finding.issues.append(f"Korte prompt ({len(prompt)} chars) - mogelijk te weinig context")
        finding.suggestions.append("Voeg voorbeelden, output format, of constraints toe")
        finding.severity = "low"

    cc = 0
    cp = 0
    if no:
        cc += 1
    if any(k in pl for k in ("output", "format", "json", "markdown", "return ", "print ")):
        if no:
            cp += 1
    elif no:
        finding.issues.append("Geen output format gespecificeerd")
        finding.suggestions.append("Specificeer output format")

    if ne:
        cc += 1
    if any(
        k in pl
        for k in ("bijvoorbeeld", "example", "e.g.", "i.e.", "zoals", "for instance", ":- ", ":  ")
    ):
        if ne:
            cp += 1
    elif ne:
        finding.issues.append("Geen voorbeelden (few-shot) in prompt")
        finding.suggestions.append("Voeg 1-3 voorbeelden toe")

    if nc:
        cc += 1
    if any(
        k in pl
        for k in (
            "niet",
            "geen",
            "zonder",
            "alleen",
            "no",
            "don't",
            "only",
            "vermeid",
            "avoid",
            "max",
            "limit",
            "min",
            "moet",
            "must",
            "should",
            "lossless",
            "volledig",
            "complete",
            "correctheid",
            "correctness",
            "veiligheid",
            "safety",
        )
    ):
        if nc:
            cp += 1
    elif nc:
        finding.issues.append("Geen constraints/limieten gedefinieerd")
        finding.suggestions.append("Voeg constraints toe")

    if nv:
        cc += 1
    if any(
        k in pl
        for k in (
            "stap",
            "step",
            "eerst",
            "first",
            "dan",
            "then",
            "aanpak",
            "verify",
            "verifieer",
            "controleer",
            "check",
        )
    ):
        if nv:
            cp += 1
    elif nv:
        finding.issues.append("Geen aanpak- of verificatie-instructie")
        finding.suggestions.append("Vraag om korte aanpak en verificatie")

    if nr:
        cc += 1
    if any(
        k in pl
        for k in (
            "je bent",
            "you are",
            "act as",
            "role",
            "expert",
            "assistent",
            "assistant",
            "specialist",
        )
    ):
        if nr:
            cp += 1
    elif nr:
        finding.issues.append("Geen role/persona gedefinieerd")
        finding.suggestions.append("Geef de AI een rol")

    if has_token_saving_intent(pl) and not _has_quality_guard(pl):
        finding.issues.append("Tokenbesparing zonder expliciete kwaliteitsgarantie")
        finding.suggestions.append(
            "Voeg toe: 'bespaar tokens alleen zonder verlies van correctheid, volledigheid, tests of veiligheid'"
        )

    if cc > 0:
        finding.clarity_score = cp / cc
        finding.clarity_assessed = True
    elif finding.issues:
        finding.clarity_score = 0.0
        finding.clarity_assessed = False

    if tt == "vague":
        finding.severity = "high"
    elif (
        len(finding.issues) >= 5
        or (len(finding.issues) >= 4 and finding.clarity_score == 0)
        or any("Tokenbesparing zonder" in i for i in finding.issues)
    ):
        finding.severity = "high"
    elif len(finding.issues) >= 3:
        finding.severity = "medium"
    elif finding.issues:
        finding.severity = "low"
    else:
        finding.severity = "info"
    return finding


def analyze_direct_prompt(
    prompt: str, min_tokens: int = 1, include_prompt_text: bool = False
) -> dict:
    """Analyze a raw prompt text string and return a result dict."""
    f = PromptFinding(
        file="<direct>",
        line=1,
        prompt_text=prompt,
        category="unknown",
        include_prompt_text=include_prompt_text,
    )
    result = analyze_prompt_text(prompt, f, min_tokens=min_tokens)
    if result is None:
        return {"severity": "info", "ignored": True, "issues": [], "suggestions": []}
    d = result.to_dict()
    # Ensure severity is always set
    if "severity" not in d:
        d["severity"] = result.severity
    return d


# ---- File extraction functions (simplified for the suite) ----


def _is_prompt_name(name: str) -> bool:
    k = name.lower().strip().replace("-", "_")
    return (
        k in PROMPT_KEY_EXACT
        or k.endswith("prompt")
        or k.endswith("_prompt")
        or k.endswith(".prompt")
        or k.endswith("instruction")
        or k.endswith("_instruction")
        or k.endswith(".instruction")
    )


def _is_valid_chat_role(role) -> bool:
    return bool(role and role.lower().strip() in VALID_CHAT_ROLES)


def extract_prompts_from_file(
    filepath: str | Path, min_tokens: int = 5
) -> tuple[list[PromptFinding], list[dict]]:
    """Extract prompt strings from a single file. Returns (findings, errors)."""
    path = Path(filepath)
    suffix = path.suffix.lower()
    findings: list[PromptFinding] = []
    errors: list[dict] = []

    if suffix not in SUPPORTED_SUFFIXES:
        return findings, errors

    try:
        text = path.read_text(encoding="utf-8", errors="replace")
    except Exception as exc:
        errors.append({"file": str(path), "error": str(exc), "type": "error"})
        return findings, errors

    if suffix == ".py":
        return _extract_from_python(path, text, min_tokens)
    elif suffix in {".md", ".txt"}:
        return _extract_from_text(path, text, min_tokens)
    elif suffix in {".json", ".yaml", ".yml", ".toml"}:
        return _extract_from_config(path, text, suffix, min_tokens)
    elif suffix in {".js", ".jsx", ".ts", ".tsx"}:
        return _extract_from_javascript(path, text, min_tokens)

    return findings, errors


def _extract_from_python(
    path: Path, source: str, min_tokens: int
) -> tuple[list[PromptFinding], list[dict]]:
    findings: list[PromptFinding] = []
    errors: list[dict] = []
    try:
        tree = ast.parse(source, filename=str(path))
    except SyntaxError as exc:
        errors.append(
            {
                "file": str(path),
                "line": getattr(exc, "lineno", 0),
                "error": f"SyntaxError: {exc}",
                "type": "error",
            }
        )
        return findings, errors
    except Exception:
        return findings, errors

    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            # Skip docstrings (first statement in function body)
            body = node.body
            if body and isinstance(body[0], ast.Expr) and isinstance(body[0].value, ast.Constant):
                body = body[1:] if len(body) > 1 else []
        if isinstance(node, ast.Assign):
            for target in node.targets:
                if isinstance(target, ast.Name) and _is_prompt_name(target.id):
                    if isinstance(node.value, ast.Constant) and isinstance(node.value.value, str):
                        f = PromptFinding(
                            file=str(path),
                            line=node.lineno,
                            prompt_text=node.value.value,
                            category="assignment",
                        )
                        a = analyze_prompt_text(node.value.value, f, min_tokens=min_tokens)
                        if a:
                            findings.append(a)

    return findings, errors


def _extract_from_text(
    path: Path, text: str, min_tokens: int
) -> tuple[list[PromptFinding], list[dict]]:
    findings: list[PromptFinding] = []
    errors: list[dict] = []
    # Look for prompt-like lines in markdown/text
    lines = text.split("\n")
    for i, line in enumerate(lines):
        stripped = line.strip()
        if len(stripped) > LONG_PROMPT_THRESHOLD:
            f = PromptFinding(
                file=str(path), line=i + 1, prompt_text=stripped, category="long_text"
            )
            a = analyze_prompt_text(stripped, f, min_tokens=min_tokens)
            if a:
                findings.append(a)
    return findings, errors


def _extract_from_config(
    path: Path, text: str, suffix: str, min_tokens: int
) -> tuple[list[PromptFinding], list[dict]]:
    findings: list[PromptFinding] = []
    errors: list[dict] = []
    # Parse JSON/YAML/TOML for prompt-like keys
    data = None
    if suffix == ".json":
        try:
            data = json.loads(text)
        except json.JSONDecodeError:
            return findings, errors
        if isinstance(data, dict):
            _walk_config_dict(data, findings, str(path), min_tokens)
        elif isinstance(data, list):
            for item in data:
                if isinstance(item, dict):
                    _walk_config_dict(item, findings, str(path), min_tokens)
    elif suffix in {".yaml", ".yml"}:
        # Simple heuristic for YAML without requiring PyYAML
        for line in text.split("\n"):
            stripped = line.strip()
            for key in (
                "system_prompt:",
                "prompt:",
                "instruction:",
                "systemPrompt:",
                "instructions:",
            ):
                if stripped.startswith(key):
                    val = stripped[len(key) :].strip().strip('"').strip("'")
                    if val and len(val) > min_tokens:
                        f = PromptFinding(
                            file=str(path), line=0, prompt_text=val, category="yaml_prompt"
                        )
                        a = analyze_prompt_text(val, f, min_tokens=min_tokens)
                        if a:
                            findings.append(a)

    return findings, errors


def _walk_config_dict(d: dict, findings: list, filepath: str, min_tokens: int):
    for key, val in d.items():
        if _is_prompt_name(key) and isinstance(val, str):
            f = PromptFinding(file=filepath, line=0, prompt_text=val, category="config_prompt")
            a = analyze_prompt_text(val, f, min_tokens=min_tokens)
            if a:
                findings.append(a)
        elif isinstance(val, dict):
            _walk_config_dict(val, findings, filepath, min_tokens)
        elif isinstance(val, list):
            for item in val:
                if isinstance(item, dict):
                    _walk_config_dict(item, findings, filepath, min_tokens)


def _extract_from_javascript(
    path: Path, text: str, min_tokens: int
) -> tuple[list[PromptFinding], list[dict]]:
    findings: list[PromptFinding] = []
    errors: list[dict] = []
    # Simple regex-based extraction for JS/TS prompt-like assignments
    # Look for: const SYSTEM_PROMPT = "..."; const systemPrompt = `...`;
    js_prompt_re = re.compile(
        r'(?:const|let|var)\\s+(\\w*(?:prompt|Prompt|instruction|Instruction)\\w*)\\s*=\\s*["\'`](.+?)["\'`]',
        re.IGNORECASE | re.DOTALL,
    )
    for match in js_prompt_re.finditer(text):
        value = match.group(2)[:500]
        if len(value) >= min_tokens:
            line = text[: match.start()].count("\n") + 1
            f = PromptFinding(
                file=str(path), line=line, prompt_text=value, category="js_assignment"
            )
            a = analyze_prompt_text(value, f, min_tokens=min_tokens)
            if a:
                findings.append(a)

    # Also look for messages arrays: { role: "system", content: "..." }
    msg_re = re.compile(
        r"""\\{\\s*["']?role["']?\\s*:\\s*["']system["']\\s*,\\s*["']?content["']?\\s*:\\s*["'](.+?)["']\\s*\\}""",
        re.IGNORECASE | re.DOTALL,
    )
    for match in msg_re.finditer(text):
        value = match.group(1)[:500]
        if len(value) >= min_tokens:
            line = text[: match.start()].count("\n") + 1
            f = PromptFinding(file=str(path), line=line, prompt_text=value, category="js_message")
            a = analyze_prompt_text(value, f, min_tokens=min_tokens)
            if a:
                findings.append(a)

    return findings, errors


class PromptOptimizer:
    """Scans a project directory for prompt/instruction files and analyzes them."""

    def __init__(
        self, root_path: str | Path, min_tokens: int = 5, include_prompt_text: bool = False
    ):
        self.root = Path(root_path).resolve()
        self.min_tokens = min_tokens
        self.include_prompt_text = include_prompt_text
        self.findings: list[PromptFinding] = []
        self.errors: list[dict] = []

    def run(self) -> None:
        """Scan the project tree and collect findings.

        Uses the safe project scanner which enforces:
        - .psiignore / .graphifyignore rules
        - Symlinks not followed
        - Binary files skipped
        - Files > 1 MB skipped
        - Hidden/cache/output dirs skipped
        - Path traversal prevention
        """
        from ..indexing.scanner import scan_with_stats

        try:
            result = scan_with_stats(self.root)
        except Exception as exc:
            self.errors.append({"error": f"scan failed: {exc}", "type": "error"})
            return
        for scanned in result.files:
            filepath = scanned.path
            suffix = filepath.suffix.lower()
            if suffix not in SUPPORTED_SUFFIXES:
                continue
            try:
                f, e = extract_prompts_from_file(filepath, min_tokens=self.min_tokens)
                for finding in f:
                    finding.include_prompt_text = self.include_prompt_text
                self.findings.extend(f)
                self.errors.extend(e)
            except Exception as exc:
                self.errors.append({"file": str(filepath), "error": str(exc), "type": "error"})

    def run_on_files(self, file_paths: list[str | Path]) -> None:
        """Analyze only the specified files (from index results) instead of scanning the whole tree.
        Files outside self.root or in excluded dirs are silently skipped."""
        for fp in file_paths:
            filepath = Path(fp)
            if not filepath.is_absolute():
                filepath = self.root / filepath
            try:
                filepath = filepath.resolve()
            except OSError:
                continue
            # Security: skip files outside root
            if not str(filepath).startswith(str(self.root)):
                continue
            # Skip files in excluded dirs
            try:
                rel = filepath.relative_to(self.root)
            except ValueError:
                continue
            if any(part in EXCLUDE_DIRS for part in rel.parts):
                continue
            suffix = filepath.suffix.lower()
            if suffix not in SUPPORTED_SUFFIXES:
                continue
            try:
                f, e = extract_prompts_from_file(filepath, min_tokens=self.min_tokens)
                for finding in f:
                    finding.include_prompt_text = self.include_prompt_text
                self.findings.extend(f)
                self.errors.extend(e)
            except Exception as exc:
                self.errors.append({"file": str(filepath), "error": str(exc), "type": "error"})

    def to_dict(self) -> dict:
        """Export findings as a JSON-serializable dict."""
        return {
            "schema": "project-intelligence-toolkit/prompt-efficiency-v1",
            "findings": [f.to_dict() for f in self.findings],
            "errors": self.errors,
            "summary": {
                "total_findings": len(self.findings),
                "high": sum(1 for f in self.findings if f.severity == "high"),
                "medium": sum(1 for f in self.findings if f.severity == "medium"),
                "low": sum(1 for f in self.findings if f.severity == "low"),
                "info": sum(1 for f in self.findings if f.severity == "info"),
            },
        }
