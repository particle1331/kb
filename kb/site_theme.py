"""Lo-fi dark and light mode Quarto theme assets (brand SVGs, SCSS themes, and toggle sync)."""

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
) -> str:
    """Render the shared inner HTML for a collection card (.kb-col-card)."""
    step_rows: list[str] = []
    for idx, item in enumerate(col.items[:max_steps], start=1):
        if item.kind == "note":
            item_title = note_titles.get(item.target_id, item.target_id)
            kind_html = ""
        elif item.kind == "project":
            item_title = project_titles.get(item.target_id, item.target_id)
            kind_html = '<span class="kb-col-step-kind">project</span>'
        else:
            item_title = item.target_id
            kind_html = f'<span class="kb-col-step-kind">{html.escape(item.kind)}</span>'
        step_rows.append(
            '<li class="kb-col-step">'
            f'<span class="kb-col-step-num">{idx:02d}</span>'
            f'<span class="kb-col-step-name">{html.escape(item_title)}</span>'
            f"{kind_html}"
            "</li>"
        )

    more_count = max(0, len(col.items) - max_steps)
    more_html = (
        '<li class="kb-col-more">'
        '<span class="kb-col-step-num">&hellip;</span>'
        f"<span>+{more_count} more</span>"
        "</li>"
        if more_count > 0
        else ""
    )
    steps_html = (
        f'<ol class="kb-col-steps">{"".join(step_rows)}{more_html}</ol>'
        if step_rows
        else ""
    )
    desc_html = (
        f'<div class="kb-col-desc listing-description">{html.escape(col.description)}</div>'
        if col.description
        else ""
    )
    tag_pills = "".join(f'<span class="kb-col-tag">{html.escape(t)}</span>' for t in col.tags)
    return (
        '<div class="kb-col-top">'
        f'<span class="kb-col-title listing-title">{html.escape(col.title)}</span>'
        f"{render_importance_hexes_svg(col.importance)}"
        "</div>"
        f"{desc_html}"
        f"{steps_html}"
        '<div class="kb-col-foot">'
        f'<div class="kb-col-tags listing-categories">{tag_pills}</div>'
        "</div>"
    )


def render_collection_card_html(
    col: Collection,
    note_titles: Mapping[str, str],
    project_titles: Mapping[str, str],
    *,
    href: str,
    max_steps: int = 4,
) -> str:
    """Render a full clickable collection card using the shared .kb-col-card component."""
    inner = render_collection_card_inner_html(
        col, note_titles, project_titles, max_steps=max_steps
    )
    return f'<a class="kb-col-card" href="{html.escape(href, quote=True)}">{inner}</a>'


BRAND_ICON_SVG = """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 34 26" width="34" height="26" fill="none" aria-hidden="true">
  <!-- 3x3 pointy-top Hex board tiles (dark theme) -->
  <polygon points="5.6,2 9.4,4.2 9.4,8.6 5.6,10.8 1.8,8.6 1.8,4.2" fill="#343b44" stroke="#010409" stroke-width="1.1" stroke-linejoin="miter"/>
  <polygon points="13.2,2 17,4.2 17,8.6 13.2,10.8 9.4,8.6 9.4,4.2" fill="#e95420" stroke="#010409" stroke-width="1.1" stroke-linejoin="miter"/>
  <polygon points="20.8,2 24.6,4.2 24.6,8.6 20.8,10.8 17,8.6 17,4.2" fill="#343b44" stroke="#010409" stroke-width="1.1" stroke-linejoin="miter"/>
  <polygon points="9.4,8.6 13.2,10.8 13.2,15.2 9.4,17.4 5.6,15.2 5.6,10.8" fill="#f0f6fc" stroke="#010409" stroke-width="1.1" stroke-linejoin="miter"/>
  <polygon points="17,8.6 20.8,10.8 20.8,15.2 17,17.4 13.2,15.2 13.2,10.8" fill="#e95420" stroke="#010409" stroke-width="1.1" stroke-linejoin="miter"/>
  <polygon points="24.6,8.6 28.4,10.8 28.4,15.2 24.6,17.4 20.8,15.2 20.8,10.8" fill="#f0f6fc" stroke="#010409" stroke-width="1.1" stroke-linejoin="miter"/>
  <polygon points="13.2,15.2 17,17.4 17,21.8 13.2,24 9.4,21.8 9.4,17.4" fill="#e95420" stroke="#010409" stroke-width="1.1" stroke-linejoin="miter"/>
  <polygon points="20.8,15.2 24.6,17.4 24.6,21.8 20.8,24 17,21.8 17,17.4" fill="#343b44" stroke="#010409" stroke-width="1.1" stroke-linejoin="miter"/>
  <polygon points="28.4,15.2 32.2,17.4 32.2,21.8 28.4,24 24.6,21.8 24.6,17.4" fill="#343b44" stroke="#010409" stroke-width="1.1" stroke-linejoin="miter"/>
  <!-- Opposing player edge rails (orange top/bottom, white left/right) -->
  <polyline points="1.8,4.2 5.6,2 9.4,4.2 13.2,2 17,4.2 20.8,2 24.6,4.2" stroke="#e95420" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round"/>
  <polyline points="9.4,21.8 13.2,24 17,21.8 20.8,24 24.6,21.8 28.4,24 32.2,21.8" stroke="#e95420" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round"/>
  <polyline points="1.8,4.2 1.8,8.6 5.6,10.8 5.6,15.2 9.4,17.4 9.4,21.8" stroke="#f0f6fc" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round"/>
  <polyline points="24.6,4.2 24.6,8.6 28.4,10.8 28.4,15.2 32.2,17.4 32.2,21.8" stroke="#f0f6fc" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round"/>
</svg>
"""

BRAND_ICON_LIGHT_SVG = """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 34 26" width="34" height="26" fill="none" aria-hidden="true">
  <!-- 3x3 pointy-top Hex board tiles (light theme) -->
  <polygon points="5.6,2 9.4,4.2 9.4,8.6 5.6,10.8 1.8,8.6 1.8,4.2" fill="#d8dee4" stroke="#ffffff" stroke-width="1.1" stroke-linejoin="miter"/>
  <polygon points="13.2,2 17,4.2 17,8.6 13.2,10.8 9.4,8.6 9.4,4.2" fill="#e95420" stroke="#ffffff" stroke-width="1.1" stroke-linejoin="miter"/>
  <polygon points="20.8,2 24.6,4.2 24.6,8.6 20.8,10.8 17,8.6 17,4.2" fill="#d8dee4" stroke="#ffffff" stroke-width="1.1" stroke-linejoin="miter"/>
  <polygon points="9.4,8.6 13.2,10.8 13.2,15.2 9.4,17.4 5.6,15.2 5.6,10.8" fill="#1f2328" stroke="#ffffff" stroke-width="1.1" stroke-linejoin="miter"/>
  <polygon points="17,8.6 20.8,10.8 20.8,15.2 17,17.4 13.2,15.2 13.2,10.8" fill="#e95420" stroke="#ffffff" stroke-width="1.1" stroke-linejoin="miter"/>
  <polygon points="24.6,8.6 28.4,10.8 28.4,15.2 24.6,17.4 20.8,15.2 20.8,10.8" fill="#1f2328" stroke="#ffffff" stroke-width="1.1" stroke-linejoin="miter"/>
  <polygon points="13.2,15.2 17,17.4 17,21.8 13.2,24 9.4,21.8 9.4,17.4" fill="#e95420" stroke="#ffffff" stroke-width="1.1" stroke-linejoin="miter"/>
  <polygon points="20.8,15.2 24.6,17.4 24.6,21.8 20.8,24 17,21.8 17,17.4" fill="#d8dee4" stroke="#ffffff" stroke-width="1.1" stroke-linejoin="miter"/>
  <polygon points="28.4,15.2 32.2,17.4 32.2,21.8 28.4,24 24.6,21.8 24.6,17.4" fill="#d8dee4" stroke="#ffffff" stroke-width="1.1" stroke-linejoin="miter"/>
  <!-- Opposing player edge rails (orange top/bottom, dark ink left/right) -->
  <polyline points="1.8,4.2 5.6,2 9.4,4.2 13.2,2 17,4.2 20.8,2 24.6,4.2" stroke="#e95420" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round"/>
  <polyline points="9.4,21.8 13.2,24 17,21.8 20.8,24 24.6,21.8 28.4,24 32.2,21.8" stroke="#e95420" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round"/>
  <polyline points="1.8,4.2 1.8,8.6 5.6,10.8 5.6,15.2 9.4,17.4 9.4,21.8" stroke="#1f2328" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round"/>
  <polyline points="24.6,4.2 24.6,8.6 28.4,10.8 28.4,15.2 32.2,17.4 32.2,21.8" stroke="#1f2328" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round"/>
</svg>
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
    const label = isDark ? "Switch to light mode" : "Switch to dark mode";
    document.querySelectorAll(".quarto-color-scheme-toggle").forEach((el) => {
      el.setAttribute("title", label);
      el.setAttribute("aria-label", label);
      el.setAttribute("aria-pressed", String(!isDark));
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
  }

  const stored = readStoredScheme();
  if (stored && stored !== currentMode() && typeof window.quartoToggleColorScheme === "function") {
    window.quartoToggleColorScheme();
  } else {
    syncToggleMeta();
  }

  window.addEventListener("DOMContentLoaded", syncToggleMeta);
  window.addEventListener("storage", function (ev) {
    if (ev.key !== STORAGE_KEY && ev.key !== QUARTO_KEY) return;
    const next = readStoredScheme();
    if (next && next !== currentMode() && typeof window.quartoToggleColorScheme === "function") {
      window.quartoToggleColorScheme();
    }
  });

  // Collapsible docked Notes topics sidebar (desktop) with borderless floating burger toggle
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
      '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">' +
      '<line x1="3" y1="6" x2="21" y2="6"/>' +
      '<line x1="3" y1="12" x2="21" y2="12"/>' +
      '<line x1="3" y1="18" x2="21" y2="18"/>' +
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
  const navbarTools = document.querySelector("#quarto-header .navbar .quarto-navbar-tools");
  if (wikiTarget && navbarTools && !navbarTools.querySelector(".kb-wikilink-badge")) {
    const wikilinkSyntax = "[[" + wikiTarget + "]]";
    const wrap = document.createElement("span");
    wrap.className = "kb-wikilink-wrap";

    const status = document.createElement("span");
    status.className = "kb-wikilink-status";
    status.setAttribute("role", "status");
    status.setAttribute("aria-live", "polite");
    status.setAttribute("aria-hidden", "true");
    status.textContent = "copied!";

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
      status.setAttribute("aria-hidden", "false");
      if (resetTimer) window.clearTimeout(resetTimer);
      resetTimer = window.setTimeout(function () {
        wrap.classList.remove("is-copied");
        badge.classList.remove("is-copied");
        status.setAttribute("aria-hidden", "true");
      }, 1400);
    }

    function fallbackCopy(text) {
      try {
        const ta = document.createElement("textarea");
        ta.value = text;
        ta.setAttribute("readonly", "");
        ta.style.position = "fixed";
        ta.style.opacity = "0";
        document.body.appendChild(ta);
        ta.select();
        document.execCommand("copy");
        document.body.removeChild(ta);
        markCopied();
      } catch (e) {}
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

_LOFI_DARK_DEFAULTS_SCSS = r"""/*-- scss:defaults --*/

$body-bg: #0d1117;
$body-color: #e6edf3;
$headings-color: #f0f6fc;
$text-muted: #8b949e;

$primary: #e95420;
$secondary: #8b949e;
$link-color: #58a6ff;
$link-hover-color: #79c0ff;
$link-decoration: none;
$link-hover-decoration: underline;

$border-color: #30363d;
$border-radius: 3px;
$border-radius-sm: 2px;
$border-radius-lg: 4px;

$navbar-bg: #010409;
$navbar-fg: #0d1117;
$navbar-hl: #ffffff;

$sidebar-bg: #0d1117;
$sidebar-fg: #8b949e;
$sidebar-hl: #f27a4d;

$footer-bg: #010409;
$footer-fg: #6e7681;

$card-bg: #161b22;
$card-border-color: #30363d;
$card-cap-bg: #161b22;

$input-bg: #010409;
$input-color: #e6edf3;
$input-border-color: #30363d;
$input-focus-bg: #010409;
$input-focus-color: #f0f6fc;
$input-focus-border-color: #e95420;

$code-bg: #161b22;
$code-color: #f28c63;
$code-block-bg: #161b22;
$code-block-border-left: #30363d;

$callout-color-note: #58a6ff;
$callout-color-tip: #3fb950;
$callout-color-warning: #d29922;
$callout-color-important: #e95420;

$font-family-sans-serif: -apple-system, BlinkMacSystemFont, "Segoe UI", "Noto Sans", Helvetica, Arial, sans-serif, "Apple Color Emoji", "Segoe UI Emoji";
$font-family-monospace: "Ubuntu Mono", "IBM Plex Mono", "JetBrains Mono", ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace;
$font-size-root: 15px;
$headings-font-weight: 600;

/*-- scss:rules --*/

:root {
  --kb-bg: #0d1117;
  --kb-header: #010409;
  --kb-surface: #161b22;
  --kb-surface-2: #21262d;
  --kb-inset: #010409;
  --kb-border: #30363d;
  --kb-border-dashed: #3d444d;
  --kb-border-strong: #484f58;
  --kb-fg: #e6edf3;
  --kb-fg-strong: #f0f6fc;
  --kb-muted: #8b949e;
  --kb-dim: #6e7681;
  --kb-accent: #e95420;
  --kb-accent-hi: #f27a4d;
  --kb-accent-soft: rgba(233, 84, 32, 0.14);
  --kb-code-fg: #f28c63;
  --kb-link: #58a6ff;
  --kb-link-hover: #79c0ff;
  --kb-tag-bg: rgba(56, 139, 253, 0.13);
  --kb-tag-bg-hover: rgba(56, 139, 253, 0.24);
  --kb-tag-fg: #79b8ff;
  --kb-tag-fg-hover: #a5d6ff;
  --kb-badge-note-border: #3d444d;
  --kb-badge-note-fg: #b1bac4;
  --kb-badge-project-border: #484f58;
  --kb-badge-project-fg: #8b949e;
  --kb-badge-collection-border: #484f58;
  --kb-badge-collection-fg: #e6edf3;
  --kb-invert-bg: #f0f6fc;
  --kb-invert-fg: #0d1117;
  --kb-radius-xs: 2px;
  --kb-radius: 3px;
  --kb-radius-md: 4px;
  --kb-mono: "Ubuntu Mono", "IBM Plex Mono", "JetBrains Mono", ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace;
  --kb-sans: -apple-system, BlinkMacSystemFont, "Segoe UI", "Noto Sans", Helvetica, Arial, sans-serif, "Apple Color Emoji", "Segoe UI Emoji";
}
"""

_LOFI_LIGHT_DEFAULTS_SCSS = r"""/*-- scss:defaults --*/

$body-bg: #ffffff;
$body-color: #1f2328;
$headings-color: #0d1117;
$text-muted: #57606a;

$primary: #e95420;
$secondary: #57606a;
$link-color: #0969da;
$link-hover-color: #0550ae;
$link-decoration: none;
$link-hover-decoration: underline;

$border-color: #d0d7de;
$border-radius: 3px;
$border-radius-sm: 2px;
$border-radius-lg: 4px;

$navbar-bg: #f6f8fa;
$navbar-fg: #1f2328;
$navbar-hl: #e95420;

$sidebar-bg: #ffffff;
$sidebar-fg: #57606a;
$sidebar-hl: #c84314;

$footer-bg: #f6f8fa;
$footer-fg: #6e7781;

$card-bg: #f6f8fa;
$card-border-color: #d0d7de;
$card-cap-bg: #f6f8fa;

$input-bg: #f6f8fa;
$input-color: #1f2328;
$input-border-color: #d0d7de;
$input-focus-bg: #ffffff;
$input-focus-color: #0d1117;
$input-focus-border-color: #e95420;

$code-bg: #f6f8fa;
$code-color: #b83b12;
$code-block-bg: #f6f8fa;
$code-block-border-left: #d0d7de;

$callout-color-note: #0969da;
$callout-color-tip: #1a7f37;
$callout-color-warning: #9a6700;
$callout-color-important: #e95420;

$font-family-sans-serif: -apple-system, BlinkMacSystemFont, "Segoe UI", "Noto Sans", Helvetica, Arial, sans-serif, "Apple Color Emoji", "Segoe UI Emoji";
$font-family-monospace: "Ubuntu Mono", "IBM Plex Mono", "JetBrains Mono", ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace;
$font-size-root: 15px;
$headings-font-weight: 600;

/*-- scss:rules --*/

:root {
  --kb-bg: #ffffff;
  --kb-header: #f6f8fa;
  --kb-surface: #f6f8fa;
  --kb-surface-2: #eaeef2;
  --kb-inset: #f6f8fa;
  --kb-border: #d0d7de;
  --kb-border-dashed: #afb8c1;
  --kb-border-strong: #8c959f;
  --kb-fg: #1f2328;
  --kb-fg-strong: #0d1117;
  --kb-muted: #57606a;
  --kb-dim: #6e7781;
  --kb-accent: #e95420;
  --kb-accent-hi: #c84314;
  --kb-accent-soft: rgba(233, 84, 32, 0.10);
  --kb-code-fg: #b83b12;
  --kb-link: #0969da;
  --kb-link-hover: #0550ae;
  --kb-tag-bg: rgba(9, 105, 218, 0.10);
  --kb-tag-bg-hover: rgba(9, 105, 218, 0.18);
  --kb-tag-fg: #0969da;
  --kb-tag-fg-hover: #0550ae;
  --kb-badge-note-border: #afb8c1;
  --kb-badge-note-fg: #57606a;
  --kb-badge-project-border: #8c959f;
  --kb-badge-project-fg: #57606a;
  --kb-badge-collection-border: #8c959f;
  --kb-badge-collection-fg: #1f2328;
  --kb-invert-bg: #1f2328;
  --kb-invert-fg: #ffffff;
  --kb-radius-xs: 2px;
  --kb-radius: 3px;
  --kb-radius-md: 4px;
  --kb-mono: "Ubuntu Mono", "IBM Plex Mono", "JetBrains Mono", ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace;
  --kb-sans: -apple-system, BlinkMacSystemFont, "Segoe UI", "Noto Sans", Helvetica, Arial, sans-serif, "Apple Color Emoji", "Segoe UI Emoji";
}
"""

_LOFI_SHARED_RULES_SCSS = r"""
body {
  background-color: var(--kb-bg);
  color: var(--kb-fg);
  font-family: var(--kb-sans);
  -webkit-font-smoothing: antialiased;
}

/* Sharp lo-fi navbar with white-box links by default */
.navbar {
  background-color: var(--kb-header) !important;
  border-bottom: 1px solid var(--kb-border);
  padding-top: 0.75rem;
  padding-bottom: 0.75rem;
  box-shadow: none !important;
}

.navbar .navbar-brand,
.navbar .navbar-brand.navbar-brand-logo {
  display: inline-flex;
  align-items: center;
  padding: 0;
  margin-right: 0;
}

.navbar .navbar-brand-container {
  display: inline-flex;
  align-items: center;
  gap: 0.66rem;
}

.navbar .navbar-brand .navbar-title {
  font-family: var(--kb-mono);
  font-size: 1.155rem;
  font-weight: 540;
  letter-spacing: 0.04em;
  text-transform: lowercase;
  color: var(--kb-fg-strong) !important;
  transition: color 0.12s ease;
}

.navbar .navbar-brand:hover .navbar-title,
.navbar .navbar-brand-container:hover .navbar-title {
  color: var(--kb-accent-hi) !important;
}

@media (min-width: 992px) {
  .navbar .navbar-container > .navbar-brand-container {
    margin-right: 2rem !important;
  }
}

@media (max-width: 991.98px) {
  .navbar .navbar-collapse {
    margin-top: 0.75rem;
  }
}

.navbar-brand .navbar-logo {
  max-height: 33px;
  height: 33px;
  width: auto;
  padding-right: 0;
  transition: transform 0.12s ease, opacity 0.12s ease;
}

.navbar-brand:hover .navbar-logo {
  transform: scale(1.04);
  opacity: 0.92;
}

.navbar .navbar-nav {
  gap: 0.75rem;
}

.navbar .navbar-nav .nav-link {
  font-family: var(--kb-mono);
  font-size: 0.88rem;
  font-weight: 700;
  letter-spacing: 0.02em;
  text-transform: lowercase;
  color: var(--kb-invert-fg) !important;
  background-color: var(--kb-invert-bg);
  border: 1px solid var(--kb-invert-bg);
  padding: 0.32rem 0.9rem;
  border-radius: 0;
  transition: color 0.1s ease, background-color 0.1s ease, border-color 0.1s ease;
}

.navbar .navbar-nav .nav-link:hover {
  color: var(--kb-fg-strong) !important;
  background-color: var(--kb-surface-2);
  border-color: var(--kb-border-strong);
  text-decoration: none;
}

.navbar .navbar-nav .nav-link.active {
  color: #ffffff !important;
  background-color: var(--kb-accent);
  border-color: var(--kb-accent);
}

.navbar .navbar-nav .nav-link.active:hover {
  background-color: var(--kb-accent-hi);
  border-color: var(--kb-border-strong);
}

/* Navbar light/dark color-scheme toggle icon (sun in dark mode, moon in light mode) */
.navbar .quarto-navbar-tools {
  display: inline-flex;
  align-items: center;
  gap: 0.45rem;
}

.navbar .quarto-navbar-tools .kb-wikilink-wrap {
  position: relative;
  display: inline-flex;
  align-items: center;
  -webkit-user-select: none;
  user-select: none;
}

.navbar .quarto-navbar-tools .kb-wikilink-status {
  position: absolute;
  right: calc(100% + 0.5rem);
  top: 50%;
  transform: translateY(-50%);
  font-family: var(--kb-mono);
  font-size: 0.74rem;
  line-height: 1;
  color: var(--kb-muted);
  white-space: nowrap;
  pointer-events: none;
  -webkit-user-select: none;
  user-select: none;
  opacity: 0;
  transition: opacity 0.14s ease;
}

.navbar .quarto-navbar-tools .kb-wikilink-wrap.is-copied .kb-wikilink-status {
  opacity: 1;
}

.navbar .quarto-navbar-tools .kb-wikilink-badge {
  display: inline-flex;
  align-items: center;
  max-width: min(40vw, 24rem);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  font-family: var(--kb-mono);
  font-size: 0.78rem;
  font-weight: 400;
  line-height: 1.3;
  letter-spacing: 0.01em;
  color: var(--kb-fg);
  background-color: var(--kb-bg);
  border: 1px solid var(--kb-border);
  border-radius: var(--kb-radius);
  padding: 0.18rem 0.52rem;
  cursor: pointer;
  -webkit-user-select: none;
  user-select: none;
  transition: border-color 0.12s ease, background-color 0.12s ease, color 0.12s ease;
}

.navbar .quarto-navbar-tools .kb-wikilink-badge:hover,
.navbar .quarto-navbar-tools .kb-wikilink-badge:focus-visible {
  color: var(--kb-fg-strong);
  background-color: var(--kb-surface);
  border-color: var(--kb-border-strong);
  outline: none;
}

.navbar .quarto-navbar-tools .kb-wikilink-wrap.is-copied .kb-wikilink-badge,
.navbar .quarto-navbar-tools .kb-wikilink-badge.is-copied {
  color: var(--kb-accent-hi);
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
  transition: color 0.12s ease, background-color 0.12s ease;
}

.navbar .quarto-color-scheme-toggle:hover,
.navbar .quarto-color-scheme-toggle:focus-visible {
  color: var(--kb-fg-strong) !important;
  background-color: var(--kb-surface-2);
}

.navbar .quarto-color-scheme-toggle .bi {
  display: inline-flex;
  align-items: center;
  justify-content: center;
}

.navbar .quarto-color-scheme-toggle .bi::before {
  width: 1.12rem;
  height: 1.12rem;
  background-image: none !important;
  background-color: currentColor;
  -webkit-mask-repeat: no-repeat;
  mask-repeat: no-repeat;
  -webkit-mask-position: center;
  mask-position: center;
  -webkit-mask-size: 1.12rem 1.12rem;
  mask-size: 1.12rem 1.12rem;
}

/* Light mode active -> show moon icon to switch to dark */
.navbar .quarto-color-scheme-toggle:not(.alternate) .bi::before {
  -webkit-mask-image: url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 24 24' fill='none' stroke='%23000' stroke-width='2' stroke-linecap='round' stroke-linejoin='round'%3E%3Cpath d='M21 12.79A9 9 0 1 1 11.21 3 7 7 0 0 0 21 12.79z'/%3E%3C/svg%3E");
  mask-image: url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 24 24' fill='none' stroke='%23000' stroke-width='2' stroke-linecap='round' stroke-linejoin='round'%3E%3Cpath d='M21 12.79A9 9 0 1 1 11.21 3 7 7 0 0 0 21 12.79z'/%3E%3C/svg%3E");
}

/* Dark mode active -> show sun icon to switch to light */
.navbar .quarto-color-scheme-toggle.alternate .bi::before {
  -webkit-mask-image: url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 24 24' fill='none' stroke='%23000' stroke-width='2' stroke-linecap='round' stroke-linejoin='round'%3E%3Ccircle cx='12' cy='12' r='4'/%3E%3Cpath d='M12 2v2M12 20v2M4.93 4.93l1.41 1.41M17.66 17.66l1.41 1.41M2 12h2M20 12h2M6.34 17.66l-1.41 1.41M19.07 4.93l-1.41 1.41'/%3E%3C/svg%3E");
  mask-image: url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 24 24' fill='none' stroke='%23000' stroke-width='2' stroke-linecap='round' stroke-linejoin='round'%3E%3Ccircle cx='12' cy='12' r='4'/%3E%3Cpath d='M12 2v2M12 20v2M4.93 4.93l1.41 1.41M17.66 17.66l1.41 1.41M2 12h2M20 12h2M6.34 17.66l-1.41 1.41M19.07 4.93l-1.41 1.41'/%3E%3C/svg%3E");
}

/* Docked Notes sidebar */
#quarto-sidebar {
  background-color: var(--kb-bg);
  border-right: 1px solid var(--kb-border);
}

#quarto-sidebar .sidebar-title {
  font-family: var(--kb-mono);
  font-size: 0.9rem;
  text-transform: lowercase;
  letter-spacing: 0.03em;
  color: var(--kb-fg-strong);
}

#quarto-sidebar .sidebar-item-section .sidebar-section-title,
#quarto-sidebar .sidebar-item-section > .sidebar-item-container .sidebar-item-text {
  font-family: var(--kb-mono);
  font-size: 0.78rem;
  text-transform: lowercase;
  letter-spacing: 0.04em;
  color: var(--kb-dim);
}

#quarto-sidebar .sidebar-link {
  font-family: var(--kb-mono);
  font-size: 0.85rem;
  color: var(--kb-muted);
}

#quarto-sidebar .sidebar-link:hover {
  color: var(--kb-fg-strong);
}

#quarto-sidebar .sidebar-link.active {
  color: var(--kb-accent-hi);
}

/* Collapsible Notes topics sidebar toggle (borderless floating burger icon) */
.kb-sidebar-toggle {
  display: none;
}

@media (min-width: 992px) {
  .kb-sidebar-toggle {
    position: fixed;
    top: 56px;
    left: 14px;
    z-index: 20;
    display: inline-flex;
    align-items: center;
    justify-content: center;
    width: 2rem;
    height: 2rem;
    margin-top: 0.75rem;
    padding: 0;
    border: none;
    outline: none;
    background: transparent;
    box-shadow: none;
    color: var(--kb-muted);
    cursor: pointer;
    transition: color 0.12s ease, top 0.2s ease;
  }

  .kb-sidebar-toggle:hover {
    color: var(--kb-fg-strong);
    background: transparent;
    border: none;
  }

  .kb-sidebar-toggle:focus-visible {
    color: var(--kb-fg-strong);
    outline: 1px solid var(--kb-accent);
    outline-offset: 2px;
    border-radius: var(--kb-radius-xs);
  }

  .kb-sidebar-toggle.notransition {
    transition: none !important;
  }

  body.docked:not(.kb-sidebar-collapsed) .kb-sidebar-toggle {
    background: var(--kb-bg);
  }

  body.docked #quarto-sidebar {
    padding-top: 3.1rem;
  }

  body.docked #quarto-sidebar .sidebar-menu-container {
    padding-top: 0.35rem;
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

@media print {
  .kb-sidebar-toggle {
    display: none !important;
  }
}

/* Editorial typography */
h1, h2, h3, h4, .title {
  color: var(--kb-fg-strong);
  letter-spacing: -0.02em;
}

#title-block-header .title {
  font-family: var(--kb-mono);
  font-weight: 500;
  font-size: 2rem;
  letter-spacing: -0.025em;
}

body.kb-section-index #title-block-header h1.title {
  font-weight: 700;
}

#title-block-header .subtitle,
#title-block-header .description {
  font-family: var(--kb-sans);
  color: var(--kb-muted);
  font-size: 0.96rem;
  line-height: 1.5;
  margin-top: 0.5rem;
}

body.kb-section-index #title-block-header .subtitle,
body.kb-section-index #title-block-header .description {
  font-family: var(--kb-mono);
  font-size: 0.88rem;
}

main h2 {
  border-bottom: 1px solid var(--kb-border);
  padding-bottom: 0.35rem;
  margin-top: 2.2rem;
  font-size: 1.32rem;
  letter-spacing: -0.02em;
}

/* Listing pages (notes, projects, collections) */
.listing-actions-group {
  display: flex;
  align-items: center;
  gap: 8px;
}

.listing-actions-group .quarto-listing-sort {
  flex: 0 0 auto;
  width: auto;
}

.listing-actions-group .quarto-listing-filter {
  flex: 1 1 0% !important;
  width: auto !important;
  max-width: none !important;
  margin-left: 0 !important;
}

.quarto-listing-filter .input-group-text,
.quarto-listing-sort .input-group-text,
.quarto-listing-filter input,
.quarto-listing-sort select {
  background-color: var(--kb-inset) !important;
  border-color: var(--kb-border-strong) !important;
  color: var(--kb-fg) !important;
  font-family: var(--kb-mono);
  font-size: 0.84rem;
}

.quarto-listing-filter .input-group-text,
.quarto-listing-sort .input-group-text {
  border-radius: var(--kb-radius) 0 0 var(--kb-radius) !important;
}

.quarto-listing-filter input,
.quarto-listing-sort select {
  border-radius: 0 var(--kb-radius) var(--kb-radius) 0 !important;
}

.quarto-listing-filter input:focus,
.quarto-listing-sort select:focus {
  border-color: var(--kb-accent) !important;
  box-shadow: none !important;
}

.quarto-grid-item {
  background-color: var(--kb-bg) !important;
  border: 2px solid var(--kb-border) !important;
  border-radius: var(--kb-radius-md) !important;
  overflow: hidden;
  box-shadow: none !important;
  transition: border-color 0.12s ease, background-color 0.12s ease;
}

.quarto-grid-item:hover {
  border-color: var(--kb-border-strong) !important;
  background-color: var(--kb-surface) !important;
}

.quarto-grid-item .card-body {
  display: flex;
  flex-direction: column;
}

.quarto-grid-item .card-title {
  order: 1;
  color: var(--kb-fg-strong);
  font-family: var(--kb-sans);
  font-weight: 600;
  font-size: 1.02rem;
  line-height: 1.32;
  letter-spacing: -0.01em;
  margin-bottom: 0.55rem;
}

.quarto-grid-item .card-text,
.quarto-grid-item .listing-description {
  order: 2;
  flex-grow: 1;
  margin-bottom: 0.65rem;
  color: var(--kb-muted);
  font-size: 0.88rem;
  line-height: 1.5;
}

.quarto-grid-item .listing-categories {
  order: 3;
  margin-top: 0;
  margin-bottom: 0;
  padding-bottom: 0;
}

.quarto-grid-item .card-attribution {
  order: 4;
  flex-grow: 0;
  margin-top: 0.55rem;
  margin-bottom: 0;
  padding-top: 0.4rem;
  border-top: 1px solid var(--kb-border);
  font-family: var(--kb-mono);
  font-size: 0.75rem;
  color: var(--kb-dim);
}

.quarto-grid-item p.card-img-top {
  background-color: var(--kb-inset);
  border-bottom: 1px solid var(--kb-border);
  padding: 6px;
}

/* Unified tag pills across Home, Notes, Projects, Collections, and detail pages */
.kb-tags,
.kb-nt-tags,
.kb-col-tags,
.kb-project-tags,
.quarto-grid-item .listing-categories,
.quarto-title .quarto-categories {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 6px;
}

.quarto-title .quarto-categories {
  margin-top: 0.55rem;
  margin-bottom: 0;
  padding-bottom: 0;
}

.kb-tag,
.kb-nt-tag,
.kb-col-tag,
.kb-project-tag,
.quarto-grid-item .listing-categories .listing-category,
.quarto-title .quarto-categories .quarto-category {
  display: inline-flex;
  align-items: center;
  font-family: var(--kb-sans);
  font-size: 0.7rem;
  font-weight: 500;
  line-height: 1.25;
  letter-spacing: 0.01em;
  text-transform: lowercase;
  color: var(--kb-tag-fg);
  background-color: var(--kb-tag-bg);
  border: none;
  border-radius: 9999px;
  padding: 0.16rem 0.58rem;
  margin: 0;
  opacity: 1;
  white-space: nowrap;
  text-decoration: none;
  transition: background-color 0.12s ease, color 0.12s ease;
}

.quarto-grid-item .listing-categories .listing-category:hover {
  background-color: var(--kb-tag-bg-hover);
  color: var(--kb-tag-fg-hover);
}

.quarto-listing-category .category {
  font-family: var(--kb-mono);
  font-size: 0.84rem;
  text-transform: lowercase;
  color: var(--kb-muted);
}

.quarto-listing-category .category.active,
.quarto-listing-category .category:hover {
  color: var(--kb-accent-hi);
}

.quarto-listing-category-title {
  font-family: var(--kb-mono);
  font-size: 0.82rem;
  text-transform: lowercase;
  color: var(--kb-dim);
}

/* Projects listing page — horizontal cards with thumbnail on left */
.kb-project-list {
  display: flex;
  flex-direction: column;
  gap: 16px;
  margin-top: 0.75rem;
}

.kb-project-card {
  display: grid;
  grid-template-columns: 280px minmax(0, 1fr);
  align-items: stretch;
  background-color: var(--kb-inset);
  border: 2px solid var(--kb-border);
  border-radius: var(--kb-radius-md);
  overflow: hidden;
  text-decoration: none !important;
  color: inherit !important;
  transition: border-color 0.12s ease, background-color 0.12s ease;
}

.kb-project-card.kb-project-card--no-thumb {
  grid-template-columns: minmax(0, 1fr);
}

.kb-project-card:hover {
  border-color: var(--kb-border-strong);
  background-color: var(--kb-surface);
  text-decoration: none !important;
}

.kb-project-media {
  display: flex;
  align-items: center;
  justify-content: center;
  background-color: var(--kb-inset);
  border-right: 1px solid var(--kb-border);
  padding: 6px;
  overflow: hidden;
}

.kb-project-thumb {
  width: 100%;
  height: 150px;
  object-fit: contain;
  display: block;
  background-color: #ffffff;
  border-radius: var(--kb-radius-xs);
}

.kb-project-body {
  display: flex;
  flex-direction: column;
  gap: 8px;
  padding: 16px 20px;
  min-width: 0;
}

.kb-project-title {
  color: var(--kb-fg-strong);
  font-family: var(--kb-sans);
  font-weight: 600;
  font-size: 1.06rem;
  line-height: 1.32;
  letter-spacing: -0.015em;
}

.kb-project-desc {
  flex: 1;
  color: var(--kb-muted);
  font-size: 0.89rem;
  line-height: 1.54;
}

.kb-project-foot {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  flex-wrap: wrap;
  margin-top: auto;
  padding-top: 8px;
  border-top: 1px solid var(--kb-border);
}

.kb-project-date {
  font-family: var(--kb-mono);
  font-size: 0.76rem;
  color: var(--kb-dim);
  white-space: nowrap;
  margin-left: auto;
}

@media (max-width: 720px) {
  .kb-project-card {
    grid-template-columns: minmax(0, 1fr);
  }

  .kb-project-media {
    border-right: none;
    border-bottom: 1px solid var(--kb-border);
  }
}

/* Collection importance 3-hex indicator (Home & Collections cards) */
.kb-importance {
  display: inline-flex;
  align-items: center;
  flex-shrink: 0;
  margin-top: 2px;
  line-height: 0;
}

.kb-importance-hexes {
  display: block;
}

/* Collections listing page — 3-column grid matching Home recessed study-path cards */
.kb-collection-grid {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: 16px;
  margin-top: 0.75rem;
}

@media (max-width: 960px) {
  .kb-collection-grid {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }
}

@media (max-width: 640px) {
  .kb-collection-grid {
    grid-template-columns: minmax(0, 1fr);
  }
}

.kb-col-card {
  display: flex;
  flex-direction: column;
  gap: 8px;
  padding: 16px 18px;
  background: var(--kb-inset);
  border: 1px solid var(--kb-border);
  border-radius: 0;
  text-decoration: none !important;
  color: inherit !important;
  transition: border-color 0.12s ease, background-color 0.12s ease;
}

.kb-col-card:hover {
  border-color: var(--kb-border-strong);
  background: var(--kb-surface);
  text-decoration: none !important;
}

.kb-col-top {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 10px;
}

.kb-col-title {
  font-weight: 600;
  font-size: 0.98rem;
  letter-spacing: -0.01em;
  color: var(--kb-fg-strong);
}

.kb-col-desc {
  font-size: 0.83rem;
  color: var(--kb-muted);
  line-height: 1.48;
}

.kb-col-steps {
  list-style: none;
  margin: 4px 0 0;
  padding: 8px 0 0;
  border-top: 1px dashed var(--kb-surface-2);
  display: flex;
  flex-direction: column;
  gap: 5px;
}

.kb-col-step {
  display: flex;
  align-items: baseline;
  gap: 8px;
  font-size: 0.8rem;
  line-height: 1.35;
  color: var(--kb-fg);
}

.kb-col-step-num {
  font-family: var(--kb-mono);
  font-size: 0.7rem;
  color: var(--kb-dim);
  flex-shrink: 0;
}

.kb-col-step-name {
  min-width: 0;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.kb-col-step-kind {
  font-family: var(--kb-mono);
  font-size: 0.68rem;
  color: var(--kb-dim);
  margin-left: auto;
  flex-shrink: 0;
}

.kb-col-more {
  display: flex;
  align-items: baseline;
  gap: 8px;
  font-family: var(--kb-mono);
  font-size: 0.72rem;
  color: var(--kb-dim);
  padding-top: 1px;
}

.kb-col-more .kb-col-step-num {
  color: var(--kb-dim);
}

.kb-col-foot {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  margin-top: auto;
  padding-top: 8px;
  flex-wrap: wrap;
}

/* Individual collection detail page — Markdown study-path table & project box */
.kb-kind-pill {
  display: inline-block;
  font-family: var(--kb-mono);
  font-size: 0.68rem;
  font-weight: 600;
  line-height: 1.2;
  letter-spacing: 0.03em;
  text-transform: lowercase;
  color: var(--kb-muted);
  background-color: var(--kb-inset);
  border: 1px solid var(--kb-border-strong);
  border-radius: var(--kb-radius);
  padding: 0.08rem 0.4rem;
  margin-left: 0.4rem;
  vertical-align: 0.06em;
  white-space: nowrap;
}

.kb-collection-table table {
  width: 100%;
  border-collapse: collapse;
  margin-top: 0.5rem;
}

.kb-collection-table thead th {
  font-family: var(--kb-mono);
  font-size: 0.78rem;
  font-weight: 500;
  text-transform: lowercase;
  letter-spacing: 0.03em;
  color: var(--kb-fg-strong);
  padding: 10px 12px;
  border-top: 1px solid var(--kb-border);
  border-bottom: 1px solid var(--kb-border-strong) !important;
  white-space: nowrap;
}

.kb-collection-table tbody tr {
  border-bottom: 1px solid var(--kb-border);
  transition: background-color 0.1s ease;
}

.kb-collection-table tbody tr:hover {
  background-color: var(--kb-surface);
}

.kb-collection-table tbody td {
  padding: 12px;
  vertical-align: top;
  background-color: transparent !important;
}

.kb-collection-table tbody td:first-child {
  font-family: var(--kb-mono);
  font-size: 0.82rem;
  color: var(--kb-dim);
  white-space: nowrap;
  width: 1%;
}

.kb-collection-table tbody td:nth-child(2) {
  width: 40%;
  min-width: 240px;
  font-weight: 500;
}

.kb-collection-table tbody td:nth-child(3) {
  color: var(--kb-muted);
  font-size: 0.9rem;
  line-height: 1.5;
}

.kb-collection-table tbody td:last-child {
  font-family: var(--kb-mono);
  font-size: 0.82rem;
  color: var(--kb-muted);
  white-space: nowrap;
  width: 1%;
}

/* Notes listing page — clean searchable editorial table */
.kb-notes-table-wrap {
  width: 100%;
  overflow-x: auto;
  margin-top: 0.75rem;
}

.kb-notes-table {
  width: 100%;
  border-collapse: collapse;
  margin: 0;
}

.kb-notes-table thead th {
  font-family: var(--kb-mono);
  font-size: 0.78rem;
  font-weight: 500;
  text-transform: lowercase;
  letter-spacing: 0.03em;
  color: var(--kb-fg-strong);
  padding: 10px 12px;
  border-top: 1px solid var(--kb-border);
  border-bottom: 1px solid var(--kb-border-strong) !important;
  text-align: left;
  white-space: nowrap;
}

.kb-notes-table thead th.kb-nt-col-length {
  text-align: right;
}

.kb-notes-table tbody tr {
  border-bottom: 1px solid var(--kb-border);
  transition: background-color 0.1s ease;
}

.kb-notes-table tbody tr:hover {
  background-color: var(--kb-surface);
}

.kb-notes-table tbody td {
  padding: 14px 12px;
  vertical-align: top;
  background-color: transparent !important;
}

.kb-notes-table tbody td.kb-nt-date {
  font-family: var(--kb-mono);
  font-size: 0.82rem;
  color: var(--kb-muted);
  white-space: nowrap;
  width: 1%;
}

.kb-nt-title-cell {
  min-width: 185px;
  width: 24%;
}

.kb-nt-title {
  display: inline-block;
  font-weight: 600;
  font-size: 0.95rem;
  line-height: 1.38;
  color: var(--kb-link) !important;
  text-decoration: none !important;
  transition: color 0.12s ease;
}

.kb-nt-title:hover {
  color: var(--kb-link-hover) !important;
  text-decoration: underline !important;
}

.kb-nt-topic {
  display: block;
  margin-top: 3px;
  font-family: var(--kb-mono);
  font-size: 0.72rem;
  color: var(--kb-dim);
  text-transform: lowercase;
}

.kb-notes-table tbody td.kb-nt-desc {
  font-size: 0.87rem;
  color: var(--kb-muted);
  line-height: 1.52;
  min-width: 220px;
}

.kb-nt-tags-cell {
  width: 24%;
  min-width: 170px;
}

.kb-notes-table tbody td.kb-nt-length {
  font-family: var(--kb-mono);
  font-size: 0.82rem;
  color: var(--kb-muted);
  white-space: nowrap;
  text-align: right;
  width: 1%;
}

/* Sharp buttons (e.g. Browse source files) */
.btn-outline-primary {
  font-family: var(--kb-mono);
  font-size: 0.82rem;
  text-transform: lowercase;
  color: var(--kb-fg);
  border: 1px solid var(--kb-border-strong);
  background-color: var(--kb-inset);
  border-radius: var(--kb-radius);
}

.btn-outline-primary:hover,
.btn-outline-primary:focus {
  color: #ffffff;
  background-color: var(--kb-accent);
}

.btn-outline-primary:hover {
  border-color: var(--kb-border-strong);
}

.btn-outline-primary:focus {
  border-color: var(--kb-accent);
}

#quarto-margin-sidebar .quarto-margin-footer {
  margin-top: 1.25rem;
  padding-top: 1rem;
  border-top: 1px solid var(--kb-border);
}

#quarto-margin-sidebar .quarto-margin-footer p {
  margin: 0;
}

#quarto-margin-sidebar .kb-source-btn {
  display: inline-block;
}

/* Code, pre, tables, blockquotes, callouts, TOC */
pre, div.sourceCode {
  background-color: var(--kb-inset) !important;
  border: 1px solid var(--kb-border);
  border-radius: var(--kb-radius-md);
}

code:not(.sourceCode) {
  background-color: var(--kb-surface);
  color: var(--kb-code-fg);
  border: 1px solid var(--kb-border);
  border-radius: var(--kb-radius-xs);
  padding: 0.08rem 0.28rem;
  font-size: 0.86em;
}

table {
  border-color: var(--kb-border);
}

.table > :not(caption) > * > * {
  background-color: transparent;
  border-bottom-color: var(--kb-border);
  color: var(--kb-fg);
}

thead th {
  font-family: var(--kb-mono);
  font-size: 0.82rem;
  text-transform: lowercase;
  color: var(--kb-muted);
  border-bottom: 1px solid var(--kb-border-strong) !important;
}

blockquote {
  border-left: 2px solid var(--kb-border-strong);
  color: var(--kb-muted);
  padding-left: 1rem;
}

.callout {
  background-color: var(--kb-surface);
  border: 1px solid var(--kb-border);
  border-left: 2px solid var(--kb-accent);
  border-radius: var(--kb-radius-md);
}

#TOC .nav-link {
  font-family: var(--kb-mono);
  font-size: 0.82rem;
  color: var(--kb-muted);
}

#TOC .nav-link.active,
#TOC .nav-link:hover {
  color: var(--kb-fg-strong);
}

#TOC .nav-link.active {
  border-left-color: var(--kb-accent);
}

#TOC .nav-link:hover {
  border-left-color: var(--kb-border-strong);
}

/* Light-background SVG plots: crisp paper frame in light mode, hue-preserving invert in dark mode */
main img[src$=".svg"]:not(.navbar-logo),
.quarto-grid-item img[src$=".svg"] {
  background-color: #ffffff;
  border-radius: var(--kb-radius-xs);
}

body.quarto-dark main img[src$=".svg"]:not(.navbar-logo),
body.quarto-dark .quarto-grid-item img[src$=".svg"] {
  filter: invert(0.94) hue-rotate(180deg);
}

/* Quarto search modal */
.aa-DetachedOverlay .aa-DetachedContainer {
  background-color: var(--kb-surface);
  border: 1px solid var(--kb-border-strong);
  border-radius: var(--kb-radius-md);
}

.aa-Form {
  background-color: var(--kb-inset) !important;
  border-color: var(--kb-border-strong) !important;
  border-radius: var(--kb-radius) !important;
}

.aa-Input {
  color: var(--kb-fg-strong) !important;
  font-family: var(--kb-mono);
}
"""

LOFI_DARK_THEME_SCSS = _LOFI_DARK_DEFAULTS_SCSS + _LOFI_SHARED_RULES_SCSS
LOFI_LIGHT_THEME_SCSS = _LOFI_LIGHT_DEFAULTS_SCSS + _LOFI_SHARED_RULES_SCSS
LOFI_THEME_SCSS = LOFI_DARK_THEME_SCSS
