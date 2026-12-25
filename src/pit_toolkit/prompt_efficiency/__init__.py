"""Project Intelligence Toolkit — Prompt Efficiency module.

Analyzes prompt files, instructions, and AI workflow text for token waste,
vague wording, missing quality guards, and unsafe compression patterns.
"""

from ._protect import MAKER
from ._optimizer import (
    PromptFinding,
    PromptOptimizer,
    analyze_direct_prompt,
    analyze_prompt_text,
    estimate_tokens,
)

__all__ = [
    "MAKER", "PromptFinding", "PromptOptimizer", "analyze_direct_prompt",
    "analyze_prompt_text", "estimate_tokens",
]
