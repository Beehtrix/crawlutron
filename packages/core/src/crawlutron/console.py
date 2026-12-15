"""Console entry points: one parser builder and one caller-side connection ladder.

The service URL and API key resolve here so the caller-side copies cannot drift.
"""

from __future__ import annotations

import argparse
import os
import sys
from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass
from typing import NoReturn, TypeVar, overload

from crawlutron.vocabulary.refusal import nearest_names
from safe_url.url_redaction import redacted_marker

#: Argparse's own namespace type variable, mirrored so this override keeps its contract.
_N = TypeVar("_N")

__all__ = [
    "CLIENT_FLAGS",
    "Flag",
    "SafeArgumentParser",
    "console_parser",
    "masked_text",
    "resolve_api_key",
    "resolve_base_url",
    "without_userinfo",
]


#: Characters that end an authority span.
_AUTHORITY_STOPS = "/?#"

#: A working value for a positional whose name says what it holds; no other name is guessed.
_EXAMPLES = {"url": "https://example.com"}


@dataclass(frozen=True)
class Flag:
    """One console flag: its name, help text, and the single knob that differs."""

    name: str
    help: str = ""
    default: str | int | float | None = None
    metavar: str | None = None
    value_type: Callable[[str], object] | None = None
    switch: bool = False
    required: bool = False

    def install(self, parser: argparse.ArgumentParser) -> None:
        """Add this flag to ``parser``."""
        if self.switch:
            parser.add_argument(self.name, action="store_true", help=self.help)
            return
        value_type: Callable[[str], object] = str if self.value_type is None else self.value_type
        parser.add_argument(
            self.name,
            default=self.default,
            metavar=self.metavar,
            type=value_type,
            help=self.help,
            required=self.required,
        )


class SafeArgumentParser(argparse.ArgumentParser):
    """An argument parser whose refusals name the way back and never echo a credential.

    Argparse dumps eleven lines of grammar above one useless line, blames the value beside a
    typo, and names nothing; every console entry point inherits this one repair (#2304).
    """

    @overload
    def parse_args(self, args: Iterable[str] | None = None, namespace: None = None) -> argparse.Namespace: ...
    @overload
    def parse_args(self, args: Iterable[str] | None, namespace: _N) -> _N: ...
    @overload
    def parse_args(self, *, namespace: _N) -> _N: ...

    def parse_args(
        self, args: Iterable[str] | None = None, namespace: _N | None = None
    ) -> argparse.Namespace | _N | None:
        """Read an unambiguous typo as the flag it meant, else refuse with the way back."""
        argv = list(sys.argv[1:] if args is None else args)
        return super().parse_args(self._read_intent(argv), namespace)

    def error(self, message: str) -> NoReturn:
        """The answer first, then one line of grammar -- never a usage block above the point."""
        self.exit(2, f"{self.prog}: error: {masked_text(message)}\n{self._one_line_usage()}\n")

    def _read_intent(self, argv: Sequence[str]) -> list[str]:
        """A near-miss becomes the flag it meant, named aloud; a stranger is refused here.

        One plausible neighbour is honoured, two are named, none gets the set. A token due
        to an option's value is never read as an option, and neither is an attached value.
        """
        known = {option for action in self._actions for option in action.option_strings}
        accepted = sorted(known)
        actions = {option: action for action in self._actions for option in action.option_strings}
        resolved: list[str] = []
        owed = 0  # value tokens still due to the option just read
        open_ended = False  # a variadic action keeps taking values until an option appears
        index = 0
        while index < len(argv):
            argument = argv[index]
            if argument == "--":
                resolved.extend(argv[index:])
                break
            if open_ended and _option_name(argument) is not None:
                open_ended = False
            if open_ended or owed:
                resolved.append(argument)
                owed = 0 if open_ended else owed - 1
                index += 1
                continue
            spelled, action = self._resolved(argument, known, accepted, actions)
            resolved.append(spelled)
            following = argv[index + 1] if index + 1 < len(argv) else None
            owed, open_ended = _due_after(spelled, action, following)
            index += 1
        return resolved

    def _resolved(
        self,
        argument: str,
        known: set[str],
        accepted: Sequence[str],
        actions: dict[str, argparse.Action],
    ) -> tuple[str, argparse.Action | None]:
        """The token to hand argparse and the action it names, refusing a stranger.

        Every arm -- known, prefixed, corrected -- answers with this same pair, so the
        value rule downstream is one expression rather than one copy per arm.
        """
        name = _option_name(argument)
        if name is None:
            return argument, None
        if name in known:
            return argument, actions[name]
        shown = argument.split("=", 1)[0]
        if name.startswith("--"):
            prefixes = [option for option in accepted if option.startswith(name)]
            if len(prefixes) == 1:
                return argument, actions[prefixes[0]]
            if prefixes:
                self._refuse_option(shown, prefixes, accepted)
        candidates = nearest_names(name, accepted)
        if len(candidates) == 1:
            self._print_message(f"{self.prog}: assuming {shown!r} means {candidates[0]!r}\n", sys.stderr)
            return argument.replace(name, candidates[0], 1), actions[candidates[0]]
        self._refuse_option(shown, candidates, accepted)

    def _refuse_option(self, name: str, candidates: Sequence[str], accepted: Sequence[str]) -> NoReturn:
        """Name the options it could have been, else the accepted set and one working example."""
        if candidates:
            offered = " or ".join(repr(candidate) for candidate in candidates)
            self.error(f"{name!r} is not an option; it is closest to {offered}")
        self.error(f"{name!r} is not an option; accepted options: {', '.join(accepted)}")

    def _one_line_usage(self) -> str:
        """The shape of a call plus one runnable example, in one line rather than eleven."""
        named = " ".join(
            action.metavar if isinstance(action.metavar, str) else action.dest
            for action in self._actions
            if not action.option_strings
        )
        shape = f"usage: {self.prog} [options] {named}".rstrip()
        return f"{shape}; {self._way_back()}"

    def _way_back(self) -> str:
        """One copy-pasteable call when every positional's value is known, then the help door."""
        example = self._example_call()
        help_door = f"run {self.prog} --help for every option"
        return help_door if example is None else f"e.g. {example}; {help_door}"

    def _example_call(self) -> str | None:
        """A call made only of values this door knows; guessing a value would be a lie."""
        values: list[str] = []
        for action in self._actions:
            if action.option_strings:
                continue
            key = action.metavar if isinstance(action.metavar, str) else action.dest
            value = _EXAMPLES.get(key)
            if value is None:
                return None
            values.append(value)
        return " ".join([self.prog, *values])


def _option_name(token: str) -> str | None:
    """The option a token names, or None; ``--key=v`` is ``--key`` and ``-ojson`` is ``-o``.

    A short option reads its value out of the same token, and a negative number is a value.
    """
    if not token.startswith("-"):
        return None
    name = token.split("=", 1)[0]
    if name.startswith("--"):
        return name if len(name) > 2 and name[2].isalpha() else None
    short = name[:2]
    return short if len(short) == 2 and short[1].isalpha() else None


def _consumes_value(action: argparse.Action) -> bool:
    """True when this action reads the token after it as a value, never as an option."""
    return action.nargs != 0


def _carries_value(token: str) -> bool:
    """True when the option token brings its own value: ``--key=v`` and ``-ojson`` alike."""
    if "=" in token:
        return True
    name = _option_name(token)
    return name is not None and len(token) > len(name)


def _pending_values(action: argparse.Action, following: str | None) -> tuple[int, bool]:
    """The value tokens still due after this option: ``(count, open_ended)``.

    Every arity this door tracks is named here; an untracked one consumes an unbounded run
    of tokens, options included, which no count expresses, so it is refused as a defect.
    """
    nargs = action.nargs
    if nargs is None:
        return 1, False
    if isinstance(nargs, int):
        return nargs, False
    if nargs == "?":
        return (0 if following is None or _option_name(following) is not None else 1), False
    if nargs in ("*", "+"):
        return 0, True
    raise NotImplementedError(
        f"{action.dest}: nargs {nargs!r} takes an unbounded run of tokens, options included, "
        "which this door cannot count; declare a fixed count or '*'/'+' instead"
    )


def _due_after(token: str, action: argparse.Action | None, following: str | None) -> tuple[int, bool]:
    """The value tokens still due after ``token`` resolves to ``action``: ``(count, open)``.

    The one place a resolved token becomes value state: a switch and an attached value owe
    nothing, and what the action still waits for is counted by the action's own arity.
    """
    if action is None or not _consumes_value(action) or _carries_value(token):
        return 0, False
    return _pending_values(action, following)


def masked_text(text: str) -> str:
    """Mask authority userinfo in every span; whitespace runs and punctuation stay.

    Over-masking a diagnostic is accepted: a credential must never survive. One
    forward pass: every cursor moves right only, so the cost is linear in the text.
    """
    ops: list[tuple[int, int]] = []
    pos = 0
    span = 0
    spaces: list[int] = []
    colons: list[tuple[int, int]] = []
    fed = 0
    while True:
        at = text.find("@", pos)
        for index in range(pos, len(text) if at < 0 else at):
            character = text[index]
            if character in _AUTHORITY_STOPS:
                span, colons, fed = index + 1, [], 0
            elif character.isspace():
                spaces.append(index)
            elif character == ":":
                fed = len(colons)
                if text.startswith("//", index + 1):
                    span, colons, fed = index + 3, [], 0
                else:
                    colons.append((index, spaces[-1] + 1 if spaces else 0))
            else:
                fed = len(colons)
        if at < 0:
            break
        start: int | None = None
        if fed:
            start = max(colons[fed - 1][1], span)
        else:
            word = max(spaces[-1] + 1 if spaces else 0, span)
            if word < at:
                start = word
            elif _names_a_host(_host_after(text, at)):
                start = at
        if start is not None:
            while ops and ops[-1][0] >= start:
                ops.pop()
            ops.append((start, at))
            while colons and colons[-1][0] >= start:
                colons.pop()
            while spaces and spaces[-1] >= start:
                spaces.pop()
        fed = len(colons)
        pos = at + 1
    result: list[str] = []
    cursor = 0
    for start, at in ops:
        result.append(text[cursor:start])
        result.append(f"{redacted_marker()}@")
        cursor = at + 1
    result.append(text[cursor:])
    return "".join(result)


def without_userinfo(text: str) -> str:
    """The text with any authority userinfo removed, so a refusal never echoes one."""
    start, end = _authority_span(text)
    authority = text[start:end]
    at = authority.rfind("@")
    if at < 0:
        return text
    return f"{text[:start]}{authority[at + 1 :]}{text[end:]}"


def _authority_span(text: str) -> tuple[int, int]:
    """The half-open authority span: after any scheme or '//', to the first /?#."""
    start = text.find("://") + 3 if "://" in text else (2 if text.startswith("//") else 0)
    end = len(text)
    for stop in _AUTHORITY_STOPS:
        found = text.find(stop, start)
        if 0 <= found < end:
            end = found
    return start, end


def _host_after(text: str, at: int) -> str:
    """The first whitespace-free token after the '@' at ``at``, read only up to its end."""
    start = at + 1
    while start < len(text) and text[start].isspace():
        start += 1
    end = start
    while end < len(text) and not text[end].isspace():
        end += 1
    return text[start:end]


def _names_a_host(text: str) -> bool:
    """A dotted, ported or bracketed host; a bare word stays prose."""
    return "." in text or ":" in text or text.startswith("[")


def console_parser(prog: str, flags: Sequence[Flag]) -> argparse.ArgumentParser:
    """The console entry point's parser: a program name plus its declared flags."""
    parser = SafeArgumentParser(prog=prog)
    for flag in flags:
        flag.install(parser)
    return parser


def _non_empty(value: str | None) -> str | None:
    """A knob value with empty/whitespace treated as unset (the shell's ``:-``)."""
    if value is None:
        return None
    stripped = value.strip()
    return stripped or None


def resolve_base_url(default: str, flag: str | None = None) -> str:
    """The explicit flag, else ``CRAWLUTRON_BASE_URL``, else the caller's documented default."""
    return _non_empty(flag) or _non_empty(os.environ.get("CRAWLUTRON_BASE_URL")) or default


def resolve_api_key(flag: str | None = None) -> str | None:
    """The explicit flag, else ``CRAWLUTRON_API_KEY``.

    Absent is a real value (anonymous). A blank flag is unset exactly as a blank
    env value is, so ``--key "$KEY"`` with an empty var falls through to the env.
    """
    if flag is not None and flag.strip():
        return flag
    return _non_empty(os.environ.get("CRAWLUTRON_API_KEY"))


#: What every console script that calls a service needs: where it is, and who we are.
CLIENT_FLAGS: tuple[Flag, ...] = (
    Flag("--base-url", help="Running service base URL (env CRAWLUTRON_BASE_URL)."),
    Flag("--api-key", help="API key (env CRAWLUTRON_API_KEY).", metavar="KEY"),
)
