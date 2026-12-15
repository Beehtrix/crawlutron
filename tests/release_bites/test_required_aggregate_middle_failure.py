"""Bite: required-aggregate middle-failure.

Invokes scripts/release/install_graph.py with NAME set but VERSION missing
and asserts the specific refusal message.
"""

from __future__ import annotations

from tests._support._scripted import Door, assert_refusal, scripted_module


def test_required_aggregate_middle_failure_refusal_message():
    """install_graph.py refuses when VERSION is missing."""
    result = scripted_module("scripts.release.install_graph", door=Door(overrides={"NAME": "crawlutron"}))
    assert_refusal(result, exit_code=2, says="ERROR: VERSION environment variable is required")
