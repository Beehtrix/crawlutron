"""Bite: install-graph retry probe.

Invokes scripts/release/install_graph.py without NAME and asserts the
specific refusal message.
"""

from __future__ import annotations

from tests._support._scripted import Door, assert_refusal, scripted_module


def test_install_graph_retry_probe_refusal_message():
    """install_graph.py refuses when NAME is missing."""
    result = scripted_module("scripts.release.install_graph", door=Door(scrub=("NAME", "VERSION")))
    assert_refusal(result, exit_code=2, says="ERROR: NAME environment variable is required")
