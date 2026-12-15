"""Bite: invalid workflow key.

A pin that is not a commit SHA is refused with the exact `is not a commit SHA`
diagnostic, naming the file and line that carries it.
"""

from __future__ import annotations

from tests.release_bites.conftest import PinTree, assert_pin_refusal

WORKFLOW_NAME = "pvtest_invalid_key.yml"
DEPENDENCY = "actions/checkout"


def test_invalid_workflow_key_refusal_message(pin_tree: PinTree):
    """pin_verify check names the bad pin as its sole error."""
    _, version = pin_tree.pin(DEPENDENCY)
    assert_pin_refusal(
        pin_tree,
        WORKFLOW_NAME,
        f"      - uses: {DEPENDENCY}@not-a-sha  # v{version}",
        f"{DEPENDENCY} pin 'not-a-sha' is not a commit SHA",
    )
