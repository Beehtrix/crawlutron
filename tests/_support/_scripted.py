"""One refusal envelope for every CLI-shaped entrypoint a test drives: exit code, cause, clean stream.
A scripted door must never crash: a traceback is a crash, and a clean run leaves stderr empty.
``tests/_image_contract.run_script:96`` is a second success door (exit 0 plus parsed outputs), not a refusal.
"""

# ``tests/cli/_up_harness.py`` drives ``crawlutron up`` in process against scripted doubles;
# it has no exit-code/stderr/stdout contract, so this envelope complements it, never replaces it.

from __future__ import annotations

import os
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Literal, Protocol

from tests.chokepoint_paths import REPO_ROOT

#: A scripted door is a local script; anything slower than this never finished.
SCRIPTED_TIMEOUT = 30

Stream = Literal["stdout", "stderr"]
_EXIT_SUCCESS = 0


class _CompletedLike(Protocol):
    """A subprocess-shaped run: its exit code and both streams."""

    returncode: int
    stdout: str
    stderr: str


@dataclass(frozen=True, slots=True)
class Door:
    """Where a scripted entrypoint runs: its directory, environment and deadline.

    ``env`` replaces the inherited environment; otherwise ``scrub`` removes names from it
    and ``overrides`` adds them -- the shape a missing-variable refusal needs.
    """

    cwd: Path | str | None = None
    env: dict[str, str] | None = None
    overrides: dict[str, str] | None = None
    scrub: tuple[str, ...] = ()
    timeout: int = SCRIPTED_TIMEOUT

    def child_env(self) -> dict[str, str]:
        """The environment the child actually gets."""
        base = dict(os.environ) if self.env is None else dict(self.env)
        for name in self.scrub:
            base.pop(name, None)
        base.update(self.overrides or {})
        return base


@dataclass(frozen=True, slots=True)
class ScriptedResult:
    """What one scripted entrypoint said: its exit code and its two streams."""

    exit_code: int
    stdout: str
    stderr: str

    @property
    def combined(self) -> str:
        """Both streams in the order a human sees them, for a failure message."""
        return self.stdout + self.stderr

    def on(self, stream: Stream) -> str:
        """The named stream's text; the other one is reachable through ``combined``."""
        return self.stdout if stream == "stdout" else self.stderr

    def other(self, stream: Stream) -> str:
        """The stream a refusal must leave empty when it reports on ``stream``."""
        return self.stderr if stream == "stdout" else self.stdout


def scripted_run(argv: list[str] | tuple[str, ...], door: Door = Door()) -> ScriptedResult:
    """Run ``argv`` in a child process and capture its exit code and both streams."""
    completed = subprocess.run(
        list(argv),
        cwd=str(door.cwd or REPO_ROOT),
        capture_output=True,
        text=True,
        check=False,
        timeout=door.timeout,
        env=door.child_env(),
    )
    return ScriptedResult(completed.returncode, completed.stdout, completed.stderr)


def scripted_module(
    module: str, *args: str, python: str | Path | None = None, door: Door = Door()
) -> ScriptedResult:
    """Run ``python -m <module> <args>``: the door every ``-m scripts.x`` row drives.

    The interpreter defaults to the one running the tests, which inside a venv is the
    venv's own python -- the same interpreter the release entries declare.
    """
    return scripted_run([str(python or sys.executable), "-m", module, *args], door)


def as_result(result: ScriptedResult | _CompletedLike) -> ScriptedResult:
    """Normalise a ``CompletedProcess`` from an existing runner into the envelope's shape."""
    if isinstance(result, ScriptedResult):
        return result
    return ScriptedResult(result.returncode, result.stdout or "", result.stderr or "")


def assert_no_traceback(result: ScriptedResult | _CompletedLike) -> None:
    """A refusal is a report; a traceback on stderr means the door crashed instead."""
    transcript = as_result(result)
    assert "Traceback" not in transcript.stderr, f"the door crashed instead of refusing:\n{transcript.stderr}"


def assert_refusal(
    result: ScriptedResult | _CompletedLike,
    *,
    says: str | None = None,
    exit_code: int | None = None,
    stream: Stream = "stderr",
    lines: tuple[str, ...] | list[str] | None = None,
    silent: str | None = None,
) -> None:
    """The four-part envelope: a code, a named cause, a clean other stream, no traceback.

    The stream that does not report must be empty: a refusal that also wrote a payload is
    two answers to one question, and ``exit_code`` pins the code the caller documented.
    """
    transcript = as_result(result)
    if exit_code is None:
        assert transcript.exit_code != 0, f"the door reported success:\n{transcript.combined}"
    else:
        expected = f"expected exit {exit_code}, got {transcript.exit_code}"
        assert transcript.exit_code == exit_code, f"{expected}:\n{transcript.combined}"
    reported = transcript.on(stream)
    if says is not None:
        assert says in reported, f"the refusal does not name {says!r}:\n{transcript.combined}"
    if silent is not None:
        assert silent not in reported, (
            f"the refusal named {silent!r}, which is another law's cause:\n{reported}"
        )
    if lines is not None:
        assert reported.splitlines() == list(lines), f"unexpected refusal transcript:\n{reported}"
    assert transcript.other(stream) == "", (
        f"a refusal left a payload on the other stream:\n{transcript.combined}"
    )
    assert_no_traceback(transcript)


def assert_env_refusal(result: ScriptedResult | _CompletedLike, variable: str) -> None:
    """A release door refusing because ``variable`` is unset: exit 2, naming the variable."""
    assert_refusal(result, exit_code=2, says=f"{variable} environment variable is required")


def assert_success(
    result: ScriptedResult | _CompletedLike,
    *,
    says: str | None = None,
    stream: Stream = "stdout",
) -> None:
    """A clean run: exit 0, an optional payload marker, and nothing on stderr."""
    transcript = as_result(result)
    assert transcript.exit_code == _EXIT_SUCCESS, f"the door refused:\n{transcript.combined}"
    if says is not None:
        assert says in transcript.on(stream), f"the payload does not name {says!r}:\n{transcript.combined}"
    assert transcript.stderr == "", f"a clean run wrote to stderr:\n{transcript.stderr}"
    assert_no_traceback(transcript)
