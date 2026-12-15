"""Bite: missing member dep.

A pin on a dependency the version registry does not carry is refused with the
exact `unregistered dependency` diagnostic, naming the file and line.
"""

from __future__ import annotations

from tests.release_bites.conftest import PinTree, assert_pin_refusal

WORKFLOW_NAME = "pvtest_member_dep.yml"
DEPENDENCY = "owner/unregistered-dep"
SHA = "a1b2c3d4e5f6a7b8c9d0e1f2a3b4c5d6e7f8a9b0"


def test_missing_member_dep_refusal_message(pin_tree: PinTree):
    """pin_verify check names the unregistered dependency as its sole error."""
    assert_pin_refusal(
        pin_tree,
        WORKFLOW_NAME,
        f"      - uses: {DEPENDENCY}@{SHA}",
        f"unregistered dependency {DEPENDENCY}",
    )
