"""The argument-validation branch of tools/call returns one coded tool error."""

from __future__ import annotations

import json

from tests.mcp._tool_calls import direct_error_text


async def test_invalid_arguments_answer_text_only_without_the_supplied_secret():
    """Kills a shaped error result: text is the only carrier, so a leak there is the wire."""
    text, result = await direct_error_text("list_jobs", {"limit": "https://user:s3cret@example.com/x"})
    assert "limit:" in text
    # #2238: an error result carries no structuredContent, so the redaction asserts on text.
    assert "structuredContent" not in result, result
    wire = json.dumps(result)
    assert "s3cret" not in wire
    assert "[REDACTED]" not in wire, "the refusal never echoes the supplied argument at all"
