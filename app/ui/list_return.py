"""Carry list query params onto detail/edit URLs (CWE-601 safe).

Only allowlisted keys are kept. The server rebuilds the list URL; callers never
redirect to a free-form client path. See docs/ENGINEERING.md § Return URLs.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from urllib.parse import urlencode

from starlette.requests import Request


def encode_list_query(
    values: Mapping[str, str | Sequence[str]],
    *,
    scalar_keys: Sequence[str],
    repeated_keys: Sequence[str] = (),
) -> str:
    """Encode allowlisted params. Unknown keys in ``values`` are ignored."""
    pairs: list[tuple[str, str]] = []
    for key in scalar_keys:
        raw = values.get(key)
        if raw is None:
            continue
        if isinstance(raw, (list, tuple)):
            if not raw:
                continue
            text = str(raw[0]).strip()
        else:
            text = str(raw).strip()
        if text:
            pairs.append((key, text))
    for key in repeated_keys:
        raw = values.get(key)
        if raw is None:
            continue
        items = raw if isinstance(raw, (list, tuple)) else [raw]
        for item in items:
            text = str(item).strip()
            if text:
                pairs.append((key, text))
    return urlencode(pairs)


def list_place_from_request(
    request: Request,
    *,
    base_path: str,
    scalar_keys: Sequence[str],
    repeated_keys: Sequence[str] = (),
) -> dict[str, str]:
    """Build ``list_href`` and ``carry_query`` from the request query string."""
    values: dict[str, str | list[str]] = {}
    for key in scalar_keys:
        if key in request.query_params:
            values[key] = request.query_params.get(key, "")
    for key in repeated_keys:
        items = request.query_params.getlist(key)
        if items:
            values[key] = items
    carry = encode_list_query(
        values,
        scalar_keys=scalar_keys,
        repeated_keys=repeated_keys,
    )
    return {
        "list_href": f"{base_path}?{carry}" if carry else base_path,
        "carry_query": carry,
    }


def with_query(path: str, carry_query: str) -> str:
    """Append ``carry_query`` to ``path`` (handles existing ``?``)."""
    if not carry_query:
        return path
    sep = "&" if "?" in path else "?"
    return f"{path}{sep}{carry_query}"
