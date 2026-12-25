"""Importance scoring for project files.

Ranks files by role in the project (entry points, configs, security/auth)
rather than just by size. Used in graph building and audit reports.
"""

from __future__ import annotations

import re
from pathlib import Path

# Filenames that indicate an entry point (high importance)
ENTRY_POINT_FILES = frozenset(
    {
        "main.py",
        "app.py",
        "cli.py",
        "__main__.py",
        "__init__.py",
        "index.js",
        "index.jsx",
        "index.ts",
        "index.tsx",
        "server.py",
        "server.js",
        "server.ts",
        "manage.py",
        "wsgi.py",
        "asgi.py",
        "setup.py",
        "setup.cfg",
        "pyproject.toml",
        "dockerfile",
        "docker-compose.yml",
        "docker-compose.yaml",
        "makefile",
        "cmakelists.txt",
    }
)

# Config / manifest files (medium-high importance)
CONFIG_FILES = frozenset(
    {
        "config.py",
        "settings.py",
        "configuration.py",
        ".env.example",
        ".env.sample",
        "package.json",
        "tsconfig.json",
        ".babelrc",
        "vite.config.ts",
        "vite.config.js",
        "next.config.js",
        "webpack.config.js",
        "rollup.config.js",
        "pom.xml",
        "build.gradle",
        "cargo.toml",
        "go.mod",
        "go.sum",
    }
)

# Security, auth, payment files (highest importance)
SECURITY_FILES = frozenset(
    {
        "security.py",
        "auth.py",
        "authentication.py",
        "authorization.py",
        "permissions.py",
        "payment.py",
        "billing.py",
        "checkout.py",
        "encryption.py",
        "crypto.py",
        "oauth.py",
        "jwt.py",
        "saml.py",
        "middleware.py",
        "guard.py",
        "secret.py",
        "secrets.py",
        "vault.py",
        "audit.py",
        "compliance.py",
    }
)

# Pattern for detecting "security" or "auth" in the path
_SECURITY_PATH_RE = re.compile(
    r"(?:^|/|\\)(?:security|auth|oauth|jwt|secret|vault|payment|billing|"
    r"encrypt|decrypt|login|signup|saml|oidc|permission|rbac|acl|"
    r"middleware|guard|firewall|gateway|ratelimit)(?:s|_|-)?"
    r"(?:\.\w+)?$",
    re.IGNORECASE,
)

_IMPORTANT_PATH_RE = re.compile(
    r"(?:^|/|\\)(?:config|settings|constant|enum|schema|"
    r"model|entity|dto|viewmodel|"
    r"repository|service|provider|factory|"
    r"strategy|controller|handler|resolver|"
    r"route|router|endpoint|api|graphql|"
    r"plugin|extension|module|bundle|"
    r"test|spec|e2e|integration|fixture|"
    r"migration|seed|data|"
    r"dockerfile|makefile|cmake)",
    re.IGNORECASE,
)

# Path segments that indicate documentation (lower importance)
_DOC_PATH_RE = re.compile(
    r"(?:^|/|\\)(?:docs?|documentation|wiki|guide|manual|help|examples?)"
    r"(?:/|\\)",
    re.IGNORECASE,
)

# Path segments that indicate generated code (lowest importance)
_GENERATED_PATH_RE = re.compile(
    r"(?:^|/|\\)(?:generated|gen|proto|pb|swagger|openapi|"
    r"output|dist|build|compiled|bundles?)"
    r"(?:/|\\)",
    re.IGNORECASE,
)


def score_importance(relative_path: str, size: int) -> float:
    """Score a file's importance from 0.0 (noise) to 10.0 (critical).

    Factors considered:
    - Base score from filename and path patterns
    - Bonus for entry points (main, cli, app)
    - Bonus for security/auth/payment files
    - Bonus for config files
    - Penalty for generated code, docs, test fixtures
    """
    score = 3.0  # default moderate importance
    lower_path = relative_path.lower().replace("\\", "/")
    filename = Path(lower_path).name

    # --- HIGHEST: Entry points ---
    if filename in ENTRY_POINT_FILES:
        # __init__.py is important but not as critical as main/cli/app
        if filename == "__init__.py":
            score = 7.0
        else:
            score = 9.0

    # --- HIGH: Security / auth / payment ---
    if filename in SECURITY_FILES:
        score = max(score, 9.0)
    if _SECURITY_PATH_RE.search(lower_path):
        score = max(score, 8.0)

    # --- HIGH-MEDIUM: Config files ---
    if filename in CONFIG_FILES:
        score = max(score, 7.5)
    # pyproject.toml, package.json are also entry/config
    if filename in ("pyproject.toml", "package.json", "cargo.toml", "go.mod"):
        score = max(score, 8.0)

    # --- MEDIUM: Important paths ---
    if _IMPORTANT_PATH_RE.search(lower_path):
        score = max(score, 6.0)

    # --- MEDIUM-LOW: Documentation ---
    if _DOC_PATH_RE.search(lower_path):
        score = min(score, 5.0)

    # --- LOW: Generated code ---
    if _GENERATED_PATH_RE.search(lower_path) or filename.endswith(".pb.go"):
        score = min(score, 2.0)

    # --- Size bonus: larger files within reason ---
    # Files 1KB-500KB get a small bonus (they're likely substantive)
    if 1024 <= size <= 500_000:
        score += 0.5
    # Very large files (>500KB) might be bundles or data, slight penalty
    elif size > 500_000:
        score -= 0.5

    # --- Lockfiles: interesting but lower priority ---
    if filename in ("package-lock.json", "yarn.lock", "pnpm-lock.yaml", "poetry.lock"):
        score = 5.0

    # Clamp to [0.0, 10.0]
    return max(0.0, min(10.0, score))


def rank_files(files: list, top_n: int = 10) -> list[dict]:
    """Rank scanned files by importance score, returning top_n."""
    scored = []
    for f in files:
        rel_path = getattr(f, "relative_path", f.get("relative_path", ""))
        size = getattr(f, "size", f.get("size", 0))
        scored.append(
            {
                "path": rel_path,
                "size": size,
                "score": score_importance(rel_path, size),
            }
        )
    scored.sort(key=lambda x: -x["score"])
    return scored[:top_n]


def label_for_score(score: float) -> str:
    """Return a human-readable label for an importance score."""
    if score >= 9.0:
        return "critical"
    if score >= 7.5:
        return "high"
    if score >= 6.0:
        return "medium"
    if score >= 4.0:
        return "normal"
    return "low"
