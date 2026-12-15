"""The nearest accepted spelling: one home for "you almost typed it" (#2304, #2305).

A typo is a person's mistake, so every refusal that names a wrong key or flag also names the
right one -- asked here and nowhere else, so two surfaces cannot answer it two ways.
"""

from __future__ import annotations

from collections.abc import Sequence
from difflib import SequenceMatcher

__all__ = ["CLOSE_ENOUGH", "nearest_names"]

#: Similarity a typo must clear before its neighbour is offered. Under it the nearest name is
#: a stranger -- "zzz" sits at 0.0 from every option -- and a guess there is a lie.
CLOSE_ENOUGH = 0.75

#: How far clear of the runner-up the best candidate must sit. Inside this band the two
#: spellings are equally plausible and naming one would be a guess dressed as an answer.
_CLEAR_LEAD = 0.1

#: The whole-name score under which the per-word rescue may still speak; a name already
#: close as a whole is answered by that score, or its word term inverts a negation.
_WORD_FLOOR = CLOSE_ENOUGH


def _folded(name: str) -> str:
    """One spelling for comparison: the dashes dropped, and what is left read as underscores."""
    return name.lower().lstrip("-").replace("-", "_")


def _edits(typed: str, accepted: str) -> int:
    """The fewest insertions, deletions, substitutions and adjacent swaps between two words.

    A slipped pair of letters is one typo, not four: without the swap rule ``prot`` sits
    almost four edits from ``port`` and the nearest name it means is never offered.
    """
    cost = [[0] * (len(accepted) + 1) for _ in range(len(typed) + 1)]
    for row in range(len(typed) + 1):
        cost[row][0] = row
    for column in range(len(accepted) + 1):
        cost[0][column] = column
    for row in range(1, len(typed) + 1):
        for column in range(1, len(accepted) + 1):
            same = typed[row - 1] == accepted[column - 1]
            cost[row][column] = min(
                cost[row - 1][column] + 1,
                cost[row][column - 1] + 1,
                cost[row - 1][column - 1] + (0 if same else 1),
            )
            swap = row > 1 and column > 1 and typed[row - 1] == accepted[column - 2]
            if swap and typed[row - 2] == accepted[column - 1]:
                cost[row][column] = min(cost[row][column], cost[row - 2][column - 2] + 1)
    return cost[-1][-1]


def _similarity(typed: str, accepted: str) -> float:
    """How close one name is to another, by the whole spelling and by each of its words.

    A prefixed flag (``--crawl-tiemout``) is rescued by its last word, but only under the
    whole-name floor: past it that 1.000 inverted ``--na-robots`` into ``--robots``.
    """
    whole = max(
        SequenceMatcher(None, typed, accepted).ratio(),
        1.0 - _edits(typed, accepted) / max(len(typed), len(accepted), 1),
    )
    if whole >= _WORD_FLOOR:
        return whole
    named = max(
        (
            max(
                SequenceMatcher(None, word, accepted).ratio(),
                1.0 - _edits(word, accepted) / max(len(word), len(accepted), 1),
            )
            for word in typed.split("_")
        ),
        default=0.0,
    )
    return max(whole, named)


def nearest_names(typed: str, accepted: Sequence[str], *, cutoff: float = CLOSE_ENOUGH) -> list[str]:
    """The accepted names this typo could mean, nearest first: one, two, or none.

    Distance is over the whole name, never a prefix: ``--max-pagess`` meets
    ``--max-pages`` and never ``--max-depth``. Two names mean the lead was too thin.
    """
    scored = sorted(
        ((_similarity(_folded(typed), _folded(name)), name) for name in accepted),
        reverse=True,
    )
    close = [(score, name) for score, name in scored if score >= cutoff]
    if not close:
        return []
    best_score, best = close[0]
    if len(close) > 1 and best_score - close[1][0] < _CLEAR_LEAD:
        return [best, close[1][1]]
    return [best]
