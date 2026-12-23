"""Light and dark Quarto styles, shared collection entries, and portal controls."""

from __future__ import annotations

import html
from collections.abc import Mapping

from kb.schemas import Collection

_IMPORTANCE_HEX_POLYGONS: tuple[tuple[str, str], ...] = (
    (
        "8,1.5 14.5,5.25 14.5,12.75 8,16.5 1.5,12.75 1.5,5.25",
        "8,1.5 8,16.5 1.5,12.75 1.5,5.25",
    ),
    (
        "21,1.5 27.5,5.25 27.5,12.75 21,16.5 14.5,12.75 14.5,5.25",
        "21,1.5 21,16.5 14.5,12.75 14.5,5.25",
    ),
    (
        "34,1.5 40.5,5.25 40.5,12.75 34,16.5 27.5,12.75 27.5,5.25",
        "34,1.5 34,16.5 27.5,12.75 27.5,5.25",
    ),
)


def render_importance_hexes_svg(importance: int | None) -> str:
    """Render a 1-6 importance rating as 3 adjacent hexes filled in half-hex steps."""
    if importance is None or isinstance(importance, bool) or not (1 <= importance <= 6):
        return ""
    fills: list[str] = []
    outlines: list[str] = []
    for idx, (full_pts, half_pts) in enumerate(_IMPORTANCE_HEX_POLYGONS):
        rem = importance - idx * 2
        if rem >= 2:
            fills.append(f'<polygon points="{full_pts}" fill="#e95420"/>')
        elif rem == 1:
            fills.append(f'<polygon points="{full_pts}" fill="#ffffff"/>')
            fills.append(f'<polygon points="{half_pts}" fill="#e95420"/>')
        else:
            fills.append(f'<polygon points="{full_pts}" fill="#ffffff"/>')
        outlines.append(
            f'<polygon points="{full_pts}" fill="none" stroke="#000000" '
            'stroke-width="1.3" stroke-linejoin="miter"/>'
        )
    label = f"Importance {importance} of 6"
    return (
        f'<span class="kb-importance" title="{label}" aria-label="{label}" role="img" '
        f'data-importance="{importance}">'
        '<svg class="kb-importance-hexes" xmlns="http://www.w3.org/2000/svg" '
        'viewBox="0 0 42 18" width="42" height="18" aria-hidden="true">'
        + "".join(fills)
        + "".join(outlines)
        + "</svg></span>"
    )


def render_collection_card_inner_html(
    col: Collection,
    note_titles: Mapping[str, str],
    project_titles: Mapping[str, str],
    *,
    max_steps: int = 4,
    course_code: str = "",
    show_importance: bool = True,
) -> str:
    """Render a collection summary and its ordered preview for Home and the listing."""
    step_rows: list[str] = []
    if course_code and col.lessons:
        count, noun = len(col.lessons), "lesson"
        step_rows = [
            f'<li class="kb-col-step">{html.escape(lesson.title)}</li>'
            for lesson in col.lessons[:max_steps]
        ]
    else:
        count, noun = len(col.items), "item"
        for item in col.items[:max_steps]:
            if item.kind == "note":
                item_title = note_titles.get(item.target_id, item.target_id)
                kind_html = ""
            elif item.kind == "project":
                item_title = project_titles.get(item.target_id, item.target_id)
                kind_html = '<span class="kb-col-step-kind">(project)</span>'
            else:
                item_title = item.target_id
                kind_html = f'<span class="kb-col-step-kind">({html.escape(item.kind)})</span>'
            step_rows.append(
                f'<li class="kb-col-step">{html.escape(item_title)} {kind_html}</li>'
            )

    more_count = max(0, count - max_steps)
    more_html = f'<span class="kb-col-more">+{more_count} more</span>' if more_count else ""
    steps_html = (
        f'<div class="kb-col-preview"><ol class="kb-col-steps" role="list">{"".join(step_rows)}</ol>{more_html}</div>'
        if step_rows
        else ""
    )
    desc_html = (
        f'<div class="kb-col-desc listing-description">{html.escape(col.description)}</div>'
        if col.description
        else ""
    )
    tags = "".join(f'<span class="kb-tag">{html.escape(t)}</span>' for t in col.tags)
    count_html = f'<span class="kb-col-item-count">{count} {noun}{"s" if count != 1 else ""}</span>'
    code_html = f'<span class="kb-course-code">{html.escape(course_code)}</span> ' if course_code else ""
    return (
        '<div class="kb-col-top">'
        f'<span class="kb-row-title listing-title">{code_html}{html.escape(col.title)}</span>'
        f"{render_importance_hexes_svg(col.importance) if show_importance else ''}"
        "</div>"
        f"{desc_html}"
        f"{steps_html}"
        f'<div class="kb-tags listing-categories">{count_html}{tags}</div>'
    )


def render_collection_card_html(
    col: Collection,
    note_titles: Mapping[str, str],
    project_titles: Mapping[str, str],
    *,
    href: str,
    max_steps: int = 4,
    course_code: str = "",
    show_importance: bool = True,
) -> str:
    """Render a clickable collection row using shared markup."""
    inner = render_collection_card_inner_html(
        col, note_titles, project_titles, max_steps=max_steps,
        course_code=course_code, show_importance=show_importance,
    )
    return f'<a class="kb-col-card kb-entry-row" href="{html.escape(href, quote=True)}">{inner}</a>'


def _brand_icon_svg(*, board: str, player: str) -> str:
    """Draw orange and blue stones on a gray Hex board."""
    return f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 34 26" width="34" height="26" fill="none" aria-hidden="true">
  <g stroke="#000000" stroke-width="0.45" stroke-linejoin="miter" fill="{board}">
    <polygon points="5.6,2 9.4,4.2 9.4,8.6 5.6,10.8 1.8,8.6 1.8,4.2"/>
    <polygon points="13.2,2 17,4.2 17,8.6 13.2,10.8 9.4,8.6 9.4,4.2"/>
    <polygon points="20.8,2 24.6,4.2 24.6,8.6 20.8,10.8 17,8.6 17,4.2"/>
    <polygon points="9.4,8.6 13.2,10.8 13.2,15.2 9.4,17.4 5.6,15.2 5.6,10.8"/>
    <polygon points="17,8.6 20.8,10.8 20.8,15.2 17,17.4 13.2,15.2 13.2,10.8"/>
    <polygon points="24.6,8.6 28.4,10.8 28.4,15.2 24.6,17.4 20.8,15.2 20.8,10.8"/>
    <polygon points="13.2,15.2 17,17.4 17,21.8 13.2,24 9.4,21.8 9.4,17.4"/>
    <polygon points="20.8,15.2 24.6,17.4 24.6,21.8 20.8,24 17,21.8 17,17.4"/>
    <polygon points="28.4,15.2 32.2,17.4 32.2,21.8 28.4,24 24.6,21.8 24.6,17.4"/>
    <circle cx="13.2" cy="6.4" r="2.7" fill="#e95420"/>
    <circle cx="17" cy="13" r="2.7" fill="#e95420"/>
    <circle cx="20.8" cy="19.6" r="2.7" fill="#e95420"/>
    <circle cx="20.8" cy="6.4" r="2.7" fill="{player}"/>
    <circle cx="13.2" cy="19.6" r="2.7" fill="{player}"/>
  </g>
  <path stroke="#000000" stroke-width="1.5" d="
    M 1.8,4.2 L 5.6,2 9.4,4.2 13.2,2 17,4.2 20.8,2 24.6,4.2
    V 8.6 L 28.4,10.8 V 15.2 L 32.2,17.4 V 21.8
    L 28.4,24 24.6,21.8 20.8,24 17,21.8 13.2,24 9.4,21.8
    V 17.4 L 5.6,15.2 V 10.8 L 1.8,8.6 Z"/>
  <g stroke-width="0.65" stroke-linecap="round" stroke-linejoin="round">
    <polyline points="1.8,4.2 5.6,2 9.4,4.2 13.2,2 17,4.2 20.8,2 24.6,4.2" stroke="#e95420"/>
    <polyline points="9.4,21.8 13.2,24 17,21.8 20.8,24 24.6,21.8 28.4,24 32.2,21.8" stroke="#e95420"/>
    <polyline points="1.8,4.2 1.8,8.6 5.6,10.8 5.6,15.2 9.4,17.4 9.4,21.8" stroke="{player}"/>
    <polyline points="24.6,4.2 24.6,8.6 28.4,10.8 28.4,15.2 32.2,17.4 32.2,21.8" stroke="{player}"/>
  </g>
</svg>
"""


def _favicon_svg(*, player: str) -> str:
    return f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 32 32">
  <g stroke="#000000" stroke-width="2">
    <polygon points="16,2 23,6 23,14 16,18 9,14 9,6" fill="#e95420"/>
    <polygon points="9,14 16,18 16,26 9,30 2,26 2,18" fill="{player}"/>
    <polygon points="23,14 30,18 30,26 23,30 16,26 16,18" fill="#e95420"/>
  </g>
</svg>
"""

NOTES_PAGINATION_SCRIPT_HTML = """<script>
(function () {
  function init() {
    const nav = document.getElementById("notes-list-pagination");
    const list = window["quarto-listings"]?.["listing-notes-list"];
    const native = nav?.querySelector("ul.pagination");
    if (!nav || !list || !native) return;

    const pager = document.createElement("ul");
    pager.className = "pagination kb-notes-pagination";
    const controls = [];

    function add(label, title, destination) {
      const item = document.createElement("li");
      item.className = "page-item";
      const button = document.createElement("button");
      button.type = "button";
      button.className = "page-link";
      button.textContent = label;
      button.title = title;
      button.setAttribute("aria-label", title);
      item.append(button);
      pager.append(item);
      const control = { item, button, destination, target: 1 };
      controls.push(control);
      button.addEventListener("click", () => {
        if (button.disabled) return;
        // Preserve Quarto's category and pagination URL state.
        setPageHash("listing-notes-list", control.target);
        list.show((control.target - 1) * list.page + 1, list.page);
      });
      return control;
    }

    add("⇤", "First page", () => 1);
    add("«", "Back 5 pages", (current) => current - 5);
    const numbers = Array.from({ length: 5 }, (_, index) =>
      add("", "", (_current, _total, start) => start + index)
    );
    add("»", "Forward 5 pages", (current) => current + 5);
    add("⇥", "Last page", (_current, total) => total);

    function update() {
      const total = Math.max(1, Math.ceil(list.matchingItems.length / list.page));
      const current = Math.max(1, Math.min(total, Math.ceil(list.i / list.page)));
      const start = Math.max(1, Math.min(current - 2, total - 4));
      pager.hidden = total <= 1;
      for (const control of controls) {
        const isNumber = numbers.includes(control);
        const destination = control.destination(current, total, start);
        const target = Math.max(1, Math.min(total, destination));
        control.target = target;
        control.item.hidden = isNumber && destination > total;
        const active = isNumber && target === current;
        control.item.classList.toggle("active", active);
        control.button.disabled = !isNumber && target === current;
        control.item.classList.toggle("disabled", control.button.disabled);
        if (isNumber) {
          control.button.textContent = String(target);
          control.button.title = "Page " + target;
          control.button.setAttribute("aria-label", "Page " + target);
        }
        if (active) control.button.setAttribute("aria-current", "page");
        else control.button.removeAttribute("aria-current");
      }
    }

    native.classList.add("kb-native-pagination");
    nav.append(pager);
    list.on("updated", update);
    update();
  }
  // Quarto initializes the listing on DOMContentLoaded before this footer script.
  document.addEventListener("DOMContentLoaded", init);
})();
</script>
"""

THEME_SYNC_SCRIPT_HTML = """<script>
(function () {
  const STORAGE_KEY = "kb-color-scheme";
  const QUARTO_KEY = "quarto-color-scheme";

  function readStoredScheme() {
    try {
      const kb = window.localStorage.getItem(STORAGE_KEY);
      if (kb === "light" || kb === "dark") return kb;
      const q = window.localStorage.getItem(QUARTO_KEY);
      if (q === "default") return "light";
      if (q === "alternate") return "dark";
    } catch (e) {}
    return null;
  }

  function writeStoredScheme(mode) {
    try {
      window.localStorage.setItem(STORAGE_KEY, mode);
      window.localStorage.setItem(QUARTO_KEY, mode === "dark" ? "alternate" : "default");
    } catch (e) {}
  }

  function currentMode() {
    return document.body.classList.contains("quarto-dark") ? "dark" : "light";
  }

  function syncToggleMeta() {
    const isDark = currentMode() === "dark";
    const icon = document.querySelector('link[rel="icon"]');
    if (icon) {
      const href = icon.href.replace(/favicon(?:-dark)?[.]svg$/, isDark ? "favicon-dark.svg" : "favicon.svg");
      if (href !== icon.href) icon.href = href;
    }
    const label = isDark ? "Switch to light mode" : "Switch to dark mode";
    document.querySelectorAll(".quarto-color-scheme-toggle").forEach((el) => {
      el.setAttribute("title", label);
      el.setAttribute("aria-label", label);
    });
    const nav = document.querySelector("#quarto-header nav.navbar");
    if (nav) {
      nav.setAttribute("data-bs-theme", isDark ? "dark" : "light");
    }
  }

  if (typeof window.quartoToggleColorScheme === "function") {
    const origToggle = window.quartoToggleColorScheme;
    window.quartoToggleColorScheme = function () {
      origToggle();
      writeStoredScheme(currentMode());
      syncToggleMeta();
    };
    document.querySelectorAll(".quarto-color-scheme-toggle").forEach((el) => {
      el.setAttribute("role", "button");
      el.addEventListener("keydown", function (ev) {
        if (ev.key === " ") {
          ev.preventDefault();
          window.quartoToggleColorScheme();
        }
      });
    });
  }

  function applyStoredScheme() {
    const stored = readStoredScheme();
    if (stored && stored !== currentMode()) {
      // During cross-tab sync Quarto's stored sentinel may already be up to date.
      // Apply the desired mode directly instead of inverting that sentinel.
      if (typeof toggleColorMode === "function") {
        const dark = stored === "dark";
        toggleColorMode(dark);
        if (typeof setStyleSentinel === "function") setStyleSentinel(dark);
      } else if (typeof window.quartoToggleColorScheme === "function") {
        window.quartoToggleColorScheme();
      }
    }
    syncToggleMeta();
  }

  applyStoredScheme();
  window.addEventListener("DOMContentLoaded", syncToggleMeta);
  window.addEventListener("storage", function (ev) {
    if (ev.key !== STORAGE_KEY && ev.key !== QUARTO_KEY) return;
    applyStoredScheme();
  });

  // Collapsible docked Notes topics sidebar (desktop).
  const SIDEBAR_KEY = "kb-sidebar-collapsed";
  const sidebar = document.getElementById("quarto-sidebar");
  if (sidebar && document.body.classList.contains("docked")) {
    function readSidebarCollapsed() {
      try {
        return window.localStorage.getItem(SIDEBAR_KEY) !== "false";
      } catch (e) {
        return true;
      }
    }

    function writeSidebarCollapsed(collapsed) {
      try {
        window.localStorage.setItem(SIDEBAR_KEY, collapsed ? "true" : "false");
      } catch (e) {}
    }

    const btn = document.createElement("button");
    btn.type = "button";
    btn.id = "kb-sidebar-toggle";
    btn.className = "kb-sidebar-toggle headroom-target";
    btn.setAttribute("aria-controls", "quarto-sidebar");
    btn.innerHTML =
      '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">' +
      '<rect x="3" y="4" width="18" height="16" rx="2"/>' +
      '<path d="M9 4v16"/>' +
      "</svg>";

    const header = document.querySelector("header.fixed-top");
    if (header && header.clientHeight > 0) {
      btn.style.top = header.clientHeight + "px";
    }
    document.body.appendChild(btn);

    function applySidebarState(collapsed, persist) {
      document.body.classList.toggle("kb-sidebar-collapsed", collapsed);
      const label = collapsed ? "Show topics sidebar" : "Hide topics sidebar";
      btn.setAttribute("aria-expanded", String(!collapsed));
      btn.setAttribute("aria-label", label);
      btn.setAttribute("title", label);
      if (persist) {
        writeSidebarCollapsed(collapsed);
      }
    }

    applySidebarState(readSidebarCollapsed(), false);

    btn.addEventListener("click", function () {
      const next = !document.body.classList.contains("kb-sidebar-collapsed");
      applySidebarState(next, true);
      window.dispatchEvent(new Event("resize"));
    });

    window.addEventListener("storage", function (ev) {
      if (ev.key !== SIDEBAR_KEY) return;
      applySidebarState(readSidebarCollapsed(), false);
      window.dispatchEvent(new Event("resize"));
    });
  }

  // Entry wikilink badge in navbar (left of theme toggle) on individual note, project, and collection pages
  const wikiMeta = document.querySelector('meta[name="kb-wikilink"]');
  const wikiTarget = wikiMeta ? (wikiMeta.getAttribute("content") || "").trim() : "";
  if (wikiTarget) {
    const section = wikiTarget.split(":")[0] + "s";
    const link = document.querySelector(`.navbar-nav a[href$="/${section}/index.html"]`);
    if (link) {
      link.classList.add("active");
      link.setAttribute("aria-current", "location");
    }
  }
  const navbarTools = document.querySelector("#quarto-header .navbar .quarto-navbar-tools");
  if (wikiTarget && navbarTools && !navbarTools.querySelector(".kb-wikilink-badge")) {
    const wikilinkSyntax = "[[" + wikiTarget + "]]";
    const wrap = document.createElement("span");
    wrap.className = "kb-wikilink-wrap";

    const status = document.createElement("span");
    status.className = "kb-wikilink-status";
    status.setAttribute("role", "status");

    const badge = document.createElement("button");
    badge.type = "button";
    badge.className = "kb-wikilink-badge";
    badge.textContent = wikiTarget;
    badge.setAttribute("data-wikilink", wikilinkSyntax);
    badge.setAttribute("title", "Copy " + wikilinkSyntax);
    badge.setAttribute("aria-label", "Copy wikilink " + wikilinkSyntax);

    let resetTimer = null;
    function markCopied() {
      wrap.classList.add("is-copied");
      badge.classList.add("is-copied");
      status.textContent = "copied!";
      if (resetTimer) window.clearTimeout(resetTimer);
      resetTimer = window.setTimeout(function () {
        wrap.classList.remove("is-copied");
        badge.classList.remove("is-copied");
        status.textContent = "";
      }, 1400);
    }

    function fallbackCopy(text) {
      const ta = document.createElement("textarea");
      ta.value = text;
      ta.setAttribute("readonly", "");
      ta.style.position = "fixed";
      ta.style.opacity = "0";
      document.body.appendChild(ta);
      try {
        ta.select();
        if (document.execCommand("copy")) markCopied();
      } catch (e) {
      } finally {
        ta.remove();
        badge.focus();
      }
    }

    badge.addEventListener("click", function () {
      if (navigator.clipboard && typeof navigator.clipboard.writeText === "function") {
        navigator.clipboard.writeText(wikilinkSyntax).then(markCopied).catch(function () {
          fallbackCopy(wikilinkSyntax);
        });
      } else {
        fallbackCopy(wikilinkSyntax);
      }
    });

    wrap.appendChild(status);
    wrap.appendChild(badge);
    const toggle = navbarTools.querySelector(".quarto-color-scheme-toggle");
    navbarTools.insertBefore(wrap, toggle || navbarTools.firstChild);
  }
})();
</script>
"""

_LIGHT_COLORS = {
    "bg": "#ffffff",
    "surface": "#f7f7f7",
    "fg": "#333333",
    "fg-strong": "#232323",
    "muted": "#626262",
    "topic": "#756252",
    "border": "#dedede",
    "border-strong": "#a6a6a6",
    "link": "#245fa8",
    "link-hover": "#174575",
    "accent": "#e95420",
    "accent-text": "#b83b12",
    "code-fg": "#435063",
}

_DARK_COLORS = {
    "bg": "#171a1e",
    "surface": "#20242a",
    "fg": "#dce0e4",
    "fg-strong": "#f0f1f2",
    "muted": "#a9b0b8",
    "topic": "#bca392",
    "border": "#373c43",
    "border-strong": "#707783",
    "link": "#8bb9ec",
    "link-hover": "#b7d6f9",
    "accent": "#e95420",
    "accent-text": "#ff9c73",
    "code-fg": "#c3cdda",
}

BRAND_ICON_SVG = _brand_icon_svg(board="#3b3b3b", player=_DARK_COLORS["link"])
BRAND_ICON_LIGHT_SVG = _brand_icon_svg(board="#dedede", player=_LIGHT_COLORS["link"])
FAVICON_SVG = _favicon_svg(player=_LIGHT_COLORS["link"])
FAVICON_DARK_SVG = _favicon_svg(player=_DARK_COLORS["link"])


def _theme_scss(colors: Mapping[str, str]) -> str:
    """Use the same palette for Quarto's Bootstrap defaults and the portal CSS."""
    c = colors
    defaults = {
        "body-bg": c["bg"],
        "body-color": c["fg"],
        "headings-color": c["fg-strong"],
        "headings-font-weight": "400",
        "h1h2h3-font-weight": "400",
        "text-muted": c["muted"],
        "primary": c["link"],
        "secondary": c["muted"],
        "link-color": c["link"],
        "link-hover-color": c["link-hover"],
        "link-decoration": "none",
        "link-hover-decoration": "underline",
        "border-color": c["border"],
        "border-radius": "4px",
        "navbar-bg": c["bg"],
        "navbar-fg": c["fg"],
        "navbar-hl": c["link"],
        "sidebar-bg": c["bg"],
        "sidebar-fg": c["muted"],
        "sidebar-hl": c["link"],
        "footer-bg": c["bg"],
        "footer-fg": c["muted"],
        "input-bg": c["bg"],
        "input-color": c["fg"],
        "input-border-color": c["border-strong"],
        "input-focus-border-color": c["accent"],
        "code-bg": c["surface"],
        "code-color": c["code-fg"],
        "code-block-bg": c["surface"],
        "code-block-border-left": c["border"],
        "font-family-sans-serif": 'system-ui, -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif',
        "font-family-monospace": 'ui-monospace, SFMono-Regular, Menlo, Consolas, monospace',
        "font-size-root": "16px",
    }
    sass = "\n".join(f"${key}: {value};" for key, value in defaults.items())
    tokens = "\n".join(f"  --kb-{key}: {value};" for key, value in colors.items())
    return (
        f"/*-- scss:defaults --*/\n{sass}\n\n/*-- scss:rules --*/\n:root {{\n{tokens}\n}}\n"
        + _SHARED_RULES_SCSS
    )


_SHARED_RULES_SCSS = r"""
:root {
  --kb-page-width: 60.625rem;
  --kb-radius: 4px;
  --kb-sans: var(--bs-font-sans-serif);
  --kb-mono: var(--bs-font-monospace);
}

body {
  background: var(--kb-bg);
  color: var(--kb-fg);
  font-family: var(--kb-sans);
}

:where(a, button, input, select, [tabindex]):focus-visible {
  outline: 2px solid var(--kb-accent);
  outline-offset: 2px;
}

.navbar {
  background: var(--kb-bg) !important;
  border-bottom: 1px solid var(--kb-border);
  box-shadow: none !important;
  padding: 0.6rem 0;
}

.navbar .navbar-container {
  max-width: calc(var(--kb-page-width) + 2rem);
  margin-inline: auto;
  padding-inline: 1rem;
}

.navbar .navbar-brand-container {
  display: flex;
  align-items: center;
  gap: 0.45rem;
}

.navbar .navbar-brand {
  margin-right: 0;
}

.navbar .navbar-brand .navbar-title {
  color: var(--kb-fg-strong);
  font-family: var(--kb-mono);
  font-size: 1.06rem;
  font-weight: 550;
}

.navbar .navbar-brand:hover .navbar-title {
  color: var(--kb-link);
}

.navbar-brand .navbar-logo {
  width: auto;
  height: 1.625rem;
  padding: 0;
}

.navbar .navbar-nav {
  gap: 0.3rem;
}

.navbar .navbar-nav .nav-link {
  color: var(--kb-muted);
  font-size: 0.92rem;
  padding-inline: 0.65rem;
}

.navbar .navbar-nav .nav-link:hover {
  color: var(--kb-link);
  text-decoration: underline;
  text-underline-offset: 0.25em;
}

.navbar .navbar-nav .nav-link.active {
  color: var(--kb-accent-text);
  text-decoration: underline;
  text-underline-offset: 0.25em;
  text-decoration-color: var(--kb-accent);
}

@media (min-width: 992px) {
  .navbar .navbar-container > .navbar-brand-container {
    margin-right: 1.65rem !important;
  }
}

@media (max-width: 991.98px) {
  .navbar .navbar-collapse {
    padding-top: 0.4rem;
  }
}

.navbar .quarto-navbar-tools {
  display: inline-flex;
  align-items: center;
  gap: 0.25rem;
}

.navbar .quarto-navbar-tools .kb-wikilink-wrap {
  position: relative;
  display: inline-flex;
  align-items: center;
}

.navbar .quarto-navbar-tools .kb-wikilink-status {
  position: absolute;
  z-index: 1;
  top: calc(100% + 0.25rem);
  right: 0;
  white-space: nowrap;
  font-size: 0.76rem;
  color: var(--kb-muted);
  background: var(--kb-bg);
  border-radius: var(--kb-radius);
  padding: 0.1rem 0.35rem;
  pointer-events: none;
  opacity: 0;
}

.navbar .quarto-navbar-tools .kb-wikilink-wrap.is-copied .kb-wikilink-status {
  opacity: 1;
}

.navbar .quarto-navbar-tools .kb-wikilink-badge {
  display: block;
  max-width: min(38vw, 21rem);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  font-family: var(--kb-mono);
  font-size: 0.74rem;
  line-height: 1.4;
  color: var(--kb-muted);
  background: var(--kb-bg);
  border: 1px solid var(--kb-border);
  border-radius: var(--kb-radius);
  padding: 0.25rem 0.45rem;
  cursor: pointer;
  -webkit-user-select: none;
  user-select: none;
}

@media (max-width: 420px) {
  .navbar .quarto-navbar-tools .kb-wikilink-badge {
    max-width: clamp(4rem, calc(100vw - 14rem), 10rem);
  }
}

.navbar .quarto-navbar-tools .kb-wikilink-badge:hover {
  color: var(--kb-fg);
  background: var(--kb-surface);
}

.navbar .quarto-navbar-tools .kb-wikilink-badge.is-copied {
  color: var(--kb-accent-text);
  border-color: var(--kb-accent);
}

.navbar .quarto-color-scheme-toggle {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  width: 2rem;
  height: 2rem;
  padding: 0 !important;
  border-radius: var(--kb-radius);
  color: var(--kb-muted) !important;
}

.navbar .quarto-color-scheme-toggle:hover {
  color: var(--kb-link) !important;
  background: var(--kb-surface);
}

.navbar .quarto-color-scheme-toggle .bi {
  display: inline-flex;
}

.navbar .quarto-color-scheme-toggle .bi::before {
  width: 1rem;
  height: 1rem;
  background-image: none !important;
  background-color: currentColor;
  -webkit-mask: var(--kb-theme-icon) center / contain no-repeat;
  mask: var(--kb-theme-icon) center / contain no-repeat;
}

body.quarto-light .quarto-color-scheme-toggle {
  --kb-theme-icon: url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 24 24' fill='none' stroke='%23000' stroke-width='1.8' stroke-linecap='round' stroke-linejoin='round'%3E%3Cpath d='M21 12.79A9 9 0 1 1 11.21 3 7 7 0 0 0 21 12.79z'/%3E%3C/svg%3E");
}

body.quarto-dark .quarto-color-scheme-toggle {
  --kb-theme-icon: url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 24 24' fill='none' stroke='%23000' stroke-width='1.8' stroke-linecap='round' stroke-linejoin='round'%3E%3Ccircle cx='12' cy='12' r='4'/%3E%3Cpath d='M12 2v2M12 20v2M4.93 4.93l1.41 1.41M17.66 17.66l1.41 1.41M2 12h2M20 12h2M6.34 17.66l-1.41 1.41M19.07 4.93l-1.41 1.41'/%3E%3C/svg%3E");
}

/* Docked Notes sidebar; keep the Quarto drawer on mobile. */
#quarto-sidebar {
  background: var(--kb-bg);
  border-right: 1px solid var(--kb-border);
}

#quarto-sidebar .sidebar-link {
  font-size: 0.88rem;
  color: var(--kb-muted);
}

#quarto-sidebar .sidebar-item-section > .sidebar-item-container .sidebar-item-text {
  color: var(--kb-fg);
}

#quarto-sidebar .sidebar-link:hover {
  color: var(--kb-link);
}

#quarto-sidebar .sidebar-link.active {
  color: var(--kb-accent-text);
}

.kb-sidebar-toggle {
  display: none;
}

@media (min-width: 992px) {
  .kb-sidebar-toggle {
    position: fixed;
    top: 56px;
    left: 0.875rem;
    z-index: 20;
    display: inline-grid;
    place-items: center;
    width: 2rem;
    height: 2rem;
    margin-top: 0.65rem;
    padding: 0;
    border: 0;
    border-radius: var(--kb-radius);
    background: var(--kb-bg);
    color: var(--kb-muted);
    cursor: pointer;
    transition: top 0.2s ease;
  }

  .kb-sidebar-toggle:hover {
    color: var(--kb-link);
    background: var(--kb-surface);
  }

  .kb-sidebar-toggle.notransition {
    transition: none !important;
  }

  body.docked #quarto-sidebar {
    padding-top: 3.1rem;
  }

  body.docked.kb-sidebar-collapsed #quarto-sidebar {
    display: none !important;
  }

  body.docked.kb-sidebar-collapsed .page-columns,
  body.docked.listing.kb-sidebar-collapsed .page-columns,
  body.docked.slimcontent.kb-sidebar-collapsed .page-columns {
    grid-template-columns: [screen-start] 1.5em [screen-start-inset] minmax(2rem, 5fr) [page-start page-start-inset] 35px [body-start-outset] 35px [body-start] 1.5em [body-content-start] minmax(500px, calc(850px - 3em)) [body-content-end] 1.5em [body-end] 35px [body-end-outset] minmax(75px, 145px) [page-end-inset] 35px [page-end] 5fr [screen-end-inset] 1.5em [screen-end];
  }

  body.docked.fullcontent.kb-sidebar-collapsed .page-columns {
    grid-template-columns: [screen-start] 1.5em [screen-start-inset] minmax(2rem, 5fr) [page-start page-start-inset] 35px [body-start-outset] 35px [body-start] 1.5em [body-content-start] minmax(500px, calc(850px - 3em)) [body-content-end] 1.5em [body-end] 35px [body-end-outset] 35px [page-end-inset page-end] 5fr [screen-end-inset] 1.5em [screen-end];
  }

  body.docked.kb-sidebar-collapsed .page-columns.page-layout-full > main.content.column-body {
    grid-column: page-start / body-content-end;
  }
}

@media (prefers-reduced-motion: reduce) {
  .kb-sidebar-toggle {
    transition: none;
  }
}

@media print {
  .kb-sidebar-toggle {
    display: none !important;
  }
}

/* Reading pages, titles and metadata. Do not replace Quarto's article grid. */
main.content {
  min-width: 0;
}

body.kb-home-page main.content {
  width: 100%;
  max-width: var(--kb-page-width);
  justify-self: center;
  padding-top: clamp(0.5rem, 2.2vw, 1.75rem);
}

body.kb-home-page #title-block-header {
  margin-bottom: 1.3rem;
}

#title-block-header .title {
  font-size: clamp(1.8rem, 3.8vw, 2.35rem);
  font-weight: 500;
  line-height: 1.2;
}

body.kb-home-page #title-block-header .kb-masthead-title {
  font-size: clamp(1.85rem, 4vw, 2.4rem);
  font-weight: 450;
  line-height: 1.18;
}

#title-block-header .subtitle,
#title-block-header .description {
  color: var(--kb-muted);
  font-size: 1rem;
  line-height: 1.55;
  margin-top: 0.55rem;
}

body.kb-section-index #title-block-header {
  padding-bottom: 1.15rem;
  margin-bottom: 1.25rem;
  border-bottom: 1px solid var(--kb-border);
}

main h2 {
  margin-top: 2.2rem;
  padding-bottom: 0.4rem;
  border-bottom: 1px solid var(--kb-border);
  font-size: 1.45rem;
  font-weight: 500;
}

main h3 {
  font-size: 1.2rem;
}

main :is(h3, h4, h5) {
  font-weight: 500;
}

.quarto-title-meta,
.quarto-title-breadcrumbs {
  color: var(--kb-muted);
}

.quarto-title .quarto-categories {
  gap: 0.4rem;
  margin-top: 0.55rem;
}

.quarto-title .quarto-categories .quarto-category {
  padding: 0.12rem 0.45rem;
  color: var(--kb-muted);
  border: 1px solid var(--kb-border);
  border-radius: var(--kb-radius);
  font-size: 0.78rem;
  text-transform: none;
  opacity: 1;
}

.quarto-title .quarto-categories .quarto-category:hover {
  color: var(--kb-link);
  background: var(--kb-surface);
}

/* Native Quarto category, sort and filter controls. */
.listing-actions-group {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 0.5rem;
}

.listing-actions-group .quarto-listing-sort {
  flex: 0 1 auto;
  width: auto;
}

.listing-actions-group .quarto-listing-filter {
  flex: 1 1 12rem !important;
  width: auto !important;
  max-width: none !important;
  margin-left: 0 !important;
}

.quarto-listing-filter .input-group-text,
.quarto-listing-sort .input-group-text,
.quarto-listing-filter input,
.quarto-listing-sort select {
  background-color: var(--kb-bg);
  border-color: var(--kb-border-strong);
  color: var(--kb-fg);
  font-size: 0.88rem;
}

.quarto-listing-filter .input-group-text,
.quarto-listing-sort .input-group-text {
  background-color: var(--kb-surface);
  color: var(--kb-muted);
}

.quarto-listing-filter input:focus {
  border-color: var(--kb-muted);
  box-shadow: none;
}

.quarto-listing-sort select:focus {
  border-color: var(--kb-accent);
}

.quarto-listing-category .category {
  font-size: 0.88rem;
  color: var(--kb-muted);
}

.quarto-listing-category .category:hover {
  color: var(--kb-link);
  text-decoration: underline;
}

.quarto-listing-category .category.active {
  color: var(--kb-accent-text);
  text-decoration: underline;
  text-decoration-color: var(--kb-accent);
}

.quarto-listing-category-title {
  color: var(--kb-fg);
  font-size: 0.9rem;
  font-weight: 500;
}

/* Quarto sizes the container to the viewport minus the navbar. */
#quarto-content > main.content:has(> #listing-notes-list) {
  grid-row: content-top / page-bottom;
  align-self: stretch;
  display: flex;
  flex-direction: column;
}

#listing-notes-list {
  flex: 1 0 auto;
  display: flex;
  flex-direction: column;
  padding-bottom: 0;
}

#notes-list-pagination {
  margin-top: auto;
}

/* Native listing pagination, using the same quiet controls in both themes. */
.listing-pagination ul.pagination {
  float: none;
  display: flex;
  flex-wrap: wrap;
  justify-content: flex-end;
  gap: 0;
  margin: 0;
  padding: 0;
}

.listing-pagination ul.pagination .page-item {
  padding: 0;
  margin: 0;
}

/* Share one divider between adjoining buttons. */
.listing-pagination ul.pagination .page-item + .page-item {
  margin-inline-start: -1px;
}

.listing-pagination ul.pagination .page-link {
  display: grid;
  place-items: center;
  width: 2rem;
  height: 2rem;
  margin: 0;
  padding: 0;
  border: 1px solid var(--kb-border);
  border-radius: 0;
  background: var(--kb-surface);
  color: var(--kb-muted);
  font-size: 0.85rem;
  line-height: 1;
  font-variant-numeric: tabular-nums;
  text-decoration: none;
  box-shadow: none;
}

.listing-pagination ul.pagination .page-item:not(.disabled) .page-link:hover {
  background: var(--kb-border);
  color: var(--kb-fg);
  border-color: var(--kb-border);
}

.listing-pagination ul.pagination .page-item.active .page-link,
.listing-pagination ul.pagination .page-item.active .page-link:hover {
  border-color: var(--kb-border);
  background: var(--kb-border);
  color: var(--kb-fg-strong);
}

.listing-pagination ul.pagination .page-link:focus-visible {
  outline: 2px solid var(--kb-muted);
  outline-offset: 2px;
}

.listing-pagination ul.pagination .page-item.disabled .page-link {
  background: var(--kb-surface);
  border-color: var(--kb-border);
  color: var(--kb-border-strong);
}

.listing-pagination ul.kb-native-pagination,
.listing-pagination ul.kb-notes-pagination[hidden],
.listing-pagination ul.kb-notes-pagination .page-item[hidden] {
  display: none;
}

@media (max-width: 575.98px) {
  .listing-pagination ul.kb-notes-pagination .page-link {
    width: min(2rem, 10vw);
    height: 2rem;
  }
}

/* A single row rhythm across Home, search results and the index pages. */
.kb-entry-row {
  display: block;
  border-top: 1px solid var(--kb-border);
  padding-block: 0.9rem;
  color: var(--kb-fg);
}

a.kb-entry-row:hover {
  color: var(--kb-fg);
  text-decoration: none;
}

.kb-row-title {
  color: var(--kb-link);
  overflow-wrap: anywhere;
}

a:hover .kb-row-title,
.kb-row-title:hover {
  color: var(--kb-link-hover);
  text-decoration: underline;
}

.kb-tags {
  display: flex;
  flex-wrap: wrap;
  align-items: baseline;
  gap: 0 0.48rem;
  color: var(--kb-muted);
  font-size: 0.8rem;
  margin-top: 0.28rem;
}

.kb-tags > * + *::before {
  content: "·";
  display: inline-block;
  margin-right: 0.48rem;
}

.kb-tags > * {
  overflow-wrap: anywhere;
}

.kb-topic {
  color: var(--kb-topic);
}

.kb-col-item-count {
  color: var(--kb-fg);
}

.kb-project-card {
  display: flex;
  align-items: flex-start;
  gap: 1rem;
}

.kb-project-body {
  flex: 1 1 0;
  min-width: 0;
}

.kb-project-lead {
  font-size: 1.075rem;
}

.kb-project-desc,
.kb-col-desc,
.kb-nt-desc {
  font-size: 0.94rem;
  color: var(--kb-fg);
  line-height: 1.52;
  margin-top: 0.2rem;
}

.kb-project-thumb {
  width: clamp(5.25rem, 17vw, 9.25rem);
  height: auto;
  aspect-ratio: 16 / 10;
  flex: 0 0 auto;
  object-fit: contain;
  display: block;
  background: #fff;
  border: 1px solid var(--kb-border);
  border-radius: var(--kb-radius);
}

.kb-collection-list {
  display: grid;
  grid-template-columns: minmax(0, 1fr);
  row-gap: 0.85rem;
}

.kb-collection-list > .kb-col-card {
  display: flex;
  flex-direction: column;
  padding-inline: 1rem;
  border: 1px solid var(--kb-border);
  border-radius: var(--kb-radius);
}

.kb-collection-list > a.kb-col-card:hover {
  border-color: var(--kb-border-strong);
}

.kb-course-code {
  margin-inline-end: 0.25rem;
  color: var(--kb-muted);
  font-family: var(--bs-font-monospace);
  font-size: 0.8em;
}

.kb-planned-course {
  overflow-wrap: anywhere;
}

.kb-planned-title {
  margin: 0;
  font-weight: 500;
}

.kb-planned-course .kb-col-desc {
  margin-bottom: 0;
}

.kb-col-card > .kb-tags {
  margin-block-start: auto;
  padding-block-start: 0.28rem;
}

@media (min-width: 768px) {
  .kb-collection-list {
    grid-template-columns: repeat(2, minmax(0, 1fr));
    column-gap: 2rem;
  }
}

.kb-col-top {
  display: flex;
  align-items: baseline;
  gap: 0.75rem;
}

.kb-importance {
  display: inline-flex;
  align-self: center;
  flex-shrink: 0;
  margin-inline-start: auto;
}

.kb-col-preview {
  font-size: 0.85rem;
  margin-top: 0.45rem;
  overflow-wrap: anywhere;
}

.kb-col-steps {
  list-style: decimal outside;
  padding-inline-start: 1.4rem;
  margin: 0;
}

.kb-col-step + .kb-col-step {
  margin-block-start: 0.2rem;
}

.kb-col-more {
  display: block;
  margin-block-start: 0.2rem;
  padding-inline-start: 1.4rem;
}

.kb-col-step::marker,
.kb-col-step-kind,
.kb-col-more {
  color: var(--kb-muted);
}

.kb-note-entry {
  display: grid;
  grid-template-columns: minmax(0, 1fr) auto;
  align-items: baseline;
  column-gap: 0.8rem;
  padding-block: 0.55rem;
}

.kb-note-entry .kb-tags {
  margin-top: 0.12rem;
}

.kb-nt-date {
  color: var(--kb-muted);
  font-variant-numeric: tabular-nums;
  font-size: 0.85rem;
  text-align: end;
}

.kb-nt-date:empty {
  display: none;
}

.kb-note-entry:has(.kb-nt-date:empty) {
  grid-template-columns: minmax(0, 1fr);
}

@media (max-width: 575.98px) {
  .kb-note-entry {
    grid-template-columns: minmax(0, 1fr);
    row-gap: 0.12rem;
  }
  .kb-nt-date {
    text-align: start;
  }
}

/* A path reads top to bottom, not across a grid of unrelated cards. */
.kb-path-nav {
  display: flex;
  flex-wrap: wrap;
  justify-content: space-between;
  gap: 0.5rem 1.5rem;
  margin-block: 1rem;
  padding-block: 0.85rem;
  border-block: 1px solid var(--kb-border);
}

.kb-path-nav, .kb-path-position, .kb-path-start {
  font-size: 0.92rem;
}

.kb-path-position, .kb-path-outcome, .kb-path-steps p,
.kb-path-option summary span, .kb-path-steps small {
  color: var(--kb-muted);
}

.kb-path-main h3, h3.kb-path-more {
  margin: 1.25rem 0 0.45rem;
  font-size: 1.08rem;
}

.kb-path-outcome {
  margin: 0.4rem 0;
  max-width: 78ch;
  font-size: 0.95rem;
}

.kb-path-steps {
  margin: 0.65rem 0 1rem;
  padding-left: 1.65rem;
}

.kb-path-steps li {
  padding: 0.65rem 0 0.65rem 0.35rem;
  border-top: 1px solid var(--kb-border);
}

.kb-path-steps li::marker {
  color: var(--kb-muted);
  font-variant-numeric: tabular-nums;
}

.kb-path-steps a {
  display: flex;
  gap: 0.3rem 0.6rem;
  flex-wrap: wrap;
  align-items: baseline;
  font-weight: 550;
}

.kb-path-steps small {
  margin-left: auto;
  font-size: 0.8rem;
  font-weight: 400;
}

.kb-path-steps p {
  margin: 0.2rem 0 0;
  font-size: 0.9rem;
}

.kb-path-option {
  border-top: 1px solid var(--kb-border);
  margin: 0;
}

.kb-path-option summary {
  cursor: pointer;
  padding-block: 0.55rem;
  font-weight: 500;
}

.kb-path-option summary span {
  margin-inline-start: 0.5rem;
  font-size: 0.8rem;
}

/* Course pages and project roadmaps share a full-page Quarto layout. */
body:is(.kb-course-page, .kb-lesson-page, .kb-roadmap-page) main.content {
  width: 100%;
  max-width: 82rem;
  justify-self: center;
}

body:is(.kb-course-page, .kb-lesson-page, .kb-roadmap-page) #title-block-header {
  margin-bottom: 1rem;
}

body:is(.kb-course-page, .kb-lesson-page) main.content {
  max-width: 53rem;
  padding-inline: clamp(0rem, 3vw - 1rem, 1.75rem);
}

.kb-course-page #lessons {
  display: grid;
  grid-template-columns: minmax(0, 1fr) auto;
  margin-top: 2rem;
}

.kb-course-page #lessons > h2 {
  grid-column: 1;
  margin: 0;
  padding-bottom: 0.7rem;
  border: 0;
}

.kb-course-page #lessons > .kb-learning-course {
  grid-area: 1 / 2;
  margin: 0 0 0.7rem;
}

.kb-course-page #lessons > :not(h2, .kb-learning-course) {
  grid-column: 1 / -1;
  min-width: 0;
}

.kb-lesson-list {
  list-style: none;
  padding: 0;
  border-top: 1px solid var(--kb-border);
}

.kb-lesson-list-entry {
  display: grid;
  grid-template-columns: 2ch minmax(0, 1fr) auto;
  align-items: baseline;
  gap: 0.35rem 1rem;
  padding-block: 1.05rem;
  border-bottom: 1px solid var(--kb-border);
}

.kb-lesson-list-entry h3 {
  margin: 0;
  font-size: 1.07rem;
}

.kb-lesson-list-entry p {
  margin: 0.4rem 0 0;
  color: var(--kb-muted);
  font-size: 0.93rem;
}

.kb-lesson-list-number, .kb-lesson-list-meta, .kb-lesson-context span {
  color: var(--kb-muted);
  font-size: 0.82rem;
  font-variant-numeric: tabular-nums;
}

.kb-lesson-list-meta {
  display: flex;
  gap: 0.6rem;
}

.kb-lesson-list-done {
  color: var(--kb-link);
}

/* Individual lesson: the same reading rhythm as a long-form note. */
.kb-lesson-page main.content {
  line-height: 1.65;
  overflow-wrap: anywhere;
}

.kb-lesson-page :is(pre, .math.display, math[display="block"]) {
  max-width: 100%;
  overflow-x: auto;
}

.kb-lesson-context, .kb-lesson-sequence {
  display: flex;
  justify-content: space-between;
  flex-wrap: wrap;
  gap: 0.5rem 1.3rem;
  border-top: 1px solid var(--kb-border);
  padding-top: 0.85rem;
}

.kb-lesson-context {
  margin-bottom: 1.45rem;
  align-items: baseline;
  font-size: 0.93rem;
}

.kb-lesson-sequence {
  margin-block: 2rem;
}

.kb-lesson-sequence small {
  display: block;
  color: var(--kb-muted);
}

.kb-lesson-sequence :is([rel="next"], [rel="up"]) {
  margin-inline-start: auto;
  text-align: end;
}

.kb-lesson-check summary {
  color: var(--kb-link);
  cursor: pointer;
}

.kb-lesson-check summary + * {
  margin-top: 0.5rem;
}

@media (max-width: 560px) {
  .kb-lesson-list-entry {
    grid-template-columns: 2ch minmax(0, 1fr);
  }
  .kb-lesson-list-meta:not(:empty) { grid-column: 2; }
}

/* Project milestone tables */
.kb-course-table-scroll {
  max-width: 100%;
  overflow-x: auto;
  margin-block: 0.75rem 1rem;
}

.kb-course-table-scroll:focus-visible {
  outline: 2px solid var(--kb-accent);
  outline-offset: 2px;
}

.kb-course-table {
  width: 100%;
  min-width: 32rem;
  table-layout: fixed;
  border-collapse: collapse;
}

.kb-roadmap-table {
  min-width: 45rem;
}

.kb-course-table th,
.kb-course-table td {
  border-bottom: 1px solid var(--kb-border);
  padding-inline: 0.75rem;
}

.kb-course-table th {
  padding-block: 0.45rem;
  color: var(--kb-muted);
  text-align: start;
  font-size: 0.85rem;
  font-weight: 550;
}

.kb-course-table td {
  padding-block: 0.9rem;
  vertical-align: top;
  overflow-wrap: anywhere;
}

.kb-course-table tr > :not(:first-child) {
  border-inline-start: 1px solid var(--kb-border);
}

.kb-roadmap-table th.kb-roadmap-milestone {
  width: 23%;
}

.kb-roadmap-table th.kb-roadmap-resources {
  width: 22%;
}

.kb-roadmap-table .kb-roadmap-status {
  width: 6.75rem;
  text-align: center;
}

.kb-roadmap-table td.kb-roadmap-status {
  color: var(--kb-muted);
  font-size: 0.85rem;
}

.kb-roadmap-status img {
  display: inline-block;
  vertical-align: text-bottom;
}

.kb-course-lesson-title {
  display: grid;
  grid-template-columns: max-content minmax(0, 1fr);
  column-gap: 0.6rem;
  align-items: baseline;
  margin: 0 0 0.35rem;
  font-size: 1.1rem;
  font-weight: 550;
  line-height: 1.4;
  scroll-margin-block-start: 6.5rem;
}

.kb-course-lesson-title a {
  color: inherit;
  text-decoration: none;
}

.kb-course-lesson-title a:hover,
.kb-course-lesson-title a:focus-visible {
  text-decoration: underline;
}

.kb-course-lesson-number,
.kb-course-lesson-meta,
.kb-course-credits {
  color: var(--kb-muted);
  font-size: 0.8rem;
}

.kb-course-lesson-number {
  font-variant-numeric: tabular-nums;
}

.kb-course-table td > p,
.kb-course-table td > ul,
.kb-course-table td li > p,
.kb-roadmap-handout > p {
  margin-bottom: 0.45rem;
}

.kb-course-table td > :last-child,
.kb-course-table td li > :last-child,
.kb-roadmap-handout > :last-child {
  margin-bottom: 0;
}

.kb-course-table tr:has(.kb-course-lesson-title:target) > td {
  background-color: var(--kb-surface);
}

.kb-course-lesson-title:target a {
  text-decoration: underline;
}

@media (max-width: 575.98px) {
  .kb-course-table th,
  .kb-course-table td {
    padding-inline: 0.4rem;
  }
}

/* Ordinary collection inventories retain their scrollable tables. */
.kb-kind-pill {
  font-size: 0.75rem;
  color: var(--kb-muted);
  margin-left: 0.3rem;
  white-space: nowrap;
}

.kb-collection-table {
  max-width: 100%;
  overflow-x: auto;
}

.kb-collection-table table {
  min-width: 32rem;
  margin-top: 0.5rem;
}

.kb-collection-table th,
.kb-collection-table td {
  padding: 0.55rem 0.65rem;
  vertical-align: top;
}

.kb-collection-table th {
  white-space: nowrap;
}

.kb-collection-table td:first-child,
.kb-collection-table td:last-child {
  width: 1%;
  white-space: nowrap;
  font-variant-numeric: tabular-nums;
  font-size: 0.86rem;
  color: var(--kb-muted);
}

.kb-collection-table td:nth-child(2) {
  width: 34%;
  overflow-wrap: anywhere;
}

.kb-collection-table td:nth-child(3) {
  font-size: 0.92rem;
}

#quarto-margin-sidebar .quarto-margin-footer {
  margin-top: 1.25rem;
  padding-top: 1rem;
  border-top: 1px solid var(--kb-border);
}

#quarto-margin-sidebar .quarto-margin-footer p {
  margin: 0;
}

/* Native Quarto reports, notebook cells, and in-page navigation. */
.cell-output pre,
div.sourceCode {
  background: var(--kb-surface);
  border: 1px solid var(--kb-border);
  border-radius: var(--kb-radius);
}

code:not(.sourceCode) {
  background: var(--kb-surface);
  color: var(--kb-code-fg);
  border-radius: var(--kb-radius);
  padding: 0.08rem 0.22rem;
}

main .math.display {
  display: block;
  overflow-x: auto;
  overflow-y: hidden;
  max-width: 100%;
}

.table {
  --bs-table-bg: transparent;
  --bs-table-color: var(--kb-fg);
  --bs-table-border-color: var(--kb-border);
}

.table thead th {
  font-size: 0.88rem;
  font-weight: 550;
  color: var(--kb-muted);
}

blockquote {
  border-left: 2px solid var(--kb-border);
  color: var(--kb-muted);
  padding-left: 1rem;
}

#TOC .nav-link {
  font-size: 0.85rem;
  color: var(--kb-muted);
}

#TOC .nav-link:hover {
  color: var(--kb-link) !important;
}

#TOC .nav-link.active {
  color: var(--kb-accent-text) !important;
  border-left-color: var(--kb-accent);
}

/* Preserve the dark-mode treatment of light-background figures. */
main img[src$=".svg"] {
  background-color: #fff;
}

body.quarto-dark main img[src$=".svg"] {
  filter: invert(0.9) hue-rotate(180deg);
}
"""

LOFI_DARK_THEME_SCSS = _theme_scss(_DARK_COLORS)
LOFI_LIGHT_THEME_SCSS = _theme_scss(_LIGHT_COLORS)
LOFI_THEME_SCSS = LOFI_DARK_THEME_SCSS
