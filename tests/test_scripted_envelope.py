"""The shared refusal envelope must tell a refusal, a crash and a success apart.

Each row names the mutant it kills: a helper keyed off stderr text, one that accepts a
traceback, one that lets the other stream carry a payload, and transposable fields.
"""

from __future__ import annotations

import inspect

import pytest

from tests._support._scripted import (
    Door,
    ScriptedResult,
    assert_env_refusal,
    assert_no_traceback,
    assert_refusal,
    assert_success,
)


def _refusal(code: int = 2, says: str = "ERROR: SELECTOR environment variable is required") -> ScriptedResult:
    """A measured refusal: exit 2, the cause on stderr, an empty stdout."""
    return ScriptedResult(code, "", f"{says}\n")


def _success(payload: str = '{"request_id":"r1"}') -> ScriptedResult:
    """A measured success: exit 0, the payload on stdout, an empty stderr."""
    return ScriptedResult(0, f"{payload}\n", "")


def test_a_refusal_names_its_cause_and_leaves_the_payload_stream_empty() -> None:
    assert_refusal(_refusal(), exit_code=2, says="SELECTOR environment variable is required")


def test_an_exit_zero_never_passes_a_refusal_assertion() -> None:
    """Mutant: a helper that swallows the exit code and reports only stderr."""
    quiet_success = ScriptedResult(0, "", "nothing to report\n")
    with pytest.raises(AssertionError, match="expected exit 2, got 0"):
        assert_refusal(quiet_success, exit_code=2)


def test_a_traceback_on_stderr_is_never_a_refusal() -> None:
    """Mutant: restoring a widened ``except Exception`` so the crash reaches stderr."""
    crashed = ScriptedResult(1, "", "Traceback (most recent call last):\n  ...\nRuntimeError: boom\n")
    with pytest.raises(AssertionError, match="crashed instead of refusing"):
        assert_refusal(crashed, exit_code=1)


def test_a_refusal_that_also_wrote_a_payload_is_refused() -> None:
    """Mutant: a refusal path that writes the payload anyway; emptiness is structural."""
    leaking = ScriptedResult(2, '{"request_id":"r1"}', "ERROR: refused\n")
    with pytest.raises(AssertionError, match="left a payload on the other stream"):
        assert_refusal(leaking, exit_code=2)


def test_the_cause_and_the_exit_code_are_keyword_only_so_they_cannot_transpose() -> None:
    """A parametrized tuple read positionally would swap exit and message silently."""
    parameters = inspect.signature(assert_refusal).parameters
    assert parameters["exit_code"].kind is inspect.Parameter.KEYWORD_ONLY
    assert parameters["says"].kind is inspect.Parameter.KEYWORD_ONLY


def test_a_stdout_reporting_gate_leaves_stderr_empty() -> None:
    """``check_packaging`` reports on stdout, measured: stderr carries nothing."""
    assert_refusal(
        ScriptedResult(1, "no wheels in dist/\n", ""), exit_code=1, says="no wheels", stream="stdout"
    )


def test_exact_lines_pin_the_whole_transcript() -> None:
    """``pin_verify`` has one diagnostic line; the pin belongs to the contract."""
    line = ".github/workflows/x.yml:7: actions/checkout pin 'not-a-sha' is not a commit SHA"
    assert_refusal(ScriptedResult(1, f"{line}\n", ""), exit_code=1, stream="stdout", lines=(line,))
    with pytest.raises(AssertionError, match="unexpected refusal transcript"):
        assert_refusal(ScriptedResult(1, "another line\n", ""), exit_code=1, stream="stdout", lines=(line,))


def test_a_clean_run_carries_its_payload_and_nothing_on_stderr() -> None:
    assert_success(_success(), says="request_id")


def test_a_refusal_never_passes_a_success_assertion() -> None:
    """Mutant: dropping the exit-zero arm from assert_success accepts a nonzero exit."""
    with pytest.raises(AssertionError, match="the door refused"):
        assert_success(ScriptedResult(2, "", ""))


def test_a_clean_run_that_wrote_to_stderr_is_refused() -> None:
    """Mutant: dropping the empty-stderr arm from assert_success accepts warnings."""
    with pytest.raises(AssertionError, match="a clean run wrote to stderr"):
        assert_success(ScriptedResult(0, "ok\n", "warning\n"))


def test_a_clean_run_missing_its_payload_marker_is_refused() -> None:
    """Mutant: dropping the marker arm from assert_success accepts any stdout."""
    with pytest.raises(AssertionError, match="the payload does not name"):
        assert_success(ScriptedResult(0, "ok\n", ""), says="missing-marker")


def test_an_unset_variable_refusal_names_the_variable() -> None:
    """``assert_env_refusal`` pins the release doors' shared exit-2 convention."""
    assert_env_refusal(_refusal(says="ERROR: TAG environment variable is required"), "TAG")
    with pytest.raises(AssertionError, match="does not name"):
        assert_env_refusal(ScriptedResult(2, "", "ERROR: something else\n"), "TAG")


def test_an_env_refusal_with_exit_one_is_refused() -> None:
    """Mutant: dropping exit_code=2 from assert_env_refusal accepts any nonzero exit."""
    with pytest.raises(AssertionError, match="expected exit 2, got 1"):
        assert_env_refusal(ScriptedResult(1, "", "ERROR: TAG environment variable is required\n"), "TAG")


def test_the_door_replaces_the_environment_when_asked() -> None:
    """``Door.env`` is the whole child environment; ``Door.scrub`` only removes names."""
    door = Door(env={"KEEP": "1", "DROP": "2"}, scrub=("DROP",), overrides={"ADD": "3"})
    assert door.child_env() == {"KEEP": "1", "ADD": "3"}


def test_a_clean_run_with_a_warning_on_stderr_is_not_a_refusal() -> None:
    """QUIET: a benign deprecation warning is not a refusal; the exit code decides."""
    warned = ScriptedResult(0, "payload\n", "DeprecationWarning: old spelling\n")
    with pytest.raises(AssertionError, match="expected exit 2, got 0"):
        assert_refusal(warned, exit_code=2)


def test_the_three_outcomes_are_distinguished_by_output() -> None:
    """A refusal, a crash and a success share exit codes with nothing else, so pin all three."""
    with pytest.raises(AssertionError):
        assert_refusal(ScriptedResult(1, "", "Traceback (most recent call last):\n"), exit_code=1)
    assert_refusal(ScriptedResult(2, "", "ERROR: no\n"), exit_code=2)
    assert_success(ScriptedResult(0, "ok\n", ""))


def test_a_refusal_must_not_name_another_laws_cause() -> None:
    """Mutant: a helper that ignores ``silent`` and credits whichever law it finds."""
    wrong_law = ScriptedResult(1, "", "PROBE-AUTHOR LAW applies here\n")
    assert_refusal(wrong_law, says="PROBE-AUTHOR LAW", silent="SCHEMA LAW")
    with pytest.raises(AssertionError, match="which is another law's cause"):
        assert_refusal(wrong_law, says="PROBE-AUTHOR LAW", silent="PROBE-AUTHOR LAW")


def test_no_traceback_reads_only_stderr() -> None:
    """The law is about the error stream; a payload naming the word is not a crash."""
    assert_no_traceback(ScriptedResult(0, "Traceback is a word in this payload\n", ""))
