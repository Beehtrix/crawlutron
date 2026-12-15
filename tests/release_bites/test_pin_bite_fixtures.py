"""Bite: every pin-bite fixture renders as parseable YAML.

Mutant: a shared ``- uses:`` prefix in the template and the callers renders ``- uses:       - uses:``.
"""

from __future__ import annotations

import pytest
import yaml

from tests.release_bites.conftest import PinTree, render_pin_bite_workflow


@pytest.mark.parametrize("kind", ("unregistered", "invalid-sha", "drifting-version"))
def test_each_pin_bite_fixture_renders_parseable_yaml(pin_tree: PinTree, kind: str) -> None:
    """Every pin-bite step line renders into YAML whose step is one uses mapping."""
    sha, version = pin_tree.pin("actions/checkout")
    fixtures = {
        "unregistered": (
            f"      - uses: owner/unregistered-dep@{sha}",
            f"owner/unregistered-dep@{sha}",
        ),
        "invalid-sha": (
            f"      - uses: actions/checkout@not-a-sha  # v{version}",
            "actions/checkout@not-a-sha",
        ),
        "drifting-version": (
            f"      - uses: actions/checkout@{sha}  # v0.0.0",
            f"actions/checkout@{sha}",
        ),
    }
    pin_line, expected_uses = fixtures[kind]
    document = yaml.safe_load(render_pin_bite_workflow(pin_line))
    assert document["jobs"]["j"]["steps"][0] == {"uses": expected_uses}
