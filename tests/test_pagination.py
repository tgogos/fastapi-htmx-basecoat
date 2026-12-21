"""Page-number window and shared page-size helpers."""

import pytest
from starlette.requests import Request

from app.ui.pagination import (
    DEFAULT_PAGE_SIZE,
    PAGE_SIZES,
    page_size,
    page_window,
    resolve_list_size,
)

pytestmark = pytest.mark.no_client


def test_short_lists_show_every_page():
    assert page_window(1, 0) == []
    assert page_window(1, 1) == [1]
    assert page_window(2, 5) == [1, 2, 3, 4, 5]


def test_long_lists_collapse_with_ellipsis():
    assert page_window(1, 50) == [1, 2, 3, 4, None, 50]
    assert page_window(4, 50) == [1, None, 3, 4, 5, None, 50]
    assert page_window(50, 50) == [1, None, 47, 48, 49, 50]


def test_page_size_allowlist():
    assert PAGE_SIZES == (10, 25, 50, 100)
    assert page_size(25) == 25
    assert page_size(99) == DEFAULT_PAGE_SIZE
    assert page_size(None) == DEFAULT_PAGE_SIZE
    assert page_size(0) == DEFAULT_PAGE_SIZE


def _request(*, cookie: str | None = None, query: str = "") -> Request:
    headers: list[tuple[bytes, bytes]] = []
    if cookie is not None:
        headers.append((b"cookie", f"page_size={cookie}".encode()))
    scope = {
        "type": "http",
        "asgi": {"version": "3.0"},
        "http_version": "1.1",
        "method": "GET",
        "scheme": "http",
        "path": "/ui/books",
        "raw_path": b"/ui/books",
        "query_string": query.encode(),
        "headers": headers,
        "client": ("127.0.0.1", 0),
        "server": ("test", 80),
    }
    return Request(scope)


def test_resolve_list_size_prefers_url_then_cookie():
    assert resolve_list_size(_request(cookie="50"), 25) == 25
    assert resolve_list_size(_request(cookie="50"), None) == 50
    assert resolve_list_size(_request(cookie="99"), None) == DEFAULT_PAGE_SIZE
    assert resolve_list_size(_request(), None) == DEFAULT_PAGE_SIZE
    assert resolve_list_size(_request(cookie="50"), 7) == 50
