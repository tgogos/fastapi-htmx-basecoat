"""Allowlisted list-query carry for detail and edit URLs."""

from urllib.parse import parse_qs, urlparse

from starlette.requests import Request

from app.ui.list_return import list_place_from_request, with_query


def _query(url: str) -> dict[str, list[str]]:
    return parse_qs(urlparse(url).query)


def test_allowlists_keys_and_builds_href():
    scope = {
        "type": "http",
        "asgi": {"version": "3.0"},
        "http_version": "1.1",
        "method": "GET",
        "scheme": "http",
        "path": "/ui/books/1/edit",
        "raw_path": b"/ui/books/1/edit",
        "query_string": b"page=2&size=25&ordering=-author&q=ada&evil=1",
        "headers": [],
        "client": ("test", 50000),
        "server": ("test", 80),
    }
    request = Request(scope)
    place = list_place_from_request(
        request,
        base_path="/ui/books",
        scalar_keys=("page", "size", "ordering", "q"),
    )
    assert "evil" not in place["carry_query"]
    assert place["list_href"].startswith("/ui/books?")
    qs = _query(place["list_href"])
    assert qs["page"] == ["2"]
    assert qs["size"] == ["25"]
    assert qs["ordering"] == ["-author"]
    assert qs["q"] == ["ada"]
    assert with_query("/ui/books/1", place["carry_query"]).endswith(place["carry_query"])
    assert with_query("/ui/books/1?redirect=1", "page=2") == (
        "/ui/books/1?redirect=1&page=2"
    )
