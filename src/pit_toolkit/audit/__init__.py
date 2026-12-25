"""Project Intelligence Toolkit — Combined Audit module.

Runs indexing first, then prompt efficiency analysis on relevant files,
and generates a combined PROJECT_AUDIT_REPORT.md.
"""

from ._auditor import run_combined_audit

__all__ = ["run_combined_audit"]
