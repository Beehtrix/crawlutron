"""Bite: coverage source regression.

`coverage_reports.py` refuses to build reports when the combined coverage data is
absent, with the exact diagnostic naming the file it looked for.
"""

from __future__ import annotations

from pathlib import Path

from tests._support._scripted import Door, assert_refusal, scripted_module


def test_missing_coverage_data_refusal_message(scripts_tree: Path):
    """The report step fails naming the missing `.coverage` file and its location."""
    result = scripted_module("scripts.coverage_reports", door=Door(cwd=scripts_tree))
    assert_refusal(
        result,
        exit_code=1,
        lines=(f"ERROR: Coverage data file not found at {scripts_tree / '.coverage'}",),
    )
