/**
 * Shared vanilla island for the HTMX + Basecoat shell.
 *
 * Sections below (natural split points later):
 * - Confirm dialog
 * - Toasts / flash / Basecoat init helpers
 * - Show password
 * - CSRF on HTMX requests
 * - List URL sync, staff return, page-size
 * - Table facets and row selection
 * - Row-menu positioning
 * - HTMX settle / history (Basecoat deferMutations + reinit)
 * - Autosubmit preference radios
 * - Theme bridge and colour palette
 * - Desktop sidebar open preference
 * - Pending toast after full-page redirect
 */
(function () {
  "use strict";

  /* --- Confirm dialog (type DELETE, then fire confirmed-delete) --- */

  var pendingConfirmEl = null;

  function confirmDialog() {
    return document.getElementById("confirm-dialog");
  }

  function confirmMessageEl() {
    return document.getElementById("confirm-dialog-message");
  }

  function confirmPhraseEl() {
    return document.getElementById("confirm-dialog-phrase");
  }

  function confirmOkEl() {
    return document.getElementById("confirm-dialog-ok");
  }

  function syncConfirmPhrase() {
    var phrase = confirmPhraseEl();
    var ok = confirmOkEl();
    if (!phrase || !ok) {
      return;
    }
    ok.disabled = phrase.value !== "DELETE";
  }

  function openConfirm(el) {
    var dialog = confirmDialog();
    var messageEl = confirmMessageEl();
    var phrase = confirmPhraseEl();
    if (!dialog || !messageEl || typeof dialog.showModal !== "function") {
      return false;
    }
    pendingConfirmEl = el;
    messageEl.textContent = el.getAttribute("data-confirm") || "Are you sure?";
    if (phrase) {
      phrase.value = "";
    }
    syncConfirmPhrase();
    dialog.showModal();
    if (phrase) {
      phrase.focus();
    }
    return true;
  }

  function closeConfirm() {
    var dialog = confirmDialog();
    pendingConfirmEl = null;
    if (dialog && dialog.open) {
      dialog.close();
    }
  }

  /* --- Shared helpers: Basecoat toasts and initAll --- */

  function toastCategory(value) {
    if (value === null) {
      return null;
    }
    if (value === "ok" || value === "success") {
      return "success";
    }
    if (value === "error" || value === "info" || value === "warning" || value === "loading") {
      return value;
    }
    return "success";
  }

  function toastConfig(detail) {
    var source = detail || {};
    if (typeof source === "string") {
      source = { description: source };
    }
    var description =
      source.description != null ? source.description : source.message;
    var title = source.title;
    var category = Object.prototype.hasOwnProperty.call(source, "category")
      ? toastCategory(source.category)
      : toastCategory(source.level != null ? source.level : "success");
    var config = { category: category };
    if (title) {
      config.title = title;
    }
    if (description) {
      config.description = description;
    }
    if (source.duration != null) {
      config.duration = source.duration;
    }
    if (source.action) {
      config.action = source.action;
    }
    if (source.cancel) {
      config.cancel = source.cancel;
    }
    if (source.closeButton != null) {
      config.closeButton = source.closeButton;
    }
    if (source.icon) {
      config.icon = source.icon;
    }
    if (source.html != null) {
      config.html = source.html;
    }
    return config;
  }

  function showToast(detail) {
    var region = document.getElementById("toaster");
    var config = toastConfig(detail);
    if (
      !region ||
      typeof region.toast !== "function" ||
      (!config.description && !config.title)
    ) {
      return;
    }
    region.toast(config);
  }

  function storedSidebarOpen() {
    try {
      return localStorage.getItem("sidebarOpen") !== "false";
    } catch (_) {
      return true;
    }
  }

  function applySidebarPreference() {
    var sidebar = document.getElementById("sidebar");
    if (!sidebar) {
      return;
    }
    if (storedSidebarOpen()) {
      sidebar.removeAttribute("data-initial-open");
      document.documentElement.removeAttribute("data-sidebar-open");
    } else {
      sidebar.setAttribute("data-initial-open", "false");
      document.documentElement.setAttribute("data-sidebar-open", "false");
    }
  }

  function persistDesktopSidebar() {
    var sidebar = document.getElementById("sidebar");
    if (!sidebar || window.matchMedia("(width < 768px)").matches) {
      return;
    }
    try {
      localStorage.setItem(
        "sidebarOpen",
        sidebar.getAttribute("aria-hidden") === "true" ? "false" : "true"
      );
    } catch (_) {}
    applySidebarPreference();
  }

  function initBasecoat(force) {
    if (window.basecoat && typeof window.basecoat.initAll === "function") {
      window.basecoat.initAll(force ? { force: true } : undefined);
    }
  }

  /* --- Flash dismiss; open confirm on .js-confirm-delete --- */

  document.body.addEventListener("click", function (event) {
    var dismiss = event.target.closest(".flash-dismiss");
    if (dismiss) {
      var flash = dismiss.closest(".flash, .alert");
      if (flash) {
        flash.remove();
      }
      return;
    }

    var deleteBtn = event.target.closest(".js-confirm-delete");
    if (deleteBtn) {
      event.preventDefault();
      event.stopPropagation();
      if (!openConfirm(deleteBtn)) {
        var message = deleteBtn.getAttribute("data-confirm") || "Are you sure?";
        if (window.confirm(message)) {
          htmx.trigger(deleteBtn, "confirmed-delete");
        }
      }
    }
  }, true);

  /* --- Confirm dialog: Cancel, Delete, backdrop, phrase input --- */

  document.body.addEventListener("click", function (event) {
    if (event.target.closest("[data-confirm-cancel]")) {
      closeConfirm();
      return;
    }
    if (event.target.closest("[data-confirm-ok]")) {
      var ok = confirmOkEl();
      if (ok && ok.disabled) {
        return;
      }
      var el = pendingConfirmEl;
      closeConfirm();
      if (el && window.htmx) {
        htmx.trigger(el, "confirmed-delete");
      }
    }
  });

  var confirmRoot = confirmDialog();
  if (confirmRoot) {
    // Match Basecoat dialogs: only close when the press started on the backdrop.
    confirmRoot.addEventListener("pointerdown", function (event) {
      confirmRoot.dataset.backdropPress =
        event.target === confirmRoot ? "true" : "false";
    });
    confirmRoot.addEventListener("click", function (event) {
      if (
        event.target === confirmRoot &&
        confirmRoot.dataset.backdropPress === "true"
      ) {
        closeConfirm();
      }
    });
  }

  var confirmPhrase = confirmPhraseEl();
  if (confirmPhrase) {
    confirmPhrase.addEventListener("input", syncConfirmPhrase);
    confirmPhrase.addEventListener("keydown", function (event) {
      if (event.key !== "Enter") {
        return;
      }
      var ok = confirmOkEl();
      if (ok && !ok.disabled) {
        ok.click();
      }
    });
  }

  /* --- Show password (checkbox toggles linked inputs) --- */

  document.addEventListener("change", function (event) {
    var box = event.target;
    if (!box || !box.matches || !box.matches("[data-show-password-toggle]")) {
      return;
    }
    var type = box.checked ? "text" : "password";
    document.querySelectorAll("[data-show-password]").forEach(function (input) {
      if (input.getAttribute("data-show-password") === box.id) {
        input.type = type;
      }
    });
  });

  /* --- Toast from HX-Trigger: showToast (Basecoat toast config) --- */

  document.body.addEventListener("showToast", function (event) {
    showToast(event.detail || {});
  });

  /* --- CSRF: copy meta csrf-token onto HTMX mutating requests --- */

  document.body.addEventListener("htmx:config:request", function (event) {
    var meta = document.querySelector('meta[name="csrf-token"]');
    var ctx = event.detail && event.detail.ctx;
    var headers = ctx && ctx.request && ctx.request.headers;
    if (!meta || !headers) {
      return;
    }
    var token = meta.getAttribute("content");
    if (token && !headers["X-CSRF-Token"]) {
      headers["X-CSRF-Token"] = token;
    }
  });

  /* --- List URL sync, staff return link, rows-per-page --- */

  function syncStaffReturn() {
    var link = document.querySelector("[data-staff-return]");
    if (!link) {
      return;
    }
    var back = window.location.pathname + window.location.search;
    link.setAttribute("href", "/ui/admin/users/new?return_to=" + encodeURIComponent(back));
  }

  // "Add book" lives outside the HTMX list panel, so its href goes stale after
  // pagination/sort/filter swaps. Rebuild from the current list URL.
  function syncListNewLinks() {
    document.querySelectorAll("a[data-list-new]").forEach(function (link) {
      var base = link.getAttribute("data-list-new");
      if (!base) {
        return;
      }
      var params = new URLSearchParams(window.location.search);
      var path = window.location.pathname.replace(/\/+$/, "");
      // List URLs omit return_to; table (and search) need it so Cancel lands right.
      if (path.indexOf("/table") !== -1) {
        params.set("return_to", "table");
      } else if (path.indexOf("/search") !== -1) {
        params.set("return_to", "search");
      }
      var qs = params.toString();
      link.setAttribute("href", qs ? base + "?" + qs : base);
    });
  }

  function syncListFiltersFromUrl() {
    var params = new URLSearchParams(window.location.search);
    document.querySelectorAll("form[data-list-filters] input[type='hidden']").forEach(function (input) {
      var name = input.getAttribute("name");
      if (!name || name === "page" || name === "csrf_token" || input.hasAttribute("data-table-facet") || !params.has(name)) {
        return;
      }
      input.value = params.get(name);
    });
  }

  document.body.addEventListener("change", function (event) {
    var el = event.target;
    if (!el || !el.matches || !el.matches(".select[data-list-page-size]")) {
      return;
    }
    var value =
      event.detail && event.detail.value != null
        ? String(event.detail.value)
        : "";
    var opt = value
      ? el.querySelector('[role="option"][data-value="' + value.replace(/"/g, "") + '"]')
      : null;
    var url = opt && opt.getAttribute("data-url");
    if (!url || !window.htmx) {
      return;
    }
    document.querySelectorAll("form[data-list-filters] input[type='hidden'][name='size']").forEach(function (input) {
      input.value = value;
    });
    htmx.ajax("GET", url, {
      source: el,
      target: el.getAttribute("data-panel-target"),
      swap: "innerHTML",
      push: url,
    });
  });

  /* --- Table facets (hidden inputs from URL) and row selection bar --- */

  function syncTableFacetsFromUrl() {
    var form = document.querySelector("form[data-table-filters]");
    if (!form) {
      return;
    }
    var params = new URLSearchParams(window.location.search);
    form.querySelectorAll("[data-table-facet]").forEach(function (input) {
      input.remove();
    });
    ["category", "available", "role"].forEach(function (name) {
      params.getAll(name).forEach(function (value) {
        var input = document.createElement("input");
        input.type = "hidden";
        input.name = name;
        input.value = value;
        input.setAttribute("data-table-facet", "");
        form.appendChild(input);
      });
    });
  }

  function syncTableSelection() {
    var form = document.getElementById("books-table-select");
    if (!form) {
      return;
    }
    var rows = form.querySelectorAll("[data-select-row]");
    var checked = form.querySelectorAll("[data-select-row]:checked");
    var all = form.querySelector("[data-select-page]");
    var bar = form.querySelector("[data-table-selection]");
    var countEl = form.querySelector("[data-selection-count]");
    var remove = form.querySelector("[data-selection-delete]");
    var count = checked.length;
    if (bar) {
      bar.hidden = count === 0;
    }
    if (countEl) {
      countEl.textContent = String(count);
    }
    if (all) {
      all.checked = rows.length > 0 && count === rows.length;
      all.indeterminate = count > 0 && count < rows.length;
    }
    if (remove) {
      remove.disabled = count === 0;
      var noun = count === 1 ? "book" : "books";
      remove.setAttribute(
        "data-confirm",
        "Delete " + count + " selected " + noun + "? This cannot be undone."
      );
    }
  }

  document.body.addEventListener("change", function (event) {
    var el = event.target;
    if (!el || !el.closest || !el.closest("#books-table-select")) {
      return;
    }
    if (el.matches("[data-select-page]")) {
      var form = document.getElementById("books-table-select");
      form.querySelectorAll("[data-select-row]").forEach(function (box) {
        box.checked = el.checked;
      });
    }
    if (el.matches("[data-select-row], [data-select-page]")) {
      syncTableSelection();
    }
  });

  document.body.addEventListener("click", function (event) {
    var clear = event.target.closest("[data-selection-clear]");
    if (!clear) {
      return;
    }
    var form = document.getElementById("books-table-select");
    if (!form) {
      return;
    }
    form.querySelectorAll("[data-select-row], [data-select-page]").forEach(function (box) {
      box.checked = false;
      box.indeterminate = false;
    });
    syncTableSelection();
  });

  /* --- Row-menu positioning: keep open actions menus in the viewport --- */

  function placeRowMenu(pop) {
    var menu = pop.parentElement;
    var trigger = menu && menu.querySelector(":scope > button");
    if (!trigger) {
      return;
    }
    var rect = trigger.getBoundingClientRect();
    var margin = 4;
    pop.style.margin = "0";
    pop.style.inset = "auto";
    pop.style.minWidth = "max-content";
    pop.style.zIndex = "50";
    var top = rect.bottom + margin;
    var height = pop.offsetHeight;
    if (top + height > window.innerHeight && rect.top - margin - height > 0) {
      top = rect.top - margin - height;
    }
    pop.style.top = Math.round(top) + "px";
    pop.style.left = "auto";
    pop.style.right = Math.max(8, Math.round(window.innerWidth - rect.right)) + "px";
  }

  function syncRowMenus() {
    document.querySelectorAll('.table-actions [data-popover][aria-hidden="false"]').forEach(placeRowMenu);
  }

  // Place a menu in the same task that opens it, before the first frame of
  // Basecoat's fade. A closed menu keeps its place so it fades out there.
  new MutationObserver(function (records) {
    records.forEach(function (record) {
      var pop = record.target;
      if (pop.matches('.table-actions [data-popover][aria-hidden="false"]')) {
        placeRowMenu(pop);
      }
    });
  }).observe(document.body, { subtree: true, attributes: true, attributeFilter: ["aria-hidden"] });

  document.addEventListener("scroll", syncRowMenus, true);
  window.addEventListener("resize", syncRowMenus);

  /* --- After HTMX: reinit Basecoat; resync list/table URL state --- */

  // HTMX snapshots elements that keep their id, initializes Basecoat on the
  // new copy, then restores attributes from the snapshot. That restore would
  // delete Basecoat's init markers and the settle pass would bind each menu
  // again, so the next click opens and immediately closes it.
  if (window.htmx && Array.isArray(window.htmx.config.morphIgnore)) {
    [
      "data-basecoat-component",
      "data-accordion-initialized",
      "data-carousel-initialized",
      "data-code-block-initialized",
      "data-command-initialized",
      "data-combobox-initialized",
      "data-context-menu-initialized",
      "data-drawer-initialized",
      "data-dropdown-menu-initialized",
      "data-input-otp-initialized",
      "data-menubar-initialized",
      "data-navigation-menu-initialized",
      "data-popover-initialized",
      "data-range-initialized",
      "data-resizable-initialized",
      "data-select-initialized",
      "data-sidebar-initialized",
      "data-tabs-initialized",
      "data-toaster-initialized",
      "data-toast-initialized",
    ].forEach(function (name) {
      if (window.htmx.config.morphIgnore.indexOf(name) === -1) {
        window.htmx.config.morphIgnore.push(name);
      }
    });
  }

  // Hold Basecoat's MutationObserver during HTMX DOM work, then release and
  // run initAll. Matches basecoat.deferMutations() from 1.4.0.
  var basecoatMutationReleases = [];

  function holdBasecoatMutations() {
    if (window.basecoat && typeof window.basecoat.deferMutations === "function") {
      basecoatMutationReleases.push(window.basecoat.deferMutations());
    }
  }

  function releaseBasecoatMutations() {
    var release = basecoatMutationReleases.pop();
    if (typeof release === "function") {
      release();
    }
  }

  document.addEventListener("htmx:after:history:push", function () {
    syncListFiltersFromUrl();
    syncTableFacetsFromUrl();
    syncStaffReturn();
    syncListNewLinks();
  });
  document.body.addEventListener("htmx:before:swap", holdBasecoatMutations);
  document.body.addEventListener("htmx:after:settle", function () {
    releaseBasecoatMutations();
    initBasecoat(false);
    syncTableSelection();
    syncTableFacetsFromUrl();
    syncListNewLinks();
  });
  document.body.addEventListener("htmx:before:history:update", holdBasecoatMutations);
  document.body.addEventListener("htmx:after:history:update", function () {
    releaseBasecoatMutations();
    applySidebarPreference();
    initBasecoat(true);
  });
  syncListFiltersFromUrl();
  syncTableFacetsFromUrl();
  syncStaffReturn();
  syncListNewLinks();

  /* --- Autosubmit preference radios (Appearance shell / view) --- */

  document.body.addEventListener("change", function (event) {
    var input = event.target;
    if (!input || input.type !== "radio") {
      return;
    }
    var form = input.form;
    if (!form || !form.hasAttribute("data-autosubmit")) {
      return;
    }
    if (typeof form.requestSubmit === "function") {
      form.requestSubmit();
    } else {
      form.submit();
    }
  });

  /* --- Theme bridge (Basecoat → document) and colour palette menu --- */

  function isDarkTheme() {
    return document.documentElement.classList.contains("dark");
  }

  function syncThemeSwitches() {
    var dark = isDarkTheme();
    document.querySelectorAll("[data-theme-switch]").forEach(function (el) {
      el.checked = dark;
    });
  }

  document.addEventListener("basecoat:themechange", function () {
    syncThemeSwitches();
    document.documentElement.dispatchEvent(new CustomEvent("themechange"));
  });

  document.body.addEventListener("change", function (event) {
    var input = event.target;
    if (!input || !input.hasAttribute("data-theme-switch")) {
      return;
    }
    var wantDark = Boolean(input.checked);
    if (wantDark === isDarkTheme()) {
      return;
    }
    if (window.basecoat && window.basecoat.theme && typeof window.basecoat.theme.toggle === "function") {
      window.basecoat.theme.toggle();
    } else {
      syncThemeSwitches();
    }
  });

  syncThemeSwitches();

  var colorThemes = [
    "default",
    "graphite",
    "nature",
    "mocha-mousse",
    "perpetuity",
  ];
  var colorLabels = {
    default: "Default",
    graphite: "Graphite",
    nature: "Nature",
    "mocha-mousse": "Mocha Mousse",
    perpetuity: "Perpetuity",
  };

  function currentColorTheme() {
    return document.documentElement.getAttribute("data-color") || "default";
  }

  function applyColorTheme(next) {
    if (colorThemes.indexOf(next) === -1) {
      return;
    }
    if (next === "default") {
      document.documentElement.removeAttribute("data-color");
    } else {
      document.documentElement.setAttribute("data-color", next);
    }
    try {
      localStorage.setItem("colorTheme", next);
    } catch (_) {}
    syncColorControls();
    document.documentElement.dispatchEvent(new CustomEvent("themechange"));
  }

  function syncColorMenu() {
    var current = currentColorTheme();
    document.querySelectorAll("[data-color-value]").forEach(function (item) {
      item.setAttribute(
        "aria-checked",
        item.getAttribute("data-color-value") === current ? "true" : "false"
      );
    });
  }

  function syncAppearanceColorSelect() {
    var root = document.querySelector("[data-appearance-color]");
    if (!root) {
      return;
    }
    var current = currentColorTheme();
    var label = root.querySelector("[data-appearance-color-label]");
    var hidden = root.querySelector("[data-appearance-color-value]");
    if (label) {
      label.textContent = colorLabels[current] || colorLabels.default;
    }
    if (hidden) {
      hidden.value = current;
    }
    root.querySelectorAll('[role="option"]').forEach(function (opt) {
      opt.setAttribute(
        "aria-selected",
        opt.getAttribute("data-value") === current ? "true" : "false"
      );
    });
  }

  function syncColorControls() {
    syncColorMenu();
    syncAppearanceColorSelect();
  }

  document.addEventListener("click", function (event) {
    var item = event.target.closest("[data-color-value]");
    if (!item) {
      return;
    }
    applyColorTheme(item.getAttribute("data-color-value"));
  });

  document.body.addEventListener("change", function (event) {
    var el = event.target;
    if (!el || !el.matches || !el.matches(".select[data-appearance-color]")) {
      return;
    }
    var value =
      event.detail && event.detail.value != null
        ? String(event.detail.value)
        : "";
    applyColorTheme(value || "default");
  });

  syncColorControls();

  /* --- Desktop sidebar open preference (header toggle) --- */

  document.addEventListener("click", function (event) {
    var button = event.target.closest('button[aria-controls="sidebar"]');
    if (!button) {
      return;
    }
    persistDesktopSidebar();
  });

  /* --- Pending toast after a full-page redirect (server left #pending-toast) --- */

  function showPendingToast() {
    var pendingToast = document.getElementById("pending-toast");
    var region = document.getElementById("toaster");
    if (!pendingToast || !region) {
      return true;
    }
    if (typeof region.toast !== "function") {
      initBasecoat(false);
    }
    if (typeof region.toast !== "function") {
      return false;
    }
    showToast({
      title: pendingToast.getAttribute("data-title") || undefined,
      description:
        pendingToast.getAttribute("data-description") ||
        pendingToast.getAttribute("data-message") ||
        undefined,
      category:
        pendingToast.getAttribute("data-category") ||
        pendingToast.getAttribute("data-level") ||
        "success",
    });
    pendingToast.remove();
    return true;
  }

  function watchPendingToast(attempt) {
    if (showPendingToast() || attempt > 20) {
      return;
    }
    setTimeout(function () {
      watchPendingToast(attempt + 1);
    }, 50);
  }

  // Basecoat attaches toaster.toast on DOMContentLoaded, after this script.
  window.addEventListener("load", function () {
    watchPendingToast(0);
  });
  if (document.readyState === "complete") {
    watchPendingToast(0);
  }
})();
