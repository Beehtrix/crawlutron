"""Bite: build_assert.py refuses a build with no SELECTOR selected.

It proves the refusal message only; the Dockerfile COPY contract is
tests/test_dockerfile_contract.py.
"""

from __future__ import annotations

from tests._support._scripted import Door, assert_refusal, scripted_module


def test_an_unselected_build_assert_refusal_is_named():
    """build_assert.py names the missing SELECTOR instead of failing obscurely."""
    result = scripted_module("scripts.release.build_assert", door=Door(scrub=("SELECTOR",)))
    assert_refusal(result, exit_code=2, says="ERROR: SELECTOR environment variable is required")
