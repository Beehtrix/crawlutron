"""The console door's refusals: a mistyped flag learns the flag it meant (#2304).

Every row reads the text a person actually sees, and pins the REMEDY and its ORDER, never
argparse's grammar: a row asserting the 11-line block would freeze the defect.
"""

from __future__ import annotations

import json
import re

import httpx
import pytest

from crawlutron.console import Flag, SafeArgumentParser, console_parser
from crawlutron.models.json_value import JsonValue
from crawlutron_cli.__main__ import EXIT_SUCCESS, EXIT_USAGE, run_crawl
from crawlutron_cli.client import CrawlClient
from tests.cli._contract_fixture import CONTRACT

_CRAWL_URL = "https://example.com"
_SERVICE_BASE = "http://service.example"

#: Any line of argparse's own grammar block: the defect prints eleven of them.
_USAGE_LINE = re.compile(r"^usage:")

#: A traceback is a crash, not a refusal: the door must never print one.
_CRASH_MARKERS = ("Traceback (most recent call last)", "AttributeError", "TypeError:", "SystemExit")


def _nested(body: dict[str, JsonValue], *path: str) -> JsonValue:
    """Walk the posted body by key, failing loudly when a level is not an object."""
    node: JsonValue = body
    for part in path:
        assert isinstance(node, dict), (part, node)
        node = node[part]
    return node


def _refusal(capsys: pytest.CaptureFixture[str], argv: list[str]) -> tuple[int, str]:
    """Run the crawl door on ``argv`` and return ``(exit code, stderr)`` without a service."""
    code = run_crawl(argv)
    return code, capsys.readouterr().err


def _accepted(capsys: pytest.CaptureFixture[str], argv: list[str]) -> tuple[int, dict[str, JsonValue], str]:
    """Run the door against a stub service and return ``(exit code, posted body, stderr)``."""
    posted: list[dict[str, JsonValue]] = []

    def handle(request: httpx.Request) -> httpx.Response:
        posted.append(json.loads(request.content))
        return httpx.Response(
            200,
            content=b'{"request_id":"r1","success":true,"results":[]}',
            headers={"content-type": "application/json"},
        )

    with httpx.Client(transport=httpx.MockTransport(handle)) as http_client:
        client = CrawlClient(
            base_url=_SERVICE_BASE, api_key=None, timeout=300.0, client=http_client, contract=CONTRACT
        )
        code = run_crawl(argv, client=client)
    return code, (posted[0] if posted else {}), capsys.readouterr().err


def test_an_unambiguous_typo_is_read_as_the_flag_it_meant_and_said_aloud(capsys):
    """Kills the dead end: ``--crawl-tiemout 5`` must reach the service as ``--timeout 5``."""
    code, body, err = _accepted(capsys, [_CRAWL_URL, "--crawl-tiemout", "5"])
    assert code == EXIT_SUCCESS, err
    assert _nested(body, "policy", "limits", "timeout_seconds") == 5, body
    assert "'--crawl-tiemout'" in err and "'--timeout'" in err, err
    assert not any(marker in err for marker in _CRASH_MARKERS), err


def test_two_equally_close_options_are_named_together_and_never_picked_between(capsys):
    """Kills the coin flip: ``--colou`` is a tie between two real flags, so it is refused."""
    parser = SafeArgumentParser(prog="demo")
    parser.add_argument("--color", action="store_true")
    parser.add_argument("--colour", action="store_true")
    with pytest.raises(SystemExit):
        parser.parse_args(["--colo"])
    err = capsys.readouterr().err
    assert "'--color'" in err and "'--colour'" in err, err
    assert "Traceback" not in err, err


def test_an_unknown_flag_with_no_neighbour_gets_the_accepted_set_and_a_working_example(capsys):
    """Kills the invented suggestion and the dead end: name the set, then one working command."""
    code, err = _refusal(capsys, [_CRAWL_URL, "--zzz"])
    assert code == EXIT_USAGE
    assert "did you mean" not in err and "closest to" not in err, (
        f"a neighbour was invented for a token with none: {err}"
    )
    assert "--max-pages" in err and "--timeout" in err, f"the accepted set is missing: {err}"
    assert "e.g. crawlutron https://example.com" in err, f"no runnable example was offered: {err}"
    assert "crawlutron --help" in err, f"the help door is missing: {err}"


def test_the_remedy_is_printed_before_the_grammar_and_the_grammar_is_one_line(capsys):
    """Kills the 11-line usage block above the answer: the answer comes first, grammar once."""
    _, err = _refusal(capsys, [_CRAWL_URL, "--zzz"])
    lines = err.splitlines()
    usage_rows = [index for index, line in enumerate(lines) if _USAGE_LINE.match(line)]
    remedy_rows = [index for index, line in enumerate(lines) if "--max-pages" in line]
    assert remedy_rows, err
    assert len(usage_rows) == 1, f"the grammar is a block again: {err}"
    assert remedy_rows[0] < usage_rows[0], f"the grammar is printed before the remedy: {err}"


def test_a_swallowed_value_is_not_blamed_for_the_flag_that_was_misspelled(capsys):
    """Kills the positional swap: ``5`` became the URL and the typo went unmentioned."""
    code, body, err = _accepted(capsys, ["--crawl-tiemout", "5"])
    assert code == EXIT_USAGE, "a command with no URL must not reach the service"
    assert "not a crawl URL" not in err, f"the value was blamed for the flag: {err}"
    assert body == {}, body


def test_a_misspelled_option_is_never_answered_with_its_other_neighbour(capsys):
    """Kills the substring guess: ``--max-pagess`` means ``--max-pages``, not ``--max-depth``."""
    _, body, err = _accepted(capsys, [_CRAWL_URL, "--max-pagess", "3"])
    assert _nested(body, "policy", "limits", "max_pages") == 3, body
    assert "'--max-pages'" in err, err
    assert "'--max-depth'" not in err and "'--max-retries'" not in err, err

    _, depth, nearer = _accepted(capsys, [_CRAWL_URL, "--max-dpeth", "2"])
    assert _nested(depth, "policy", "limits", "max_depth") == 2, depth
    assert "'--max-depth'" in nearer, nearer
    assert "'--max-pages'" not in nearer and "'--max-retries'" not in nearer, nearer


def test_a_misspelled_switch_does_not_swallow_the_next_flag_as_its_value(capsys):
    """Kills ignoring option arity: ``--pretty`` takes no value, so ``--trace`` stays a flag."""
    parser = SafeArgumentParser(prog="demo")
    parser.add_argument("--pretty", action="store_true")
    parser.add_argument("--trace", action="store_true")
    parsed = parser.parse_args(["--prety", "--trace"])
    assert parsed.pretty is True and parsed.trace is True
    err = capsys.readouterr().err
    assert "'--pretty'" in err, err


def test_a_unique_abbreviation_stays_a_working_call_and_an_ambiguous_one_names_both(capsys):
    """Kills refusing argparse's own abbreviation, and kills guessing between two prefixes."""
    code, body, err = _accepted(capsys, [_CRAWL_URL, "--max-d", "2"])
    assert code == EXIT_SUCCESS, err
    assert _nested(body, "policy", "limits", "max_depth") == 2, body
    assert "assuming" not in err, f"a working abbreviation was announced: {err}"

    code, body, ambiguous = _accepted(capsys, [_CRAWL_URL, "--max", "2"])
    assert code == EXIT_USAGE, "an ambiguous prefix must not be picked between"
    assert body == {}, body
    assert "'--max-pages'" in ambiguous and "'--max-depth'" in ambiguous, ambiguous


def test_a_valid_command_raises_no_refusal(capsys):
    """Kills a suggestion fired on a valid command: the quiet path prints nothing extra."""
    code, body, err = _accepted(capsys, [_CRAWL_URL])
    assert code == EXIT_SUCCESS
    assert body.get("url") == _CRAWL_URL, body
    assert "did you mean" not in err and "usage:" not in err, f"a valid command was refused: {err}"
    assert "assuming" not in err, f"a valid command had an assumption announced: {err}"


def test_a_numeric_value_that_starts_with_a_dash_is_still_a_value():
    """Kills a scan that treats every leading ``-`` as an option: ``-1`` is ``--max-depth``'s."""
    parser = SafeArgumentParser(prog="demo")
    parser.add_argument("--max-depth", type=int)
    parser.add_argument("url")
    parsed = parser.parse_args(["--max-depth", "-1", "https://example.com"])
    assert parsed.max_depth == -1


@pytest.mark.parametrize(
    ("argv", "announced"),
    [
        (["--port", "9000"], None),
        (["--prot", "9000"], "'--port'"),
    ],
)
def test_a_valid_pair_keeps_its_value_and_only_an_assumption_is_announced(capsys, argv, announced):
    """Kills a scan that eats a known option's value, and a silent assumption alike."""
    parser = console_parser("demo", (Flag("--port", help="port", value_type=int),))
    parsed = parser.parse_args(argv)
    assert parsed.port == 9000
    err = capsys.readouterr().err
    if announced is None:
        assert err == "", f"a valid command printed something: {err}"
    else:
        assert announced in err and "assuming" in err, err


def test_a_door_with_an_unknown_argument_offers_no_fabricated_example(capsys):
    """Kills an invented example: a positional this door cannot fill gets the help door only."""
    parser = SafeArgumentParser(prog="demo")
    parser.add_argument("--port", type=int)
    parser.add_argument("manifest")
    with pytest.raises(SystemExit):
        parser.parse_args(["--zzz", "x"])
    err = capsys.readouterr().err
    assert "e.g." not in err, f"an example was fabricated for an unknown positional: {err}"
    assert "demo --help" in err, err
