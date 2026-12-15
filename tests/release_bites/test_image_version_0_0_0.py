"""Bite: image version 0.0.0.

A pin whose tag comment drifts from the registry version is refused with the
exact `registry says` diagnostic, naming the file and line.
"""

from __future__ import annotations

from tests.release_bites.conftest import PinTree, assert_pin_refusal

WORKFLOW_NAME = "pvtest_version.yml"
DEPENDENCY = "actions/checkout"


def test_image_version_0_0_0_refusal_message(pin_tree: PinTree):
    """pin_verify check names the registry version for a drifting pin comment."""
    sha, version = pin_tree.pin(DEPENDENCY)
    assert_pin_refusal(
        pin_tree,
        WORKFLOW_NAME,
        f"      - uses: {DEPENDENCY}@{sha}  # v0.0.0",
        f"{DEPENDENCY} declares '0.0.0', registry says {version!r}",
    )
