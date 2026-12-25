#!/usr/bin/env python3
"""
Central maker constant for Project Intelligence Toolkit.
Exports MAKER = "SmokerGreenOG" for all modules to reference.
"""

import hashlib
import sys

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")

_EXPECTED_HASH = "53b3b002ec207a652daf7d75f6ff0252e3d8d5d2f094eecd9f1220a0dd90da05"

_actual_maker = "SmokerGreenOG"
_actual_hash = hashlib.sha256(_actual_maker.encode("utf-8")).hexdigest()

if _actual_hash != _EXPECTED_HASH:
    print(
        f"\n{'=' * 60}",
        "\U0001f512 PROJECT INTELLIGENCE TOOLKIT ATTRIBUTION CHECK FAILED",
        f"{'=' * 60}",
        "",
        "  The central maker constant has been tampered with.",
        "  Expected: SmokerGreenOG",
        f"  Found:    {_actual_maker}",
        "",
        "  Restore the original value to use Project Intelligence Toolkit.",
        f"{'=' * 60}",
        sep="\n",
    )
    raise ImportError("Integrity check failed")

__all__ = ["MAKER"]
MAKER = _actual_maker
