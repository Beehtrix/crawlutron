"""A validation refusal carries the way back: the nearest accepted key, the set (#2305).

Every row reads what a caller actually receives -- the REST envelope, the MCP tool text and
one shared constructor -- never a per-endpoint patch.
"""

from __future__ import annotations

import json

import httpx
import pytest

from crawlutron.models.crawl_request import CrawlRequest
from crawlutron.models.json_value import JsonValue
from crawlutron.models.request_keys import validation_details
from crawlutron.service.error_rendering import ErrorDoor, render_error
from crawlutron.service.errors import VALIDATION_ERROR_MESSAGE, validation_refusal
from crawlutron.vocabulary.refusal import CLOSE_ENOUGH, nearest_names
from tests._app_factory import service_app
from tests.mcp._tool_calls import direct_error_text

_CRAWL = "https://example.com/"
_SCOPE = "packages/core/src/crawlutron/vocabulary/refusal.py"


async def _post_crawl(body: dict[str, object] | str) -> httpx.Response:
    """One ``/v1/crawl`` POST over ASGI: the validation handler runs before any crawl."""
    raw = body.encode() if isinstance(body, str) else json.dumps(body).encode()
    transport = httpx.ASGITransport(app=service_app())
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        return await client.post("/v1/crawl", content=raw, headers={"content-type": "application/json"})


def _refusal_error(response: httpx.Response) -> dict[str, JsonValue]:
    """The first structured error of a 422 envelope."""
    errors = response.json()["details"]["errors"]
    assert isinstance(errors, list) and errors
    first = errors[0]
    assert isinstance(first, dict)
    return first


def _envelope(response: httpx.Response) -> dict[str, JsonValue]:
    """The 422 wire envelope every refusal keeps: exactly code, message and details."""
    assert response.status_code == 422, response.text
    envelope = response.json()
    assert set(envelope) == {"code", "message", "details"}, envelope
    return envelope


def _nested(payload: dict[str, JsonValue], *path: str) -> JsonValue:
    """Walk a decoded JSON payload by key, failing loudly when a level is not an object."""
    node: JsonValue = payload
    for part in path:
        assert isinstance(node, dict), (part, node)
        node = node[part]
    return node


async def test_a_mistyped_key_names_the_key_it_meant():
    """Kills the constant message: ``urll`` must meet ``url``, not "you typed something"."""
    response = await _post_crawl({"url": _CRAWL, "urll": _CRAWL})
    assert response.status_code == 422
    message = response.json()["message"]
    assert "'url'" in message, message
    assert _refusal_error(response)["hint"] == "url"


async def test_the_nearest_key_is_the_near_one_and_never_a_bare_first_field():
    """Kills a wrong suggestion: ``urll`` is ``url``, and ``urls`` must not be offered."""
    response = await _post_crawl({"urll": _CRAWL})
    hint = _refusal_error(response)["hint"]
    assert hint == "url", hint


async def test_every_mistyped_key_is_answered_not_only_the_first():
    """Kills a single-offender fix: two typos in one body get a remedy each."""
    response = await _post_crawl({"url": _CRAWL, "urll": _CRAWL, "outpu_format": "json"})
    assert response.status_code == 422
    entries = response.json()["details"]["errors"]
    assert isinstance(entries, list)
    hints = {str(entry["loc"][-1]): entry.get("hint") for entry in entries}
    assert hints == {"urll": "url", "outpu_format": "output_format"}, hints


async def test_a_mistyped_nested_key_gets_the_nested_models_neighbour():
    """Kills resolving every extra against the top-level model: ``max_pages`` lives in limits."""
    response = await _post_crawl({"url": _CRAWL, "policy": {"limits": {"max_pagess": 2}}})
    assert response.status_code == 422
    error = _refusal_error(response)
    assert error["loc"] == ["body", "policy", "limits", "max_pagess"], error
    assert error["hint"] == "max_pages", error
    assert "max_pages" in str(error["accepted"]), error


async def test_a_key_with_no_neighbour_gets_the_accepted_set_and_no_invented_name():
    """Kills the dead end and the fabricated hint: name the set, never a stranger."""
    response = await _post_crawl({"url": _CRAWL, "zzz_field": 1})
    assert response.status_code == 422
    error = _refusal_error(response)
    assert "hint" not in error, f"a neighbour was invented: {error}"
    accepted = error["accepted"]
    assert isinstance(accepted, list)
    assert accepted == sorted(CrawlRequest.model_fields), accepted
    assert "accepted keys" in response.json()["message"]


async def test_a_bad_value_is_never_answered_with_a_key_set():
    """Kills a remedy bolted onto every error: a wrong value is not a wrong key."""
    response = await _post_crawl({"url": _CRAWL, "changed_since": "not-a-number"})
    assert response.status_code == 422
    error = _refusal_error(response)
    assert error["loc"] == ["body", "changed_since"], error
    assert "hint" not in error and "accepted" not in error, f"a value wore a key set: {error}"


def test_a_valid_body_raises_no_refusal_and_no_remedy_machinery():
    """Kills remedy machinery in the valid path: an accepted body validates untouched."""
    request = CrawlRequest(url=_CRAWL, output_format="json")
    assert request.url == _CRAWL
    assert request.output_format == "json"


def test_a_refusal_with_no_offending_key_is_left_as_it_was():
    """Kills a remedy bolted onto every validation refusal: a ValueError has no key set."""
    rendered = render_error(
        validation_refusal(validation_details(ValueError("nothing crawlable here"))), ErrorDoor.REST
    )
    assert rendered.message == VALIDATION_ERROR_MESSAGE
    assert rendered.details == {"errors": [{"msg": "nothing crawlable here"}]}


async def test_the_envelope_carries_no_pydantic_internals_and_no_echoed_value():
    """Kills a leak: the wire keeps loc/msg (+ hint/accepted), never type/input/ctx or the body."""
    secret = "https://user:s3cret@example.com/x"
    response = await _post_crawl({"url": _CRAWL, "urll": secret})
    _envelope(response)
    error = _refusal_error(response)
    assert set(error) == {"loc", "msg", "hint", "accepted"}, error
    assert "s3cret" not in response.text and "user:" not in response.text


async def test_a_mistyped_field_inside_the_validators_map_gets_its_member_key_set():
    """Kills stopping at a mapping key: ``if_none_matc`` is answered by FetchValidators."""
    body: dict[str, object] = {"url": _CRAWL, "validators": {_CRAWL: {"if_none_matc": '"abc"'}}}
    response = await _post_crawl(body)
    assert response.status_code == 422
    error = _refusal_error(response)
    assert error["loc"] == ["body", "validators", _CRAWL, "if_none_matc"], error
    assert error["hint"] == "if_none_match", error
    accepted = error["accepted"]
    assert isinstance(accepted, list) and "if_modified_since" in accepted, error
    assert "did you mean 'if_none_match'" in response.json()["message"], response.json()["message"]


async def test_a_mistyped_field_inside_the_credentials_map_gets_its_member_key_set():
    """Kills stopping at a mapping key: ``tokn`` is answered by Credential's own keys."""
    body: dict[str, object] = {
        "url": _CRAWL,
        "policy": {"credentials": {"https://example.com": {"kind": "bearer", "tokn": "x"}}},
    }
    response = await _post_crawl(body)
    assert response.status_code == 422
    error = _refusal_error(response)
    assert error["hint"] == "token", error
    accepted = error["accepted"]
    assert isinstance(accepted, list) and "kind" in accepted, error


async def test_a_mapping_key_credential_never_rides_the_refusal():
    """Kills echoing the map key: the credential in ``validators``' key is masked by the
    renderer, not re-implemented here."""
    secret_key = "https://user:s3cret@example.com/"
    body: dict[str, object] = {"url": _CRAWL, "validators": {secret_key: {"if_none_matc": '"abc"'}}}
    response = await _post_crawl(body)
    assert response.status_code == 422
    assert "s3cret" not in response.text and "user:" not in response.text, response.text
    assert _refusal_error(response)["hint"] == "if_none_match", response.text


async def test_a_non_key_refusal_keeps_the_envelope_shape():
    """Quiet row: a bad value keeps 422 with code/details/message and loc+msg entries."""
    response = await _post_crawl({"url": _CRAWL, "changed_since": "not-a-number"})
    envelope = _envelope(response)
    assert envelope["code"] == "validation_error", envelope
    entry = _refusal_error(response)
    assert set(entry) == {"loc", "msg"}, entry


async def test_the_mcp_door_inherits_the_same_remedy():
    """Kills a REST-only fix: the MCP tool error names the accepted argument too."""
    text, _result = await direct_error_text("list_jobs", {"limitt": 5})
    assert "did you mean 'limit'" in text, text
    assert "offset" in text, f"the accepted argument set is missing: {text}"


#: A vocabulary where the nearest neighbour and the first declared name differ.
_VOCABULARY = ("url", "urls", "policy", "output_format")


@pytest.mark.parametrize(
    ("typed", "vocabulary", "expected"),
    [
        ("urll", ("url", "urls", "policy", "output_format"), ["url"]),
        ("outpu_format", ("url", "urls", "policy", "output_format"), ["output_format"]),
        ("zzz", ("url", "urls", "policy", "output_format"), []),
        ("max_pagess", ("max_pages", "max_page"), ["max_pages", "max_page"]),
        ("max_pagess", ("max_pages", "max_depth"), ["max_pages"]),
        ("maxDepth", ("max_depth", "max_pages"), ["max_depth"]),
        ("--na-robots", ("--no-robots", "--robots"), ["--no-robots", "--robots"]),
    ],
)
def test_the_similarity_door_answers_the_nearest_name_or_nothing(typed, vocabulary, expected):
    """Kills a threshold that always answers and a tie broken by declaration order."""
    assert nearest_names(typed, vocabulary) == expected


def test_the_similarity_floor_is_pinned_in_both_directions():
    """Kills a decorative cutoff: ``serv`` (0.727) stays quiet and the floor is 0.75.

    Lowering the floor to 0.5 offers ``service`` for ``serv``; raising it above 0.75
    stops ``--prot`` from resolving to ``--port``. Neither is a wording improvement.
    """
    assert CLOSE_ENOUGH == 0.75, CLOSE_ENOUGH
    assert nearest_names("serv", ("service",)) == []
    assert nearest_names("--prot", ("--port",)) == ["--port"]


def test_the_one_home_of_the_similarity_door_is_this_module():
    """Drift pin: a second spelling of "nearest neighbour" would reintroduce the bug."""
    assert nearest_names.__module__ == "crawlutron.vocabulary.refusal", nearest_names.__module__
    assert _SCOPE.endswith("crawlutron/vocabulary/refusal.py")
