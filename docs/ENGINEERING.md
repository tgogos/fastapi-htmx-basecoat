# Engineering notes

Decisions for this boilerplate. Prefer simple, robust, boring.

This file is the source of truth for architecture and conventions. When a decision or the code changes, update this document in the same change so it stays accurate for future readers (and agents). Do not refer to chat threads, option letters, or temporary debate labels.

## Goals

- Mature shape (clear modules, auth, tests, Docker) without shortcuts that fight growth.
- One primary full-stack path; teaching demos stay thin and deletable from a fork.
- Async-first; raw SQL (no ORM); Pydantic at the HTTP edge only.
- **HTML-first / HTMX** for the browser UI; `/api` JSON for machines. Not an SPA. HTMX is pinned to **4.0.2** in `app/ui/static/js/htmx.min.js`. Teach and copy from [four.htmx.org](https://four.htmx.org/docs).

### HTMX 4

Books markup already puts `hx-get`, `hx-target`, and `hx-swap` on the element that makes the request, so those buttons do not rely on attribute inheritance. These parts are specific to 4.x:

- `app.js` listens for `htmx:config:request` and writes the CSRF token on `event.detail.ctx.request.headers`. The 2.x names `htmx:configRequest` and `event.detail.headers` do not fire.
- The same file listens for `htmx:after:history:push` (the 2.x name was `htmx:pushedIntoHistory`). The page-size control calls `htmx.ajax` with `push`, and the select carries `hx-indicator`. `pushUrl` and `indicator` are not `htmx.ajax` arguments in 4.x.
- From 4.0.2, a pending `delay` or `throttle` is cancelled only by another trigger in the same `hx-trigger` value (not by `hx-on`). Debounced search relies on that.
- Back and Forward refetch the URL and still send `HX-Request`. `_wants_books_partial` returns the full page when `HX-History-Restore-Request` is set, and the table fragment otherwise. `/ui/books` and `/ui/books/search` both use it.
- HTTP 4xx and 5xx responses swap into the target. A books form that returns `400` with table HTML shows that HTML.
- An expired or missing session on an HTMX request must not return a normal `303` to `/auth/login`. HTMX would follow it and swap the login page into the fragment target. The `LoginRequired` handler returns `204` with `HX-Redirect: /auth/login` when `HX-Request` is set, so the whole window navigates. Full-page visits still use `303`.

### FastAPI / Starlette

FastAPI is pinned in `pyproject.toml` (`fastapi[standard]==0.168.0`). Starlette is not pinned there; it comes in as FastAPI’s dependency and is resolved in `uv.lock` (currently **1.10.0**; FastAPI 0.168 still requires Starlette ≥ 1.6). Starlette **1.x** is intentional — security updates land through that line. Do not force Starlette back to 0.x without a concrete break and an update to this note. Prefer FastAPI’s declared range plus the lockfile unless an override is required. From 0.162.0, omitted boolean form fields no longer become `False` by inference — declare `bool = Form(False)` for checkboxes. This app’s book `available` field uses `str | None = Form(None)` instead. From 0.163.0, `Depends(max_concurrency=…)` can limit concurrent runs of a dependency; this app does not use that yet. From 0.164.0 / 0.165.0, `max_body_size` and `form_limits` can be set on the app, a router, or a route ([request body limits](https://fastapi.tiangolo.com/advanced/request-body-limits/)). Defaults leave the whole body unlimited (`max_body_size=None`) and keep Starlette’s form parser caps (`max_fields` / `max_files` 1000, `max_part_size` 1 MiB per text field). This app does not set custom limits yet. 0.165.1 / 0.165.2 are patch fixes (Swagger multi-file upload; OpenTelemetry 1.46 logging) with no API change for this app. From 0.166.0, lifespan can expose dependencies. From 0.167.0, `dependencies=` lists can take `Annotated` dependencies. From 0.168.0, `Depends()` can wrap a `@contextmanager` or `@asynccontextmanager`. This app does not use those yet.

`pyproject.toml` declares `[tool.fastapi] entrypoint = "app.main:app"` so `fastapi dev` / `fastapi run`, FastAPI Cloud, and editor tooling can find the app without a path argument. Keep that entrypoint accurate when the ASGI object moves.

### Annotated auth dependencies

Handler parameters use Annotated aliases from `app/auth/deps.py`, not inline `Depends(require_…)`:

| Alias | For | Wraps |
|-------|-----|-------|
| `UserDep` | JSON `/api` | `require_user` (Bearer or session; CSRF on session mutations) |
| `EditorDep` / `AdminDep` | JSON `/api` | role gates on top of `require_user` |
| `HtmlUserDep` | HTML `/ui` | `require_user_html` (session; `LoginRequired`) |
| `HtmlEditorDep` / `HtmlAdminDep` | HTML `/ui` | role gates; `ForbiddenPage` when too low |

Example: `async def me(user: UserDep) -> UserPublic:`. Router-level side effects that inject nothing stay as `dependencies=[Depends(verify_csrf)]` (and `Depends(require_user_html)` when a route only gates access that way). Add a new alias next to the underlying function when you introduce a reusable auth dependency; export it from `app/auth/__init__.py`.

## Choosing technologies (agents)

This file wins over generic FastAPI tutorials, checklists, or agent skills. Those often assume SQLModel/SQLAlchemy, JWT, SPA front ends, OpenTelemetry, or a frontend build by default. **Do not apply those defaults here.**

When picking a library or path:

1. Prefer what this repo already ships for that concern (see **Goals**, **Product shape**, **Non-negotiables**, **Out of scope**).
2. Copy primary-path style (`/api/books`, `/ui/books`, `app/auth/deps.py` aliases) rather than inventing a parallel stack.
3. Treat skill or blog advice as a checklist of questions, not a rewrite plan. Adopt a suggestion only when it fits these notes; if it conflicts, keep the boilerplate choice and update this file only when the project deliberately changes course.
4. New architectural patterns require an update to this document in the same change.

## UI architecture (HTML-first)

Prefer boring, server-driven UI over client frameworks. Concrete HTMX usage is under **HTMX patterns in use**.

### Principles

| Principle | Meaning |
|-----------|---------|
| **Server owns the truth** | Pages and HTMX fragments are the UI. Do not grow a client-side app store or SPA router. |
| **HTML first** | First paint and list/filter/mutation flows are server-rendered HTML (Jinja + the Basecoat admin shell). |
| **HTMX for interaction** | Search, filters, pagination, and forms use HTMX swaps. |
| **Small JS islands** | Basecoat owns its standard component behaviour. Use native HTML next, then small vanilla-JavaScript modules for browser-owned state such as confirmation, toasts, row selection, chart initialisation, theme preferences, and HTMX integration. Keep responsibilities focused; multiple directly loaded scripts are preferable to one growing application script and do not require a build step. A bounded framework island is the exception for a specialised workspace — see **Client-side boundary**. |
| **Progressive enhancement** | Pagination links keep usable `href`s; forms still work without JS where practical. |
| **Shareable URLs** | List/search use `hx-push-url`. |

### What not to add by default

- **No client framework by default** — do not introduce Alpine, React, Vue, Svelte, or another browser application framework for ordinary forms, navigation, filtering, pagination, dialogs, or local show/hide state.
- **No SPA routing or frontend build step for the application shell** — FastAPI owns routes and renders the surrounding document. Static CSS and JavaScript under `app/ui/static/` remain the default.
- **No client i18n framework** — if i18n lands, prefer server-side templates.

### Client-side boundary

Use HTMX when an interaction needs the server and the server can return the next HTML representation.

Use native HTML, Basecoat, or a small vanilla-JavaScript island when state exists only in the browser, such as opening a menu, showing a dialog, selecting rows on the current page, rendering a chart, or attaching a request header.

A bounded React or other framework island is allowed when a feature owns substantial, interconnected browser state or a specialised rendering lifecycle—for example, a live operational map, 3D digital twin, timeline-driven workspace, or tightly coupled real-time visualisations. Document the reason, mount point, server/data contract, authentication boundary, and lifecycle in this file when introducing one.

Do not move the application shell, ordinary CRUD workflows, or server-owned state into a client framework merely because one specialised workspace requires it.

### Accessibility baseline

Target WCAG 2 Level AA for application pages.

- Prefer native semantic elements and behaviour before ARIA.
- Use links for navigation, buttons for actions, labels for controls, a meaningful heading hierarchy, and `aria-current="page"` for active navigation.
- All interactive components must work with a keyboard and expose visible focus.
- Menus, dialogs, tabs, toasts, and other Basecoat components must retain their documented roles, labels, focus behaviour, and keyboard interaction after HTMX swaps.
- The skip link must become visible when focused.
- Do not communicate status or meaning through colour alone.
- Respect `prefers-reduced-motion` for custom animation.
- Charts and maps need a text summary, table, or other appropriate alternative when they communicate information that is not available elsewhere.
- HTMX updates that materially change context must preserve or deliberately move focus and announce important success or error states where appropriate.

Automated accessibility checks are useful regression tests but do not constitute a WCAG compliance claim.

### Admin shell

The shared shell (`templates/layout.html`) loads Basecoat 1.4.9. Files: `app/ui/static/vendor/basecoat/basecoat.min.css` (the standalone Vega bundle, `basecoat-vega.cdn.min.css` from `basecoat-css@1.4.9`) and `app/ui/static/vendor/basecoat/js/all.min.js`. Upstream Jinja macros from the same package sit in `app/ui/templates/basecoat/` as reference copies; nothing in this app imports them. Pages use hand-written HTML with Basecoat classes (sidebar, confirm dialog, toaster, menus). There is no Tailwind or npm build: the standalone bundle already contains the component CSS, but not every Tailwind utility. Page layout that the bundle does not provide lives in `app/ui/static/css/app.css`. Interactive Basecoat components call `window.basecoat.initAll()` after HTMX inserts HTML, and `window.basecoat.initAll({ force: true })` when HTMX restores a page from history. Before an HTMX swap or history restore, `app.js` calls `window.basecoat.deferMutations()` so Basecoat's MutationObserver waits until settle; the matching release runs just before `initAll`. HTMX's settle morph must leave Basecoat's `data-basecoat-component` and `data-*-initialized` markers alone; `app.js` adds those attributes to `htmx.config.morphIgnore` (including 1.4 markers such as context-menu, menubar, navigation-menu, and resizable). Stripping them makes the settle pass bind a swapped menu a second time, and the next click opens and closes it. From 1.4.5, `basecoat.refresh()` also restores those markers when a morph removes them from a live instance. Calendar / Date Picker need Flatpickr and the separate `date-picker.js` script; this app does not vendor those unless a page uses them. The shell toaster is Basecoat’s list markup; server-driven toasts use the Basecoat config shape (see **Toasts** under HTMX patterns). Toast `title` / `description` text is escaped by default (pass `html: true` only when raw HTML is intentional). Modal dialogs lock page scroll and close on backdrop only when the press started there; the confirm dialog in `app.js` follows the same rule.

Dashboard, books, users, settings, and the sample pages (users layout, forms, tables, components, blank) use Basecoat classes. `/ui/components` is the component reference: one example each of the pieces in the Basecoat docs, plus a type specimen of plain headings. Vega resets `h1`–`h6` to the body size; a card title is the styled heading. A page title is `.page-head h1`. That head draws a 1px line in `var(--border)` under the title and subtitle, with 1rem of space around the line and 1.5rem from 48rem up. A settings group draws the same line under its own title. The fields sit under that line, without a card. Basecoat's `hr` stays the menu separator. Chart.js stays vendored because the dashboard chart loads it. Do not add another global component framework stylesheet. Page-specific CSS may still be justified.

`templates/layout.html` is the shell. The sidebar (`partials/sidebar.html`) is the Basecoat sidebar: brand in its header, and the App and Samples groups in its section. Each link starts with an inline icon; Basecoat sizes that SVG. The default layout also paints a content header in the column beside the sidebar: the same toggle button, Basecoat's theme switcher, and an account menu. The breadcrumb (`{% block breadcrumb %}`) is the first thing in the page, in both layouts. The menu trigger is a Basecoat avatar button. Its label and initials use the display name when one is set, and the username otherwise. The open menu repeats that name in a stronger line, with the username in a smaller muted line under it when the two differ. Its items are Settings and Sign out. Sign out stays a POST with the CSRF token. The switcher calls `window.basecoat.theme.toggle()` and stores the mode in `localStorage.themeMode`. A palette button beside it stores `localStorage.colorTheme` (`default`, `graphite`, `nature`, `mocha-mousse`, or `perpetuity`) and sets `data-color` on the document. Default leaves the Vega tokens alone. Fuller palettes (`graphite`, `nature`, `mocha-mousse`, `perpetuity`, from tweakcn) override semantic colour tokens only — background, foreground, card, muted, border, sidebar, charts, etc. — not radius, fonts, or shadows. The header toggle stores the desktop sidebar open state in `localStorage.sidebarOpen` (`true` or `false`). A missing value leaves the sidebar open. The early head script sets `data-sidebar-open="false"` on the document when that value is closed, and `app.css` keeps the uninitialized desktop sidebar off-canvas so the next full page does not flash open. A short script before Basecoat then sets `data-initial-open="false"` and `aria-hidden="true"` on `#sidebar`. `app.js` writes the preference after a desktop toggle. The phone overlay stays closed by default and is not stored. The header toggle is the only control for this preference. The other layout is the sidebar alone; the theme switcher and the same account menu then sit in the sidebar footer, and `partials/navbar.html` is only the toggle. Basecoat does not ship an icon-only rail, a floating sidebar, or an inset sidebar, so those are not options. The choice is the `shell_layout` cookie (`header` or `sidebar`), set by `POST /ui/shell` (session CSRF, signed-in user) from Appearance. It is a display preference, not a credential. A second cookie, `content_width` (`wide` or `centered`, default `centered`), is set by `POST /ui/view` from the same page. Wide fills the column beside the sidebar. Centered caps `<main>` at 80rem, centers it, and uses 1rem of padding. That is the same measure as the users page on [shadcn-admin](https://shadcn-admin.netlify.app/users) (`max-w-7xl`): the side margin grows with the window, and the header stays full width. A third cookie, `page_size` (`10`, `25`, `50`, or `100`), is the default rows-per-page for HTML lists when the URL omits `size`. Appearance sets it with `POST /ui/page-size`; choosing a size in a list pager also refreshes it (middleware on GET `size=`). Helpers live in `app/ui/pagination.py` (`resolve_list_size`). Operational pages extend the layout and replace `{% block content %}` and `{% block breadcrumb %}`.

The sidebar has two groups. **App** is the product: Dashboard, Books, Search books, Books table, Users (`/ui/admin/users`, admin only), and Settings (`/ui/settings`). **Samples** is the page set kept as UI copy sources (a users layout, forms, tables, components, blank). Sample pages are not the product. The layout at `/ui/users` stays a copy source and is labeled Users sample in the sidebar. Help stays under Samples and opens the help note on Appearance. Move a link from Samples to App when that page starts reading or writing application data. Settings is a nav of links inside the page: Profile, Account, then Appearance. `/ui/settings` is Profile, the first group: the signed-in person edits their display name there. Username and role are shown and are not editable. `/ui/settings/profile` redirects there. Appearance (`/ui/settings/appearance`) is first for theme mode and colour palette (same `localStorage` keys as the header switchers), then shell, view, and rows per page. Shell (`shell_layout`), view (`content_width`), and rows per page (`page_size`) radios use `data-autosubmit`: a change POSTs `/ui/shell`, `/ui/view`, or `/ui/page-size` and reloads. There is no Save button. Account (`/ui/settings/account`) changes that person's password after checking the current one. Sample profile, notification, and organisation forms are not on this page.

Tables use Basecoat’s `table` inside `table-container`. Basecoat has no pagination component. Book lists share one pager under the table: the row count and the rows-per-page select on the left, and on the right “Page X of Y”, first, previous, a short run of page numbers, next, and last. The current page is an outline button. The other pages and the step buttons are ghost buttons. A gap in the run is an ellipsis. `app/ui/static/css/app.css` is the shell layout helpers, the HTMX indicator and request spinner, the books table sort caret, and the faceted-filter checkbox. `app/ui/static/js/app.js` contains shared HTMX/Basecoat integration: CSRF headers, Basecoat reinitialisation after swaps and history restoration, confirmation, toasts, URL/filter synchronisation, row selection, row-menu positioning (below), theme preferences, colour palettes, the desktop sidebar open preference, and password visibility. Split a responsibility into another directly loaded vanilla-JavaScript file when it becomes independently understandable or reusable; do not introduce a bundler only to combine small scripts.

**Row action menus.** A row's `…` menu is a Basecoat `dropdown-menu` in a cell with class `table-actions`, on both the `<th>` and every `<td>`. The header cell holds only a `visually-hidden` label. Without that class the menu breaks in two ways. `table-container` scrolls (`overflow-x: auto`, which turns vertical overflow into `auto` too), so a menu opened on the last rows is clipped inside the table. And a closed Basecoat popover is only `visibility: hidden` / `opacity: 0`: it still sits `position: absolute` below its row and makes the table taller. The table gets its own vertical scrollbar, about 15px wide. The fix has two parts:

- `app.css`: `.table-actions [data-popover] { position: fixed; }`, closed or open. A fixed box adds nothing to the table's scroll area. The cell is sticky at the right edge and rises to `z-index: 40` while its menu is open.
- `app.js`: a `MutationObserver` on `aria-hidden` sets `top` / `right` from the trigger's rect when a row menu opens, flipping above when the space below runs out. The observer runs before the browser paints, so the first frame of Basecoat's fade and slide is already in place. Scroll and resize move an open menu. A closed menu keeps its coordinates so it fades out where it was.

Do not toggle the container to `overflow: visible` while a menu is open: the scrollbar comes and goes and the columns shift. Do not hide closed menus with `display: none`: that drops Basecoat's open animation. Do not move a menu after a `setTimeout`: for one frame it is absolute again and the scrollbar flashes. Do not put the menu in the browser top layer (`popover` attribute): the browser's popover styles fight Basecoat's. Filter and toolbar menus outside a table keep Basecoat's own positioning.

To add a page: copy `templates/pages/blank.html`, add a row to `SHELL_PAGES` in `app/ui/pages_routes.py`, add a sidebar link in `partials/sidebar.html` under App or Samples with an `active` key and an icon, and set the breadcrumb block. A page for one entity puts its main action, such as Add book, in `.page-head` beside the title. A form ends in `.form-actions`: the buttons sit at the end of the row, an outline Cancel or other secondary action comes first, and the primary button is last. Basecoat dialog footers already use that order and align to the end from 40rem. Do not introduce a client-side HTML include loader.

## Product shape

| Surface | Role |
|---------|------|
| SQLite + session/CSRF + HTMX UI + protected books JSON API | Primary path — fork and grow this |
| `/items` (in-memory) | Teaching CRUD — no auth, no UI |
| `/db-items` (MongoDB) | Teaching async Mongo (Motor) — no auth, no UI |

`/items` and `/db-items` teach storage shapes. They stay thin: do not add auth, HTMX, or shared abstractions unless the point is to teach that idea. They are not a second product; they keep the thin **Item** naming on purpose.

**Removable means delete the demo from a fork**, not “leave the container off and the app still starts.” While `/db-items` ships in this tree, lifespan connects to MongoDB, Compose includes a Mongo service, and the full test suite expects a reachable Mongo. There is no feature flag to skip that connection. A fork that does not want Mongo deletes the `/db-items` routes, `app/utils/mongo.py`, the Motor/pymongo dependencies, the Compose Mongo service, and the related tests. Until then, the supported way to run the app and `pytest` is Docker Compose (`make upd` / `make test`), or a local Mongo that matches `MONGO_*` in `.env`. CI (`.github/workflows/docker-test.yml`) builds that Compose stack, waits for `/health`, runs `pytest` in the app container, and tears down — it does not publish an image.

Books is the reference domain in this repo, not a requirement of every fork. Reuse its contracts and patterns when introducing another entity: repository helpers, request validation, role gates, URL-backed list state, full-page/fragment responses, and progressive-enhancement links. Do not copy the entire Books route module mechanically. Extract or reuse focused pagination, filtering, URL-state, and rendering helpers where the behaviour is genuinely shared. Keep the URL split (`/api`, `/auth`, `/ui`), session/CSRF, Bearer tokens, roles, and the list contract (`page`, `size`, allowlisted `ordering`, `innerHTML` swaps).

## Roles

Three hierarchical roles on `users.role`:

| Role | Capabilities |
|------|----------------|
| `viewer` | Read books (UI + API GET) |
| `editor` | Create / update / delete books |
| `admin` | Editor powers + `/ui/admin/users` (list, add, edit display name and role, set a password) |

Enforcement is always on the server (`UserDep` / `EditorDep` / `AdminDep` and HTML aliases). Templates hide buttons; never trust the UI alone. A signed-in person who opens an HTML page their role does not allow gets the forbidden page, status 403. An HTMX fragment on that route gets a short alert with the same status, so the shell is not swapped into the page. An unknown HTML address gets the not-found page, status 404. `/api` keeps JSON for both statuses. A signed-out browser is sent to `/auth/login`.

The seeded demo user is an **admin** (`DEMO_USERNAME` / `DEMO_PASSWORD`).

User accounts live in `users`: `username` (sign-in name, unique, chosen at creation), optional `display_name` (the shell label; the username is used when it is empty), `role`, and `session_version`. There is no email column and no active/inactive flag. The sample page `/ui/users` does not read this table. The Users list follows the books-table contract (see HTMX patterns): search stays outside the swapped panel, and role is a repeated query parameter.

An admin adds an account, edits another person's display name and role, and sets a new password. The password form does not reveal the current password. A Show password checkbox under those fields shows what was typed in both. Saving it increments `session_version` and deletes that account's API tokens, so other browser sessions and Bearer tokens stop working. The admin's own session is updated when they set their own password, and that session stays signed in. A password is at least 8 characters and at most 72 bytes. The last admin cannot be demoted. Accounts are not deleted from this page.

A signed-in person edits their own display name on Profile. That save does not change the username or the role. On Account they change their own password by entering the current one. A Show password checkbox shows the new password and the confirmation. The current password stays hidden. That save uses the same `session_version` bump and API-token revocation as an admin password change, and this browser session stays signed in.

Startup only ensures that admin when `users` is empty. Richer demo data (sample `viewer` / `editor` accounts and books) is opt-in via `python -m app.seed` / `make seed` — idempotent (skips existing usernames). The sample catalog is about 100 well-known titles so page size and column sorting are easy to exercise. Re-running the seed inserts missing titles and refreshes the shelf category on titles it already knows. Other books are left alone.

## Code style (primary path)

Write primary-path code like the SQL and web layers:

- Thin route handlers: validate → call a helper → map to the response model.
- SQL in small modules (`app/db/…`, `app/auth/users.py`) with parameterized queries.
- Schema in `app/db/schema.sql`.
- Pydantic models are request/response schemas only, not persistence objects.
- Prefer FastAPI dependencies for auth over ad-hoc checks in every handler. Use the Annotated aliases (`UserDep`, `EditorDep`, `AdminDep`, `HtmlUserDep`, …) in signatures; see **Annotated auth dependencies**.

Reference implementations: `app/routes/books.py` for a thin JSON layer, `app/db/books.py` for parameterised persistence, and the focused patterns documented under **HTMX patterns in use** for the browser UI. The current `app/ui/books_routes.py` demonstrates the complete workflow but should not be copied wholesale into another domain.

The in-memory and Mongo routes may stay more verbose (logic in the handler, broad try/except). That style is for demos only — do not copy it into the primary path.

## URL layout

Path indicates the client. Do not serve HTML under `/api`, and do not issue API tokens from the HTML `/auth` routes.

| Prefix | Client | Auth | Response |
|--------|--------|------|----------|
| `/api/...` | Machines (curl, Swagger, services) | Bearer (session also allowed where useful) | JSON |
| `/auth/...` | Browsers | Session cookie + CSRF | HTML (forms, redirects) |
| `/ui/...` | Browsers and HTMX | Session + CSRF on mutations | HTML pages and fragments |
| `/items`, `/db-items` | Teaching demos | None | JSON |
| `/`, `/health`, `/docs` | Ops / docs | — | unchanged |

**Browser auth routes:** `GET/POST /auth/login`, `POST /auth/logout` — establish or clear a session. Logout is POST-only with CSRF (no GET logout). No token issuance here.

**API auth routes:** `POST /api/auth/token` (issue), `DELETE /api/auth/token` (revoke current Bearer), `GET /api/auth/me` (introspect, includes `role` and `display_name`).

**HTMX:** pages and partials share the `/ui/...` prefix (same router). Do not add a separate `/htmx` prefix. Use `templates/` for full pages and `templates/partials/` for fragments.

Primary mounts:

| Surface | Path |
|---------|------|
| UI list / HTMX | `/ui/books` (full page or partial via `HX-Request`) |
| Book page | `/ui/books/{id}` |
| New book page | `/ui/books/new` (editor+). Add book in the list header opens this page. |
| Edit book page | `/ui/books/{id}/edit` — full page on a visit; the table row when `HX-Request` is set |
| Advanced search | `/ui/books/search` (filters outside swap target) |
| Books table | `/ui/books/table` (set filters, row menu, page selection) |
| Users | `/ui/admin/users` (admin only). Same list contract as the books table (`page`, `size`, `ordering`, repeated `role`). Add, edit, and set a password. `/ui/users` stays a sample page. |
| Settings | `/ui/settings` is Profile (display name). `/ui/settings/account` changes their password. `/ui/settings/appearance` is theme, colour, shell, view, and rows per page (shell, view, and page size autosubmit). |
| JSON API | `/api/books` (reads: login; writes: editor+; filter query params) |
| Root | `/` → `/ui/dashboard` |

Demos remain at `/items` and `/db-items`.

### Books fields and N+1

Books include scalars (`category`, `isbn`, `page_count`, `available`) and `added_by_user_id` → `users`. List/get **LEFT JOIN** users so `added_by_username` is loaded in the same query — do not resolve the adder with a per-row `get_user_by_id` (classic N+1).

### HTMX patterns in use

See **UI architecture** for the HTML-first contract. Patterns below are what this app actually ships (Basecoat shell + `app.js`). Do not add Idiomorph, `hx-boost` shells, or OOB toasts unless they land in code and this file in the same change.

- **`HX-Request` dual response** — one list route returns the full page or `partials/books_table.html`. A history restore (`HX-History-Restore-Request`) gets the full page even though it also sends `HX-Request`.
- **Book pages** — `/ui/books/new`, `/ui/books/{id}`, and `/ui/books/{id}/edit` are whole pages. The edit URL still returns the table row when the list sends `HX-Request`. A title link keeps the list query (`page`, `size`, `ordering`, search filters, and `return_to` for the books list or search). The book and edit pages read that query the same way the list does, and Back uses `_books_list_url`. A visit with no list query still returns to `/ui/books`. Edit Cancel returns to that list; Save still opens the book page (with the list query kept so Back to the list restores filters). Delete from the edit page sends `redirect=1` and `HX-Redirect` to that list. The button sits in a Danger zone card under the form, as the header’s `.card-action`. Add book sits outside the swapped list panel: mark it `data-list-new="/ui/books/new"` so `app.js` rewrites `href` from `location.search` after HTMX history push (and sets `return_to=table` on the books table). The new-book page Cancel and create form action use that query via `_list_place`; a successful create still opens the book page with the same carry so Back restores filters.

- **Search** — `q` on title/author/ISBN with debounce + `hx-push-url`. Keep the search/filter form **outside** the HTMX swap target so inputs are not replaced (focus stays while typing).
- **Advanced filters** — `/ui/books/search`: native `<select>` elements plus debounced text update live; year inputs update on `change`/explicit Apply (avoid mid-typing requests). Active filter chips render inside the results partial. Delete keeps filter query params via `return_to`. Leave this page on native selects. Basecoat already styles a closed `.field > select`; the open list is the operating-system menu, and a custom Select (a `.select` that is not a `<select>`) does not fire HTMX `change from:select`.
- **Pagination and sort** — URL is the source of truth: `page`, `size` (`10`, `25`, `50`, `100`; when omitted, the `page_size` cookie then 10), and `ordering` (allowlisted column, prefix `-` for descending; default `title`). JSON APIs keep ordinary bounds (`ge=1`, `le=100`) and do not read the cookie. Sort links, page numbers, and the page-size control swap the list panel with `innerHTML` and `hx-push-url`. Each control keeps an `href`. The number run is `1 2 3 4 … last` near the start, `1 … current−1 current current+1 … last` in the middle, and `1 … last−3 last−2 last−1 last` near the end. Five pages or fewer show every number. Filter forms keep a hidden `ordering` so a search does not drop the sort. Unknown `ordering` values fall back to the default. Same contract on `/api/books` and `/ui/books/table`. Swaps stay `innerHTML`; do not add Idiomorph for this. The shared pager’s rows-per-page control is a Basecoat `.select` (`partials/list_pagination.html`): each option carries `data-url`, and `app.js` listens for Basecoat’s bubbling `change` (`event.detail.value`) then calls `htmx.ajax` with `push`. Do not drive that control with HTMX `change from:select`.
- **Books table** — `/ui/books/table` is the tabular pattern to copy. It keeps `page`, `size`, and `ordering`. Category is a repeated query parameter (`category=fiction&category=mystery`): a book matches when its category is any of those values. Availability is the same kind of set (`available=1` and `available=0`); selecting both means no availability filter. Different filters apply together, and that filtering happens in SQL before `LIMIT`/`OFFSET`. Clear drops one filter. Reset drops the sets and keeps the search text. The search box stays outside `#books-table-panel`. Row actions sit in a menu. Checkboxes select rows on the current page only; Delete posts those ids. Column visibility is not part of this pattern. `/api/books` accepts the same repeated `category` parameter. The original `/ui/books` list is unchanged. Users (`/ui/admin/users`) uses the same contract: `ordering` is `display_name`, `username`, `role`, or `created` (default `username`), and `role` is the one repeated facet. Selecting every role means no role filter. Search stays outside `#staff-panel`. There is no row selection and no users JSON API.
- **Faceted filter menu** — Category and Availability on the books table, and Role on Users, share one menu. Copy `facet_menu` in `partials/books_table_panel.html` and `partials/user_panel.html`. The trigger is an outline button (`.filter-trigger`, `data-icon="inline-start"`) with a circled plus, the facet name, and one `badge` (`data-variant="secondary"`) per selected value. Each choice is an `<a role="menuitemcheckbox">` with an `href`, `hx-get`, `hx-swap="innerHTML"`, and `hx-push-url="true"`. The row is a `[data-indicator]` check, the label, then `.filter-count`. The menu has no search field. When any value is selected, a separator and “Clear filters” drop that one facet. Reset is a ghost button beside the menus, `data-icon="inline-end"`, with an X after the word; it drops every facet and keeps the search text. A filter is a set of choices, so the box is visible before anything is selected. `app.css` draws Basecoat’s checkbox on `.filter-menu [data-indicator]` only: a 1rem box (1px `--color-input` border, 4px radius), and the check plus `--color-primary` fill when `aria-checked="true"`. Row-action menus and the account menu keep Basecoat’s menu mark, hidden until checked and placed at the end of the row. The role `<select>` on add-user, edit-user, and book forms stays native for the same reason Search books does. The pager rows-per-page control is a Basecoat `.select` (see **Pagination and sort**).
- **Indicator** — shared `#…-indicator` via `hx-indicator`. CSS-only; HTMX toggles `.htmx-request`. Idle `.htmx-indicator` uses `display: none` in `app.css` so it does not reserve vertical space (HTMX’s default `visibility: hidden` still would). Keep the indicator outside the swap target. Prefer Basecoat’s Lucide `loader-circle` spinner (`partials/request_spinner.html`, `.animate-spin` in `app.css`) beside the search field label (`.field-label-with-spinner`) or the page title (`.page-title-with-spinner`) so list requests do not jump the layout. Do not put an in-flow “Loading” paragraph above the controls.
- **Progressive enhancement** — HTMX-enhanced navigation keeps a real `href` pointing to the same URL as `hx-get`. Forms keep meaningful `action` and `method` attributes and return usable full-page responses on ordinary submission where practical. Use actual links for navigation and buttons for actions. A feature may require JavaScript when its value is inherently client-side, but HTMX must not become the only way to reach an otherwise ordinary page.
- **Confirm dialog** — Basecoat `<dialog>` plus a few lines in `app/ui/static/js/app.js`. Delete buttons use `hx-trigger="confirmed-delete"`. The dialog stays closed to HTMX until the person types `DELETE`, which enables the button. Backdrop clicks and Cancel close it from `app.js` (no inline `onclick`). There is no `window.confirm`.
- **Toasts** — Basecoat toaster (`<ol id="toaster" class="toaster" role="list">`). Call `toaster.toast({ category, title?, description?, … })` with the [Basecoat toast config](https://basecoatui.com/components/toast/). A swap can send `HX-Trigger: {"showToast": {"description": "…", "category": "success"}}` (table save and delete). A full-page save or a delete that leaves the edit page stores the same keys in the session; the next page renders `#pending-toast` data attributes and `app.js` calls `toaster.toast` after Basecoat has initialized. Prefer `description` + `category` (`success` / `error` / `info` / `warning` / `loading`, or `null` for no icon). Do not pass user input with `html: true`.
- **Session expiry under HTMX** — see **HTMX 4** above. Do not “fix” this with a login fragment inside a panel.
- **Polling / heartbeats (future)** — this app does not poll to keep a session alive. If a fork adds `hx-trigger="every …"` (or similar) for live updates, treat that traffic as background: it must not silently extend an idle session forever, and an expired session must still use `HX-Redirect` (or a full-page lock screen), never a login form swapped into a small target. Prefer short-lived tokens or an explicit “still here?” flow over a keepalive that defeats timeout.

## Production HTTP boundary

The application owns authentication and response semantics. A reverse proxy may own TLS termination, some security headers, and compression. Who owns each concern must stay explicit in the deploy notes for that environment. This section is a checklist for a shared or production deploy. It is **not** a claim that every item is wired in this repository today.

### Required for a shared deploy

- Authenticated `/ui` and `/auth` responses must not be stored in shared caches. Prefer `Cache-Control: private, no-store`.
- If a full-page or fragment route is ever cacheable, its response must vary on every request header that changes the representation. For the current HTMX 4 patterns that includes `HX-Request` and `HX-History-Restore-Request`.
- Production session cookies must be `Secure`, `HttpOnly`, and use an appropriate `SameSite` policy.
- Production startup must reject the default `SECRET_KEY` and the documented demo credentials.
- Apply HSTS, `X-Content-Type-Options`, an appropriate `Referrer-Policy`, framing restrictions, and a Content Security Policy either in FastAPI or at the reverse proxy — one documented place, not conflicting layers.
- Avoid inline event handlers. Inline bootstrap scripts retained to prevent a theme flash need an explicit CSP nonce or hash.
- Static assets need a cache-invalidation strategy before they receive long-lived cache headers. Use versioned URLs or content-hashed filenames.
- Compression may be handled by FastAPI or the reverse proxy, but do it in one documented layer rather than both.

### Status in this repository

| Concern | Today |
|---------|--------|
| Session cookie `HttpOnly` / `SameSite=lax` | Set by Starlette `SessionMiddleware` |
| Session cookie `Secure` (`https_only`) | Always `False` in `app/main.py` — not production-ready |
| Reject default `SECRET_KEY` / demo passwords when `ENVIRONMENT=production` | Not implemented (README only warns) |
| `Cache-Control: private, no-store` on authenticated HTML | Not set |
| `Vary` on HTMX request headers for dual full-page / fragment routes | Not set (acceptable while those responses stay uncacheable) |
| HSTS, CSP, `Referrer-Policy`, framing, `X-Content-Type-Options` | Not set in the app; leave to a reverse proxy until this file says otherwise |
| Inline `onclick` handlers | Present on shell controls and some sample pages; confirm-dialog backdrop close lives in `app.js` |
| Theme flash bootstrap in `partials/head_assets.html` | Inline `<script>` without a CSP nonce/hash |
| Sidebar collapse bootstrap in `partials/scripts.html` | Inline `<script>` without a CSP nonce/hash |
| Versioned or content-hashed static URLs | Not implemented |
| Compression | Not configured here; prefer the reverse proxy |

When any row above is implemented in code, update this table in the same change. Prefer small slices: production `Secure` cookies and rejecting unsafe defaults first; CSP and removing inline handlers together; long-lived static caching only after URL versioning exists.

## Authentication

Teaching overview (cookies, CSRF, Bearer): [`auth.md`](auth.md).

One user store; two client mechanisms:

1. **Browsers / HTMX** — signed session cookie. Mutating HTML/HTMX requests require CSRF (`require_user_html`, `verify_csrf`). `LoginRequired` uses `303` for full pages and `HX-Redirect` for HTMX (see **HTMX 4**).
2. **Machine clients** — opaque Bearer token from `POST /api/auth/token` (username/password). Store tokens in SQLite so revocation is deleting a row. Do not default to JWT unless this document is updated to say so.
3. **Protected JSON routes** — inject `UserDep` (or `EditorDep` / `AdminDep`). Under the hood, `require_user` accepts a valid session **or** a valid Bearer token. If the client uses the **session cookie** on a mutating method (`POST`/`PUT`/`PATCH`/`DELETE`), CSRF is required (`X-CSRF-Token` header or form field). **Bearer requests skip CSRF.**
4. **Same-origin JS calling `/api`** — either send the session cookie with `credentials: "include"` **and** `X-CSRF-Token` (from the page meta tag), or use a Bearer token. Prefer Bearer for non-HTML clients; session+CSRF is fine for page scripts.
5. **Swagger `/docs`** — use HTTP Bearer for `/api` routes. Cookie login is for the UI, not the main docs Authorize flow.

In-memory and Mongo demos remain unauthenticated unless that changes deliberately.

Implemented: session + CSRF for the UI and for session-authenticated `/api` writes; `POST/DELETE /api/auth/token` + opaque tokens in `api_tokens`; `require_user` accepts Bearer or session; Swagger shows HTTP Bearer via `HTTPBearer` on API deps.

### Return URLs after POST (open redirects)

Some forms carry a “where next” value so the browser returns to the same list or page after a save (filters, pagination, shell controls). Never put that value straight into `RedirectResponse` without a server check (CWE-601).

| Pattern | Where | Rule |
|---------|--------|------|
| Token → server builds URL | Books (`return_to=list\|search\|table`, list query via `_list_place`) | Client does not supply the redirect path |
| Allowlisted list query | A second list with one URL (`app/ui/list_return.py`) | Edit and detail links append only the list’s allowlisted keys; Cancel and save rebuild the list URL from those keys |
| Path allowlist | Staff (`_staff_return`) | Only `/ui/admin/users` or that path with a query |
| Relative path only | Shell / view (`safe_shell_next` → `safe_relative_path` in `app/ui/redirects.py`) | Leading `/`, no scheme/host; strip `\`; else fallback |

Books keep `_list_place`: it validates page, size, and ordering, and it maps `return_to` to a destination the server chooses. `list_return.py` is the copy source for a list that has one path and a known set of query keys. Book detail, edit, and delete links append the carry with `with_query`. Prefer the token or allowlisted-query pattern for new list flows. Do not use `history.back()`, a session “last list”, or a free-form `return_to` path for catalog lists. CodeQL may still flag helpers; dismiss with a note pointing at this section when the check is already in place.

## Logging

Stdlib `logging` to **stdout** (Docker/12-factor). No log files, Loguru, or structlog.

| Setting | Role |
|---------|------|
| `LOG_LEVEL` | `DEBUG` / `INFO` / `WARNING` / `ERROR` / `CRITICAL`. Default `INFO`. How chatty the app is. |
| `ENVIRONMENT` | `production` → one JSON object per line (for a log shipper). Anything else → human-readable text. |
| `DEBUG` | When true, dump masked settings at startup (`log_config_values`). Independent of `LOG_LEVEL`. |

Configure once in `app/core/logging.py` (`setup_logging` from the lifespan). Use `logging.getLogger(__name__)` in modules. `LOG_LEVEL` applies to the `app` logger (and uvicorn). The root logger stays at INFO so third-party DEBUG does not flood stdout. `pymongo` / `motor` / `httpx` / `httpcore` / `urllib3` are pinned to WARNING (PyMongo otherwise logs a topology heartbeat every ~10s at DEBUG). Uvicorn access logs stay at INFO even if `LOG_LEVEL` is higher.

Do not log passwords, session cookies, Bearer tokens, or CSRF secrets. Examples: failed HTML login and failed `POST /api/auth/token` log `username=` only.

## Schema / local SQLite

`CREATE TABLE IF NOT EXISTS` does not migrate existing databases. Startup runs a small additive migrate for new `books` columns when missing; for larger shape changes, delete local `data/*.db` (and test DBs) and restart. Prefer recreate / tiny ALTER helpers over Alembic.

## Non-negotiables

- **Async-first** on the request path (async handlers, aiosqlite, Motor). Avoid new sync I/O in handlers. Sync `bcrypt` is an accepted exception; do not add more blocking work without noting it here.
- **No ORM** (no SQLAlchemy, SQLModel, Tortoise, etc.). SQL strings + parameters.
- **Removable demos** — `/items`, `/db-items`, and their storage helpers must stay deletable from a fork without rewriting the primary path; do not entangle them into books, session auth, or the admin shell. Removable is not the same as runtime-optional.
- **Document new patterns here** in the same change that introduces them.

## Patterns in use (primary path)

- Lifespan for connect / schema / seed / shutdown (not deprecated `@on_event`).
- Process-wide SQLite connection via `app/db/connection.py` (simple single-process setup; not a pool).
- Repository-style helpers return dicts (or simple structures); routes map to Pydantic.
- Separate dependencies for JSON vs HTML auth: Annotated aliases `UserDep` / `EditorDep` / `AdminDep` vs `HtmlUserDep` / `HtmlEditorDep` / `HtmlAdminDep` (session + `LoginRequired` / `ForbiddenPage`). Underlying callables remain in `app/auth/deps.py` for router `dependencies=[Depends(…)]` and tests.
- Opaque API tokens hashed (SHA-256) in `api_tokens`; plaintext returned once from `POST /api/auth/token`.
- Settings via Pydantic Settings (`app/core/config.py`).
- Stdlib logging to stdout (`app/core/logging.py`); `LOG_LEVEL` env; JSON when `ENVIRONMENT=production`.
- Shared identity helpers in `app/auth/` (passwords, users, tokens, deps). HTTP routes live in `app/routes/` (JSON) and `app/ui/` (HTML).
- **uv** for Python deps: `pyproject.toml` + committed `uv.lock`; Docker installs with `uv sync --frozen`. Do not reintroduce `requirements.txt` as a second source of truth. Target CPython **3.14** (`.python-version`, `requires-python`).
- FastAPI CLI entrypoint: `[tool.fastapi] entrypoint = "app.main:app"` in `pyproject.toml`.

## Out of scope

Unless this document is updated first:

- ORMs and sync DB drivers for the primary path
- SPA frameworks, SPA routers, or a frontend build step for the application shell (vanilla JS + HTMX + the Basecoat admin shell)
- Alpine.js / React / Vue / Svelte (or similar) for ordinary UI; a bounded framework island only under **Client-side boundary**, with this doc updated in the same change
- HTMX out-of-band (`hx-swap-oob`) swaps, client-side i18n libraries
- OAuth2 / OIDC providers
- JWT as the default API token
- Django-style generic admin
- Loguru / structlog, log files inside the container, or a bundled log shipper
