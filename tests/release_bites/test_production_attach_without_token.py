"""Bite: production-mode attach without token.

Invokes scripts/release/release_artifacts.py without GH_TOKEN and asserts
the specific credential-refusal message.
"""

from __future__ import annotations

from tests._support._scripted import Door, assert_refusal, scripted_module


def test_production_attach_without_token_refusal_message():
    """release_artifacts.py refuses when GH_TOKEN is missing."""
    door = Door(overrides={"TAG": "test-v1.0.0"}, scrub=("GH_TOKEN",))
    run = scripted_module("scripts.release.release_artifacts", door=door)
    assert_refusal(run, exit_code=2, says="ERROR: GH_TOKEN environment variable is required")
