"""Tests for /api/books, roles, API tokens, and browser auth."""

import logging
import os
from urllib.parse import urlencode

from fastapi.testclient import TestClient

from tests.conftest import create_user_sync, login_as, session_csrf_headers

API_BOOKS = "/api/books"


class TestBooksApi:
    def test_list_requires_auth(self, client: TestClient):
        assert client.get(f"{API_BOOKS}/").status_code == 401

    def test_list_empty(self, auth_client: TestClient):
        response = auth_client.get(f"{API_BOOKS}/")
        assert response.status_code == 200
        body = response.json()
        assert body["total_count"] == 0
        assert body["items"] == []

    def test_create_requires_auth(self, client: TestClient, sample_book_data: dict):
        response = client.post(f"{API_BOOKS}/", json=sample_book_data)
        assert response.status_code == 401

    def test_session_write_requires_csrf(
        self, auth_client: TestClient, sample_book_data: dict
    ):
        response = auth_client.post(f"{API_BOOKS}/", json=sample_book_data)
        assert response.status_code == 403

    def test_crud_flow_authenticated(
        self,
        auth_client: TestClient,
        sample_book_data: dict,
        sample_book_update_data: dict,
    ):
        headers = session_csrf_headers(auth_client)

        create = auth_client.post(
            f"{API_BOOKS}/", json=sample_book_data, headers=headers
        )
        assert create.status_code == 201
        book = create.json()
        book_id = book["id"]
        assert book["title"] == sample_book_data["title"]
        assert book["category"] == "biography"
        assert book["added_by_username"] == os.environ["DEMO_USERNAME"]

        get_one = auth_client.get(f"{API_BOOKS}/{book_id}")
        assert get_one.status_code == 200
        assert get_one.json()["id"] == book_id
        assert get_one.json()["added_by_username"] == os.environ["DEMO_USERNAME"]

        update = auth_client.put(
            f"{API_BOOKS}/{book_id}",
            json=sample_book_update_data,
            headers=headers,
        )
        assert update.status_code == 200
        assert update.json()["title"] == sample_book_update_data["title"]

        search = auth_client.get(
            f"{API_BOOKS}/",
            params={"q": sample_book_update_data["author"]},
        )
        assert search.status_code == 200
        assert search.json()["total_count"] >= 1

        delete = auth_client.delete(f"{API_BOOKS}/{book_id}", headers=headers)
        assert delete.status_code == 204

        missing = auth_client.get(f"{API_BOOKS}/{book_id}")
        assert missing.status_code == 404

    def test_list_filters_and_join_username(
        self, auth_client: TestClient, sample_book_data: dict
    ):
        headers = session_csrf_headers(auth_client)
        other = {
            **sample_book_data,
            "title": "Other Book",
            "category": "mystery",
            "available": False,
            "isbn": "978-9999999999",
        }
        assert (
            auth_client.post(
                f"{API_BOOKS}/", json=sample_book_data, headers=headers
            ).status_code
            == 201
        )
        assert (
            auth_client.post(f"{API_BOOKS}/", json=other, headers=headers).status_code
            == 201
        )

        by_cat = auth_client.get(f"{API_BOOKS}/", params={"category": "mystery"})
        assert by_cat.status_code == 200
        assert by_cat.json()["total_count"] == 1
        assert by_cat.json()["items"][0]["title"] == "Other Book"
        assert by_cat.json()["items"][0]["added_by_username"]

        by_avail = auth_client.get(f"{API_BOOKS}/", params={"available": "false"})
        assert by_avail.status_code == 200
        assert by_avail.json()["total_count"] == 1

        by_isbn = auth_client.get(f"{API_BOOKS}/", params={"q": "978-9999999999"})
        assert by_isbn.status_code == 200
        assert by_isbn.json()["total_count"] == 1

        either = auth_client.get(
            f"{API_BOOKS}/",
            params=[("category", "mystery"), ("category", "biography")],
        )
        assert either.status_code == 200
        titles = {item["title"] for item in either.json()["items"]}
        assert titles == {sample_book_data["title"], "Other Book"}

        both = auth_client.get(
            f"{API_BOOKS}/",
            params=[
                ("category", "mystery"),
                ("category", "biography"),
                ("available", "false"),
            ],
        )
        assert both.status_code == 200
        assert [item["title"] for item in both.json()["items"]] == ["Other Book"]

        invalid = auth_client.get(f"{API_BOOKS}/", params={"category": "not-a-category"})
        assert invalid.status_code == 422

    def test_list_ordering(self, auth_client: TestClient):
        headers = session_csrf_headers(auth_client)
        for title, year in (("Zebra Tales", 1999), ("Aardvark Tales", 2001)):
            assert (
                auth_client.post(
                    f"{API_BOOKS}/",
                    json={"title": title, "author": "Sorter", "year": year},
                    headers=headers,
                ).status_code
                == 201
            )

        asc = auth_client.get(f"{API_BOOKS}/", params={"ordering": "title", "q": "Tales"})
        assert [item["title"] for item in asc.json()["items"]] == [
            "Aardvark Tales",
            "Zebra Tales",
        ]
        desc = auth_client.get(
            f"{API_BOOKS}/", params={"ordering": "-title", "q": "Tales"}
        )
        assert [item["title"] for item in desc.json()["items"]] == [
            "Zebra Tales",
            "Aardvark Tales",
        ]
        unknown = auth_client.get(
            f"{API_BOOKS}/", params={"ordering": "drop table", "q": "Tales"}
        )
        assert unknown.status_code == 200
        assert unknown.json()["items"][0]["title"] == "Aardvark Tales"

        by_year = auth_client.get(
            f"{API_BOOKS}/", params={"ordering": "-year", "q": "Tales"}
        )
        assert [item["title"] for item in by_year.json()["items"]] == [
            "Aardvark Tales",
            "Zebra Tales",
        ]


class TestRoles:
    def test_viewer_cannot_write(self, client: TestClient, sample_book_data: dict):
        create_user_sync("viewer1", "viewerpass", role="viewer")
        login_as(client, "viewer1", "viewerpass")
        headers = session_csrf_headers(client)
        response = client.post(f"{API_BOOKS}/", json=sample_book_data, headers=headers)
        assert response.status_code == 403

        listed = client.get(f"{API_BOOKS}/")
        assert listed.status_code == 200

        table = client.get("/ui/books/table")
        assert table.status_code == 200
        assert "Select all on this page" not in table.text
        assert "Add book" not in table.text
        listed = client.get("/ui/books")
        assert "Add book" not in listed.text
        denied = client.post(
            "/ui/books/table/delete",
            data={"ids": "missing"},
            headers=headers,
        )
        assert denied.status_code == 403

    def test_editor_can_write(self, client: TestClient, sample_book_data: dict):
        create_user_sync("editor1", "editorpass", role="editor")
        login_as(client, "editor1", "editorpass")
        headers = session_csrf_headers(client)
        create = client.post(f"{API_BOOKS}/", json=sample_book_data, headers=headers)
        assert create.status_code == 201

    def test_admin_users_forbidden_for_non_admin(self, client: TestClient):
        create_user_sync("editor2", "editorpass", role="editor")
        login_as(client, "editor2", "editorpass")
        assert client.get("/ui/admin/users").status_code == 403

    def test_admin_users_ok_for_admin(self, auth_client: TestClient):
        response = auth_client.get("/ui/admin/users")
        assert response.status_code == 200
        assert "Users" in response.text


class TestApiAuth:
    def test_token_and_bearer_crud(
        self, client: TestClient, sample_book_data: dict
    ):
        bad = client.post(
            "/api/auth/token",
            json={"username": "nope", "password": "wrong"},
        )
        assert bad.status_code == 401

        token_resp = client.post(
            "/api/auth/token",
            json={
                "username": os.environ["DEMO_USERNAME"],
                "password": os.environ["DEMO_PASSWORD"],
            },
        )
        assert token_resp.status_code == 200
        token = token_resp.json()["access_token"]
        assert token_resp.json()["token_type"] == "bearer"
        headers = {"Authorization": f"Bearer {token}"}

        me = client.get("/api/auth/me", headers=headers)
        assert me.status_code == 200
        assert me.json()["username"] == os.environ["DEMO_USERNAME"]
        assert me.json()["role"] == "admin"

        create = client.post(f"{API_BOOKS}/", json=sample_book_data, headers=headers)
        assert create.status_code == 201
        book_id = create.json()["id"]

        delete = client.delete(f"{API_BOOKS}/{book_id}", headers=headers)
        assert delete.status_code == 204

        revoke = client.delete("/api/auth/token", headers=headers)
        assert revoke.status_code == 204

        me_after = client.get("/api/auth/me", headers=headers)
        assert me_after.status_code == 401

    def test_invalid_bearer_rejected(self, client: TestClient, sample_book_data: dict):
        response = client.post(
            f"{API_BOOKS}/",
            json=sample_book_data,
            headers={"Authorization": "Bearer not-a-real-token"},
        )
        assert response.status_code == 401

    def test_me_requires_auth(self, client: TestClient):
        assert client.get("/api/auth/me").status_code == 401

    def test_revoke_requires_bearer(self, client: TestClient):
        assert client.delete("/api/auth/token").status_code == 401


class TestAuthWeb:
    def test_login_page_ok(self, client: TestClient):
        response = client.get("/auth/login")
        assert response.status_code == 200
        assert "Log in" in response.text

    def test_books_ui_redirects_when_anonymous(self, client: TestClient):
        response = client.get("/ui/books", follow_redirects=False)
        assert response.status_code == 303
        assert response.headers["location"] == "/auth/login"

    def test_books_hx_request_when_anonymous_uses_hx_redirect(
        self, client: TestClient
    ):
        response = client.get(
            "/ui/books",
            headers={"HX-Request": "true"},
            follow_redirects=False,
        )
        assert response.status_code == 204
        assert response.headers["HX-Redirect"] == "/auth/login"
        assert "Log in" not in response.text

    def test_books_ui_ok_when_authenticated(self, auth_client: TestClient):
        response = auth_client.get("/ui/books")
        assert response.status_code == 200
        assert "Books" in response.text
        assert 'aria-sort="ascending"' in response.text
        assert "table-sort-link" in response.text
        assert 'aria-label="Rows per page"' in response.text
        assert 'data-list-page-size' in response.text
        assert 'class="select"' in response.text
        assert "ordering=title" in response.text
        assert 'data-list-new="/ui/books/new"' in response.text
        assert (
            'href="/ui/books/new?page=1&amp;size=10&amp;ordering=title&amp;return_to=list"'
            in response.text
        )
        assert "Add book" in response.text
        assert 'id="book-title"' not in response.text
        assert 'class="field-label-with-spinner"' in response.text
        assert 'id="books-indicator"' in response.text
        assert "request-spinner" in response.text
        assert ">Loading</p>" not in response.text

        resorted = auth_client.get("/ui/books", params={"ordering": "-author"})
        assert 'aria-sort="descending"' in resorted.text
        assert "table-sort-link--desc" in resorted.text
        assert (
            'href="/ui/books/new?page=1&amp;size=10&amp;ordering=-author&amp;return_to=list"'
            in resorted.text
        )

    def test_books_pager_numbers_keep_the_query(self, auth_client: TestClient):
        headers = session_csrf_headers(auth_client)
        for index in range(11):
            created = auth_client.post(
                f"{API_BOOKS}/",
                json={"title": f"Pager {index:02d}", "author": "Ada", "category": "other"},
                headers=headers,
            )
            assert created.status_code == 201

        page = auth_client.get("/ui/books", params={"ordering": "-title"})
        assert page.status_code == 200
        assert "11 books" in page.text
        assert "Page 1 of 2" in page.text
        assert "· page" not in page.text
        assert 'aria-current="page"' in page.text
        assert 'aria-label="Go to page 2"' in page.text
        assert "page=2" in page.text
        assert "ordering=-title" in page.text
        assert 'aria-label="Go to last page"' in page.text
        assert "…" not in page.text

        table = auth_client.get("/ui/books/table", params={"ordering": "-title"})
        assert "Page 1 of 2" in table.text
        assert 'aria-label="Go to page 2"' in table.text
        assert "ordering=-title" in table.text

    def test_dashboard_requires_login(self, client: TestClient):
        anonymous = client.get("/ui/dashboard", follow_redirects=False)
        assert anonymous.status_code == 303
        assert anonymous.headers["location"] == "/auth/login"

    def test_dashboard_shell(self, auth_client: TestClient):
        page = auth_client.get("/ui/dashboard")
        assert page.status_code == 200
        assert "Dashboard" in page.text
        assert 'href="/ui/books"' in page.text
        assert 'aria-label="App"' in page.text
        assert 'aria-label="Samples"' in page.text
        app_nav, samples_nav = page.text.split('aria-label="Samples"', 1)
        assert ">Settings</span>" in app_nav
        assert ">Settings</span>" not in samples_nav.split("</aside>", 1)[0]
        assert "basecoat.min.css" in page.text

        users = auth_client.get("/ui/users")
        assert users.status_code == 200
        assert "Users" in users.text

        components = auth_client.get("/ui/components")
        assert components.status_code == 200
        assert 'class="badge"' in components.text
        assert auth_client.get("/ui/headers/simple").status_code == 404
        assert auth_client.get("/ui/cheatsheet").status_code == 404
        assert 'class="shell-header"' in page.text
        assert 'aria-label="Breadcrumb"' in page.text
        assert 'aria-label="Toggle sidebar"' in page.text
        assert "sidebarOpen" in page.text
        assert 'aria-label="Toggle dark mode"' in page.text
        assert 'data-tooltip="Toggle dark mode"' in page.text
        assert 'data-side="bottom"' in page.text
        assert 'aria-label="Color theme"' in page.text
        assert 'data-color-value="default"' in page.text
        assert 'data-color-value="blue"' not in page.text
        assert 'data-color-value="teal"' not in page.text
        assert 'data-color-value="grey"' not in page.text
        assert 'data-color-value="graphite"' in page.text
        assert "Graphite" in page.text
        assert 'data-color-value="nature"' in page.text
        assert "Nature" in page.text
        assert 'data-color-value="mocha-mousse"' in page.text
        assert "Mocha Mousse" in page.text
        assert 'data-color-value="perpetuity"' in page.text
        assert "Perpetuity" in page.text
        assert 'id="account-menu"' in page.text
        assert 'role="menuitem" href="/ui/settings"' in page.text
        assert 'action="/auth/logout"' in page.text

    def test_shell_layout_cookie(self, auth_client: TestClient):
        page = auth_client.get("/ui/settings")
        assert 'aria-label="Settings"' in page.text
        assert 'aria-current="page">Profile</a>' in page.text
        assert 'href="/ui/settings/account"' in page.text
        assert 'href="/ui/settings/appearance"' in page.text
        nav = page.text.split('aria-label="Settings"', 1)[1].split("</nav>", 1)[0]
        assert nav.find(">Profile</a>") < nav.find(">Account</a>") < nav.find(">Appearance</a>")
        assert "Alex Rivera" not in page.text
        assert "These forms are samples" not in page.text
        appearance = auth_client.get("/ui/settings/appearance")
        assert 'aria-current="page">Appearance</a>' in appearance.text
        assert 'action="/ui/shell"' in appearance.text
        assert 'action="/ui/view"' in appearance.text
        assert 'data-autosubmit' in appearance.text
        assert 'data-theme-switch' in appearance.text
        assert 'data-appearance-color' in appearance.text
        assert 'data-value="graphite"' in appearance.text
        assert "Graphite" in appearance.text
        assert 'data-value="nature"' in appearance.text
        assert "Nature" in appearance.text
        assert 'data-value="mocha-mousse"' in appearance.text
        assert "Mocha Mousse" in appearance.text
        assert 'data-value="perpetuity"' in appearance.text
        assert "Perpetuity" in appearance.text
        assert 'action="/ui/page-size"' in appearance.text
        assert "Save shell" not in appearance.text
        assert "Save view" not in appearance.text
        assert 'id="help"' in appearance.text
        csrf = appearance.text.split('name="csrf_token" value="', 1)[1].split('"', 1)[0]
        switched = auth_client.post(
            "/ui/shell",
            data={"csrf_token": csrf, "layout": "sidebar", "next": "/ui/dashboard"},
            follow_redirects=False,
        )
        assert switched.status_code == 303
        assert switched.headers["location"] == "/ui/dashboard"
        assert "shell_layout=sidebar" in switched.headers["set-cookie"]

        sidebar = auth_client.get("/ui/dashboard")
        assert 'class="shell-header"' not in sidebar.text
        assert 'class="shell-toggle"' in sidebar.text
        assert 'aria-label="Breadcrumb"' in sidebar.text
        assert sidebar.text.count('aria-label="Toggle dark mode"') == 1
        assert sidebar.text.count('aria-label="Color theme"') == 1
        assert sidebar.text.count('data-side="right"') == 2

        rejected = auth_client.post(
            "/ui/shell",
            data={"csrf_token": csrf, "layout": "sidebar", "next": "https://example.com"},
            follow_redirects=False,
        )
        assert rejected.status_code == 303
        assert rejected.headers["location"] == "/ui/settings"

    def test_content_width_cookie(self, auth_client: TestClient):
        page = auth_client.get("/ui/settings/appearance")
        assert 'data-width="centered"' in page.text
        assert 'action="/ui/view"' in page.text
        csrf = page.text.split('name="csrf_token" value="', 1)[1].split('"', 1)[0]
        switched = auth_client.post(
            "/ui/view",
            data={"csrf_token": csrf, "width": "wide", "next": "/ui/admin/users"},
            follow_redirects=False,
        )
        assert switched.status_code == 303
        assert switched.headers["location"] == "/ui/admin/users"
        assert "content_width=wide" in switched.headers["set-cookie"]

        users = auth_client.get("/ui/admin/users")
        assert 'data-width="wide"' in users.text

        rejected = auth_client.post(
            "/ui/view",
            data={"csrf_token": csrf, "width": "narrow", "next": "/ui/settings"},
            follow_redirects=False,
        )
        assert rejected.status_code == 303
        assert "content_width=centered" in rejected.headers["set-cookie"]

    def test_page_size_cookie(self, auth_client: TestClient):
        page = auth_client.get("/ui/settings/appearance")
        assert 'action="/ui/page-size"' in page.text
        assert ">Rows per page</h3>" in page.text
        assert 'id="page-size-0"' not in page.text
        csrf = page.text.split('name="csrf_token" value="', 1)[1].split('"', 1)[0]
        switched = auth_client.post(
            "/ui/page-size",
            data={"csrf_token": csrf, "size": "50", "next": "/ui/books"},
            follow_redirects=False,
        )
        assert switched.status_code == 303
        assert switched.headers["location"] == "/ui/books"
        assert "page_size=50" in switched.headers["set-cookie"]

        books = auth_client.get("/ui/books")
        assert "data-list-page-size" in books.text
        assert ">50</span>" in books.text
        assert 'data-value="0"' not in books.text

        remembered = auth_client.get("/ui/books?size=25", follow_redirects=False)
        assert "page_size=25" in remembered.headers.get("set-cookie", "")

        rejected = auth_client.post(
            "/ui/page-size",
            data={"csrf_token": csrf, "size": "7", "next": "/ui/settings/appearance"},
            follow_redirects=False,
        )
        assert rejected.status_code == 303
        assert "page_size=10" in rejected.headers["set-cookie"]

        api = auth_client.get("/api/books/")
        assert api.status_code == 200
        assert api.json()["size"] == 10
        assert auth_client.get("/ui/settings").text.count('data-width="centered"') == 1

    def test_books_hx_partial_and_search(self, auth_client: TestClient):
        headers = session_csrf_headers(auth_client)
        auth_client.post(
            f"{API_BOOKS}/",
            json={
                "title": "Searchable Title",
                "author": "Author X",
                "year": 2001,
                "notes": None,
                "category": "fiction",
                "available": True,
            },
            headers=headers,
        )

        partial = auth_client.get(
            "/ui/books",
            headers={"HX-Request": "true"},
        )
        assert partial.status_code == 200
        assert "<table" in partial.text
        assert "<html" not in partial.text.lower()

        search = auth_client.get(
            "/ui/books",
            params={"q": "Searchable", "page": 1, "size": 10},
            headers={"HX-Request": "true"},
        )
        assert search.status_code == 200
        assert "Searchable Title" in search.text

        page = auth_client.get(
            "/ui/books",
            params={"page": 1, "size": 1},
        )
        assert page.status_code == 200

    def test_books_history_restore_is_a_full_page(self, auth_client: TestClient):
        partial = auth_client.get("/ui/books", headers={"HX-Request": "true"})
        assert partial.status_code == 200
        assert "<html" not in partial.text.lower()

        restored = auth_client.get(
            "/ui/books",
            headers={
                "HX-Request": "true",
                "HX-History-Restore-Request": "true",
            },
        )
        assert restored.status_code == 200
        assert "<html" in restored.text.lower()
        assert "htmx.min.js" in restored.text

        search = auth_client.get(
            "/ui/books/search",
            headers={
                "HX-Request": "true",
                "HX-History-Restore-Request": "true",
            },
        )
        assert search.status_code == 200
        assert "<html" in search.text.lower()
        assert "Search books" in search.text

    def test_ui_includes_confirm_dialog_and_toaster(
        self, auth_client: TestClient
    ):
        headers = session_csrf_headers(auth_client)
        auth_client.post(
            f"{API_BOOKS}/",
            json={"title": "Has Delete", "author": "A", "category": "other"},
            headers=headers,
        )
        page = auth_client.get("/ui/books")
        assert page.status_code == 200
        assert 'id="confirm-dialog"' in page.text
        assert 'id="confirm-dialog-phrase"' in page.text
        assert "Type DELETE to confirm" in page.text
        assert 'id="toaster"' in page.text
        assert 'class="toaster"' in page.text
        assert 'role="list"' in page.text
        assert 'hx-trigger="confirmed-delete"' in page.text

    def test_advanced_search_page(self, auth_client: TestClient):
        headers = session_csrf_headers(auth_client)
        auth_client.post(
            f"{API_BOOKS}/",
            json={
                "title": "Filter Me",
                "author": "Y",
                "category": "fantasy",
                "available": True,
                "year": 1999,
            },
            headers=headers,
        )
        page = auth_client.get("/ui/books/search")
        assert page.status_code == 200
        assert "Search books" in page.text
        assert 'name="category"' in page.text
        assert 'class="field-label-with-spinner"' in page.text
        assert 'id="books-indicator"' in page.text
        assert "request-spinner" in page.text
        assert "Sci-Fi" in page.text or "Fantasy" in page.text

        filtered = auth_client.get(
            "/ui/books/search",
            params={"category": "fantasy", "available": "true"},
            headers={"HX-Request": "true"},
        )
        assert filtered.status_code == 200
        assert "Filter Me" in filtered.text
        assert "Active filters" in filtered.text
        assert "Fantasy" in filtered.text
        assert "<html" not in filtered.text.lower()

    def test_books_table_set_filters_and_bulk_delete(self, auth_client: TestClient):
        headers = session_csrf_headers(auth_client)
        created = {}
        for title, category, available in (
            ("Table Fiction", "fiction", True),
            ("Table Mystery", "mystery", False),
            ("Table Biography", "biography", True),
        ):
            response = auth_client.post(
                f"{API_BOOKS}/",
                json={
                    "title": title,
                    "author": "Table",
                    "category": category,
                    "available": available,
                },
                headers=headers,
            )
            assert response.status_code == 201
            created[title] = response.json()["id"]

        page = auth_client.get("/ui/books/table")
        assert page.status_code == 200
        assert "Books table" in page.text
        assert 'class="page-title-with-spinner"' in page.text
        assert 'id="books-table-indicator"' in page.text
        assert "request-spinner" in page.text
        assert "Select all on this page" in page.text
        assert "return_to=table" in page.text
        assert 'data-list-new="/ui/books/new"' in page.text
        assert "href=\"/ui/books/new?return_to=table" in page.text

        either = auth_client.get(
            "/ui/books/table",
            params=[("category", "fiction"), ("category", "mystery")],
            headers={"HX-Request": "true"},
        )
        assert either.status_code == 200
        assert "Table Fiction" in either.text
        assert "Table Mystery" in either.text
        assert "Table Biography" not in either.text
        assert "Clear" in either.text
        assert "<html" not in either.text.lower()

        narrowed = auth_client.get(
            "/ui/books/table",
            params=[
                ("category", "fiction"),
                ("category", "mystery"),
                ("available", "0"),
            ],
            headers={"HX-Request": "true"},
        )
        assert "Table Mystery" in narrowed.text
        assert "Table Fiction" not in narrowed.text

        deleted = auth_client.post(
            "/ui/books/table/delete",
            content=urlencode(
                [
                    ("ids", created["Table Fiction"]),
                    ("ids", created["Table Mystery"]),
                ]
            ).encode(),
            headers={
                **headers,
                "HX-Request": "true",
                "Content-Type": "application/x-www-form-urlencoded",
            },
        )
        assert deleted.status_code == 200
        assert '"description": "Deleted 2 books"' in deleted.headers["HX-Trigger"]
        assert '"category": "success"' in deleted.headers["HX-Trigger"]
        assert "Table Fiction" not in deleted.text
        assert "Table Mystery" not in deleted.text
        assert "Table Biography" in deleted.text

    def test_ui_delete_triggers_toast_header(self, auth_client: TestClient):
        headers = session_csrf_headers(auth_client)
        created = auth_client.post(
            f"{API_BOOKS}/",
            json={
                "title": "Toast Delete",
                "author": "Z",
                "category": "other",
            },
            headers=headers,
        )
        assert created.status_code == 201
        book_id = created.json()["id"]
        deleted = auth_client.delete(
            f"/ui/books/{book_id}?page=1&size=10&return_to=list",
            headers={**headers, "HX-Request": "true"},
        )
        assert deleted.status_code == 200
        assert "HX-Trigger" in deleted.headers
        assert "showToast" in deleted.headers["HX-Trigger"]
        assert '"description": "Book deleted"' in deleted.headers["HX-Trigger"]
        assert '"category": "success"' in deleted.headers["HX-Trigger"]

    def test_ui_update_triggers_toast_header(self, auth_client: TestClient):
        headers = session_csrf_headers(auth_client)
        created = auth_client.post(
            f"{API_BOOKS}/",
            json={
                "title": "Toast Save",
                "author": "Z",
                "category": "other",
            },
            headers=headers,
        )
        assert created.status_code == 201
        book_id = created.json()["id"]
        saved = auth_client.put(
            f"/ui/books/{book_id}",
            data={"title": "Toast Save", "author": "Z", "category": "other"},
            headers={**headers, "HX-Request": "true"},
        )
        assert saved.status_code == 200
        assert "Toast Save" in saved.text
        assert '"description": "Book saved"' in saved.headers["HX-Trigger"]
        assert '"category": "success"' in saved.headers["HX-Trigger"]

    def test_book_pages_create_show_edit_and_delete(self, auth_client: TestClient):
        headers = session_csrf_headers(auth_client)
        new_page = auth_client.get("/ui/books/new")
        assert new_page.status_code == 200
        assert "<html" in new_page.text.lower()
        assert 'action="/ui/books"' in new_page.text
        assert 'name="next" value="detail"' in new_page.text
        assert 'data-variant="outline" href="/ui/books"' in new_page.text

        list_query = {"page": 2, "size": 25, "ordering": "-author", "return_to": "list"}
        new_from_list = auth_client.get("/ui/books/new", params=list_query)
        assert new_from_list.status_code == 200
        assert (
            'action="/ui/books?page=2&amp;size=25&amp;ordering=-author&amp;return_to=list"'
            in new_from_list.text
        )
        assert (
            'data-variant="outline" href="/ui/books?page=2&amp;size=25&amp;ordering=-author"'
            in new_from_list.text
        )

        created = auth_client.post(
            "/ui/books",
            params=list_query,
            data={
                "title": "Page Book",
                "author": "Ada",
                "category": "fiction",
                "next": "detail",
            },
            headers=headers,
            follow_redirects=False,
        )
        assert created.status_code == 303
        location = created.headers["location"]
        assert location.startswith("/ui/books/")
        assert "page=2" in location
        assert "size=25" in location
        assert "ordering=-author" in location
        assert "return_to=list" in location
        book_id = location.split("?", 1)[0].rsplit("/", 1)[-1]

        detail = auth_client.get(f"/ui/books/{book_id}")
        assert detail.status_code == 200
        assert "Page Book" in detail.text
        assert f'href="/ui/books/{book_id}/edit"' in detail.text

        listed = auth_client.get("/ui/books")
        assert f"/ui/books/{book_id}" in listed.text
        assert ">50</span>" not in listed.text
        assert ">25</span>" in listed.text

        edit = auth_client.get(f"/ui/books/{book_id}/edit")
        assert edit.status_code == 200
        assert "<html" in edit.text.lower()
        assert f'action="/ui/books/{book_id}/edit"' in edit.text
        assert "redirect=1" in edit.text

        row = auth_client.get(
            f"/ui/books/{book_id}/edit",
            headers={"HX-Request": "true"},
        )
        assert row.status_code == 200
        assert "<html" not in row.text.lower()
        assert f'hx-put="/ui/books/{book_id}"' in row.text

        saved = auth_client.post(
            f"/ui/books/{book_id}/edit",
            data={"title": "Page Book Revised", "author": "Ada", "category": "fiction"},
            headers=headers,
            follow_redirects=False,
        )
        assert saved.status_code == 303
        assert saved.headers["location"] == f"/ui/books/{book_id}"
        revised = auth_client.get(saved.headers["location"])
        assert "Page Book Revised" in revised.text
        assert 'data-description="Book saved"' in revised.text
        assert 'data-category="success"' in revised.text

        deleted = auth_client.delete(
            f"/ui/books/{book_id}?redirect=1",
            headers={**headers, "HX-Request": "true"},
        )
        assert deleted.status_code == 200
        assert deleted.headers["HX-Redirect"] == "/ui/books"
        listing = auth_client.get("/ui/books")
        assert 'data-description="Book deleted"' in listing.text
        assert 'data-category="success"' in listing.text
        missing = auth_client.get(f"/ui/books/{book_id}")
        assert missing.status_code == 404

    def test_book_page_keeps_the_list_query(self, auth_client: TestClient):
        headers = session_csrf_headers(auth_client)
        created = auth_client.post(
            f"{API_BOOKS}/",
            json={"title": "Paged Book", "author": "Ada", "category": "fiction"},
            headers=headers,
        )
        assert created.status_code == 201
        book_id = created.json()["id"]

        plain_list = auth_client.get("/ui/books")
        assert f'href="/ui/books/{book_id}"' in plain_list.text
        assert f'href="/ui/books/{book_id}?' not in plain_list.text

        listed = auth_client.get("/ui/books", params={"size": 25, "ordering": "-author"})
        assert (
            f'href="/ui/books/{book_id}?page=1&amp;size=25&amp;ordering=-author&amp;return_to=list"'
            in listed.text
        )

        query = {"page": 2, "size": 25, "ordering": "-author", "return_to": "list"}
        carried = "page=2&amp;size=25&amp;ordering=-author&amp;return_to=list"
        detail = auth_client.get(f"/ui/books/{book_id}", params=query)
        assert 'href="/ui/books?page=2&amp;size=25&amp;ordering=-author"' in detail.text
        assert f'href="/ui/books/{book_id}/edit?{carried}"' in detail.text

        plain = auth_client.get(f"/ui/books/{book_id}")
        assert 'href="/ui/books">Back to the list' in plain.text

        edit = auth_client.get(f"/ui/books/{book_id}/edit", params=query)
        assert f'action="/ui/books/{book_id}/edit?{carried}"' in edit.text
        assert 'data-variant="outline" href="/ui/books?page=2&amp;size=25&amp;ordering=-author"' in edit.text
        assert f"redirect=1&amp;{carried}" in edit.text

        saved = auth_client.post(
            f"/ui/books/{book_id}/edit",
            params=query,
            data={"title": "Paged Book", "author": "Ada", "category": "fiction"},
            headers=headers,
            follow_redirects=False,
        )
        assert saved.status_code == 303
        assert (
            saved.headers["location"]
            == f"/ui/books/{book_id}?page=2&size=25&ordering=-author&return_to=list"
        )

        search = auth_client.get(
            f"/ui/books/{book_id}",
            params={"q": "Ada", "category": "fiction", "return_to": "search"},
        )
        assert (
            'href="/ui/books/search?page=1&amp;size=25&amp;ordering=title&amp;q=Ada&amp;category=fiction"'
            in search.text
        )

        deleted = auth_client.delete(
            f"/ui/books/{book_id}",
            params={**query, "redirect": 1},
            headers={**headers, "HX-Request": "true"},
        )
        assert deleted.status_code == 200
        assert (
            deleted.headers["HX-Redirect"]
            == "/ui/books?page=2&size=25&ordering=-author"
        )

    def test_login_logout(self, client: TestClient):
        page = client.get("/auth/login")
        assert "data-show-password" not in page.text
        csrf = page.text.split('name="csrf_token" value="', 1)[1].split('"', 1)[0]
        login = client.post(
            "/auth/login",
            data={
                "username": os.environ["DEMO_USERNAME"],
                "password": os.environ["DEMO_PASSWORD"],
                "csrf_token": csrf,
            },
            follow_redirects=False,
        )
        assert login.status_code == 303

        ui = client.get("/ui/books")
        assert ui.status_code == 200
        csrf = ui.text.split('name="csrf_token" value="', 1)[1].split('"', 1)[0]

        logout = client.post(
            "/auth/logout",
            data={"csrf_token": csrf},
            follow_redirects=False,
        )
        assert logout.status_code == 303

        again = client.get("/ui/books", follow_redirects=False)
        assert again.status_code == 303

    def test_failed_login_logs_username_not_password(
        self, client: TestClient, caplog
    ):
        page = client.get("/auth/login")
        csrf = page.text.split('name="csrf_token" value="', 1)[1].split('"', 1)[0]
        secret = "super-secret-password-not-for-logs"
        with caplog.at_level(logging.WARNING, logger="app.ui.auth_routes"):
            response = client.post(
                "/auth/login",
                data={
                    "username": "nobody",
                    "password": secret,
                    "csrf_token": csrf,
                },
                follow_redirects=False,
            )
        assert response.status_code == 400
        assert "Login failed for username=nobody" in caplog.text
        assert secret not in caplog.text

    def test_login_rejects_bad_csrf(self, client: TestClient):
        client.get("/auth/login")
        response = client.post(
            "/auth/login",
            data={
                "username": os.environ["DEMO_USERNAME"],
                "password": os.environ["DEMO_PASSWORD"],
                "csrf_token": "not-the-real-token",
            },
            follow_redirects=False,
        )
        assert response.status_code == 403

    def test_get_logout_removed(self, client: TestClient):
        assert client.get("/auth/logout").status_code == 405


class TestHealthSqlite:
    def test_health_includes_sqlite(self, client: TestClient):
        response = client.get("/health")
        assert response.status_code == 200
        body = response.json()
        assert "sqlite_ping" in body
        assert body["sqlite_ping"] == "ok"


class TestRoot:
    def test_root_redirects_to_ui(self, client: TestClient):
        response = client.get("/", follow_redirects=False)
        assert response.status_code == 303
        assert response.headers["location"] == "/ui/dashboard"
