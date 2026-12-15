"""Bite: id-token rehearsal — exact summary and GITHUB_OUTPUT payloads."""

from __future__ import annotations

from pathlib import Path

from scripts.release.emit_roster import TAG_TREE_MISMATCH
from tests._support._scripted import Door, assert_refusal, scripted_module

ABSENT_TAG = "v0.0.0-no-package-carries-this"


def test_absent_tag_rev_parse_failure_is_refused(tmp_path: Path):
    """A tag that fails rev-parse must refuse, not skip the guard (fail closed)."""
    github_output = tmp_path / "github_output"
    door = Door(
        overrides={
            "RELEASE_TAG": ABSENT_TAG,
            "GITHUB_EVENT_NAME": "workflow_dispatch",
            "GITHUB_OUTPUT": str(github_output),
        }
    )
    assert_refusal(
        scripted_module("scripts.release.emit_roster", door=door),
        exit_code=4,
        says=TAG_TREE_MISMATCH,
    )
