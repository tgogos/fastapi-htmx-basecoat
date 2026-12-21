"""Shared page-size choices for HTML list panels."""

from __future__ import annotations

from starlette.requests import Request
from starlette.responses import Response

PAGE_SIZES = (10, 25, 50, 100)
DEFAULT_PAGE_SIZE = 10
PAGE_SIZE_COOKIE = "page_size"


def page_size(size: int | None) -> int:
    """Allowlist a size. Invalid or None → default."""
    if size in PAGE_SIZES:
        return int(size)
    return DEFAULT_PAGE_SIZE


def current_page_size_preference(request: Request) -> int:
    raw = request.cookies.get(PAGE_SIZE_COOKIE, "")
    try:
        value = int(raw)
    except ValueError:
        return DEFAULT_PAGE_SIZE
    return page_size(value)


def resolve_list_size(request: Request, size: int | None) -> int:
    """URL ``size`` when allowlisted; otherwise the preference cookie; else default."""
    if size is not None and size in PAGE_SIZES:
        return size
    return current_page_size_preference(request)


def apply_page_size_cookie(response: Response, size: int) -> None:
    if size not in PAGE_SIZES:
        return
    response.set_cookie(
        PAGE_SIZE_COOKIE,
        str(size),
        max_age=60 * 60 * 24 * 365,
        httponly=True,
        samesite="lax",
        path="/",
    )


def page_window(page: int, total_pages: int) -> list[int | None]:
    """Page numbers to render. None is an ellipsis.

    Five pages or fewer show every number. A longer list shows 1 2 3 4 … last
    near the start, 1 … current−1 current current+1 … last in the middle, and
    1 … last−3 last−2 last−1 last near the end.
    """
    if total_pages < 1:
        return []
    current = min(max(page, 1), total_pages)
    if total_pages <= 5:
        return list(range(1, total_pages + 1))
    if current <= 3:
        return [1, 2, 3, 4, None, total_pages]
    if current >= total_pages - 2:
        return [1, None, total_pages - 3, total_pages - 2, total_pages - 1, total_pages]
    return [1, None, current - 1, current, current + 1, None, total_pages]


def sort_column_state(ordering: str, column: str) -> str | None:
    """Return asc, desc, or None for a table header."""
    if ordering == column:
        return "asc"
    if ordering == f"-{column}":
        return "desc"
    return None
