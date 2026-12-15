"""Which model refused which request key, and the key set that would have been accepted (#2305).

A refusal that says "extra inputs are not permitted" names nothing. This door reads one
pydantic error list against the model that produced it, so every impossible key gets a set.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import get_origin

from pydantic import BaseModel

from crawlutron.models.json_value import JsonValue
from crawlutron.vocabulary.refusal import nearest_names

__all__ = ["key_remedies", "offender_lines", "remedy_sentences", "validation_details"]

#: The pydantic error a body key this model refuses raises.
_EXTRA_KEY = "extra_forbidden"

#: FastAPI's transport scopes: a body error's loc starts with one, then the model's own path.
_TRANSPORT_SCOPES = frozenset({"body", "query", "path", "header", "cookie"})


def _is_mapping(annotation: object) -> bool:
    """True when this annotation is a mapping shape, whose keys are not field names."""
    origin = get_origin(annotation)
    return isinstance(origin, type) and issubclass(origin, Mapping)


def _sub_model(annotation: object) -> type[BaseModel] | None:
    """The request model a field's annotation holds, through an Optional or a union member.

    A mapping is not a sub-model: its value model sits behind a key, so that shape is
    :func:`_mapping_value`'s to answer, not this door's (#2305).
    """
    if _is_mapping(annotation):
        return None
    if isinstance(annotation, type) and issubclass(annotation, BaseModel):
        return annotation
    for member in getattr(annotation, "__args__", ()):
        if _is_mapping(member):
            continue
        if isinstance(member, type) and issubclass(member, BaseModel):
            return member
    return None


def _mapping_value(annotation: object) -> type[BaseModel] | None:
    """The request model a mapping's values hold, through an Optional wrapper.

    ``validators: dict[str, FetchValidators]`` reaches ``FetchValidators`` only after the
    map key, so a mistyped member field is answered by this door rather than by nothing.
    """
    if _is_mapping(annotation):
        args = getattr(annotation, "__args__", ())
        holder = args[-1] if args else None
        return holder if isinstance(holder, type) and issubclass(holder, BaseModel) else None
    for member in getattr(annotation, "__args__", ()):
        if member is annotation:
            continue
        found = _mapping_value(member)
        if found is not None:
            return found
    return None


def _model_path(loc: Sequence[object]) -> list[str]:
    """The model's own path: ``("body", "policy", "limits")`` -> ``["policy", "limits"]``.

    A transport scope and a list index are not field names, so they are dropped; what remains
    is walkable through ``model_fields``.
    """
    parts = [str(part) for part in loc if not isinstance(part, int)]
    while parts and parts[0] in _TRANSPORT_SCOPES:
        parts.pop(0)
    return parts


def _refusing_model(schema: type[BaseModel] | None, path: Sequence[str]) -> type[BaseModel] | None:
    """The model that owns the key set a path's last name was refused against.

    A mapping field is walked through its key, so a typo inside ``validators`` is answered
    by ``FetchValidators`` itself instead of dead-ending (#2305).
    """
    model: type[BaseModel] | None = schema
    index = 0
    while index < len(path):
        if model is None:
            return None
        field = model.model_fields.get(path[index])
        if field is None:
            return None
        member = _mapping_value(field.annotation)
        if member is not None:
            index += 2  # the mapping key itself is not a field name
            model = member
            continue
        index += 1
        model = _sub_model(field.annotation)
    return model


def key_remedies(
    errors: Sequence[Mapping[str, object]], schema: type[BaseModel] | None = None
) -> list[dict[str, JsonValue]]:
    """Each error as one wire entry, an impossible key answered by its set and neighbour.

    The entry keeps ``loc`` and ``msg`` and drops every pydantic internal (type, input, ctx):
    ``input`` is the caller's own value and must never ride a refusal.
    """
    entries: list[dict[str, JsonValue]] = []
    for error in errors:
        entry: dict[str, JsonValue] = {}
        loc = error.get("loc")
        if isinstance(loc, (list, tuple)) and loc:
            located: list[JsonValue] = [part if isinstance(part, (str, int)) else str(part) for part in loc]
            entry["loc"] = located
            path = _model_path(loc)
            if error.get("type") == _EXTRA_KEY:
                owner = _refusing_model(schema, path[:-1])
                if owner is not None:
                    accepted: list[JsonValue] = [str(name) for name in sorted(owner.model_fields)]
                    entry["accepted"] = accepted
                    neighbour = nearest_names(path[-1], sorted(owner.model_fields))
                    if len(neighbour) == 1:
                        entry["hint"] = neighbour[0]
        entry["msg"] = str(error.get("msg", ""))
        entries.append(entry)
    return entries


def offender_lines(errors: Sequence[Mapping[str, object]]) -> list[str]:
    """Each error as ``where: what``, then the way back from a key a model never had.

    One builder for every door's refusal text: the REST message and the MCP tool text are the
    same sentence read twice, so a caller who switches surfaces is not taught two dialects.
    """
    named: list[str] = []
    for entry in errors:
        loc = entry.get("loc")
        if isinstance(loc, list) and loc:
            named.append(f"{'.'.join(str(part) for part in loc)}: {entry.get('msg', '')}")
        else:
            named.append(str(entry.get("msg", "")))
    named.extend(remedy_sentences(errors))
    return named


def remedy_sentences(errors: Sequence[Mapping[str, object]]) -> list[str]:
    """The way back in words: each impossible key, its neighbour, and the set that refused it.

    Read by the MCP door's text and by the REST message, so both surfaces say the same thing.
    An error list with no impossible key yields no sentence: a bad value is a different defect.
    """
    sentences: list[str] = []
    sets: dict[tuple[str, ...], list[str]] = {}
    for error in errors:
        accepted = error.get("accepted")
        hint = error.get("hint")
        if accepted is None and hint is None:
            continue
        loc = error.get("loc")
        parts = _model_path(loc) if isinstance(loc, list) else []
        named = ".".join(parts)
        if hint is not None:
            sentences.append(f"{named!r} is not a key here; did you mean {hint!r}?")
        else:
            sentences.append(f"{named!r} is not a key here")
        if isinstance(accepted, list):
            context = ".".join(parts[:-1])
            contexts = sets.setdefault(tuple(str(name) for name in accepted), [])
            if context not in contexts:
                contexts.append(context)
    for accepted, contexts in sets.items():
        where = ", ".join(f"{context!r}" for context in contexts if context) or "this body"
        sentences.append(f"accepted keys for {where}: {', '.join(accepted)}")
    return sentences


def validation_details(
    error: Exception,
    *,
    errors: Sequence[Mapping[str, object]] | None = None,
    schema: type[BaseModel] | None = None,
) -> list[dict[str, JsonValue]]:
    """One validation failure's wire entries, every impossible key answered with its set.

    ``schema`` is the model that refused the request, so a typo'd key meets the neighbour
    and the key set that would have been accepted (#2305); a bare refusal keeps its text.
    """
    return [entry for entry in key_remedies(errors if errors is not None else _raw_errors(error), schema)]


def _raw_errors(error: Exception) -> Sequence[Mapping[str, object]]:
    """A validation failure's own error list, or a bare one carrying the exception's text.

    ``RequestValidationError`` carries the same ``errors()`` door as a pydantic error without
    being one, so the door is read by name -- an isinstance test would degrade every refusal.
    """
    found = getattr(error, "errors", None)
    if callable(found):
        return [entry for entry in found()]
    return [{"msg": str(error)}]
