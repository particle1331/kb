"""Generate the Home page (index.qmd) with an offline search hero and featured cards."""

from __future__ import annotations

import html
import re
from typing import Any

from kb.loader import RepositoryData
from kb.schemas import Collection, Note, Project
from kb.site_theme import render_collection_card_html
from kb.source_explorer import _safe_json_for_script_tag

_STRIP_MD_RE = re.compile(r"[`*_#>\[\]()$]+")

_HOME_BLOCK_TEMPLATE = r"""```{=html}
<style>
  .kb-frame {
    position: relative;
    max-width: 1040px;
    margin: 1.25rem auto 2.5rem;
    padding: 1.5rem 1.75rem 2.25rem;
  }
  /* Subtle corner registration ticks inspired by retro drafting sheets */
  .kb-frame::before,
  .kb-frame::after,
  .kb-frame-inner::before,
  .kb-frame-inner::after {
    content: "";
    position: absolute;
    width: 9px;
    height: 9px;
    pointer-events: none;
  }
  .kb-frame::before {
    top: 0; left: 0;
    border-top: 1px solid var(--kb-border-strong, #484f58);
    border-left: 1px solid var(--kb-border-strong, #484f58);
  }
  .kb-frame::after {
    top: 0; right: 0;
    border-top: 1px solid var(--kb-border-strong, #484f58);
    border-right: 1px solid var(--kb-border-strong, #484f58);
  }
  .kb-frame-inner::before {
    bottom: 0; left: 0;
    border-bottom: 1px solid var(--kb-border-strong, #484f58);
    border-left: 1px solid var(--kb-border-strong, #484f58);
  }
  .kb-frame-inner::after {
    bottom: 0; right: 0;
    border-bottom: 1px solid var(--kb-border-strong, #484f58);
    border-right: 1px solid var(--kb-border-strong, #484f58);
  }

  /* Compact editorial masthead */
  .kb-masthead {
    margin: 0 0 1.5rem;
    text-align: left;
  }
  .kb-masthead-title {
    display: flex;
    align-items: center;
    gap: 0.65rem;
    margin: 0;
    font-family: var(--kb-sans, -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif);
    font-size: 1.9rem;
    font-weight: 700;
    letter-spacing: -0.025em;
    line-height: 1.2;
    color: var(--kb-fg-strong, #f0f6fc);
  }
  .kb-masthead-mark {
    display: inline-block;
    width: 11px;
    height: 13px;
    color: var(--kb-accent, #e95420);
    flex-shrink: 0;
  }
  .kb-masthead-desc {
    margin: 0.5rem 0 0;
    max-width: 90ch;
    font-family: var(--kb-mono, ui-monospace, monospace);
    font-size: 0.86rem;
    line-height: 1.55;
    color: var(--kb-muted, #8b949e);
  }
  .kb-masthead-desc p {
    margin: 0;
  }
  .kb-masthead-desc p + p {
    margin-top: 0.45rem;
  }
  .kb-masthead-desc a.footnote-ref {
    color: var(--kb-fg-strong, #f0f6fc);
    text-decoration: none;
  }
  .kb-masthead-desc a.footnote-ref:hover {
    text-decoration: underline;
  }
  section#footnotes.footnotes {
    max-width: 1040px;
    margin: 0 auto 2rem;
    padding: 0 1.75rem;
    font-family: var(--kb-mono, ui-monospace, monospace);
    font-size: 0.8rem;
    color: var(--kb-muted, #8b949e);
  }
  section#footnotes.footnotes hr {
    border-top: 1px dashed var(--kb-border, #30363d);
    opacity: 1;
    margin-bottom: 0.75rem;
  }
  section#footnotes.footnotes ol {
    padding-left: 1.25rem;
    margin-bottom: 0;
  }
  section#footnotes.footnotes p {
    margin-bottom: 0.35rem;
  }
  section#footnotes.footnotes a {
    color: var(--kb-fg-strong, #f0f6fc);
  }

  /* Balanced top command toolbar */
  .kb-hero {
    margin: 0 0 2.1rem;
    text-align: left;
  }
  .kb-toolbar {
    display: flex;
    align-items: stretch;
    gap: 10px;
  }
  .kb-search-box {
    flex: 1 1 auto;
    min-width: 240px;
    display: flex;
    align-items: center;
    gap: 10px;
    background: var(--kb-inset, #010409);
    border: 1px solid var(--kb-border-strong, #484f58);
    border-radius: var(--kb-radius, 3px);
    padding: 6px 10px 6px 12px;
    transition: border-color 0.12s ease, background-color 0.12s ease;
  }
  .kb-search-box:focus-within {
    border-color: var(--kb-accent, #e95420);
    background: var(--kb-inset, #010409);
  }
  .kb-search-prompt {
    font-family: var(--kb-mono, ui-monospace, monospace);
    font-size: 0.94rem;
    color: var(--kb-dim, #6e7681);
    user-select: none;
    line-height: 1;
  }
  .kb-search-box:focus-within .kb-search-prompt {
    color: var(--kb-accent, #e95420);
  }
  .kb-search-box input {
    flex: 1;
    border: none;
    outline: none;
    font-family: var(--kb-mono, ui-monospace, monospace);
    font-size: 0.9rem;
    background: transparent;
    color: var(--kb-fg-strong, #f0f6fc);
    padding: 3px 0;
  }
  .kb-search-box input::placeholder {
    color: var(--kb-dim, #6e7681);
  }
  .kb-clear-btn {
    border: 1px solid var(--kb-border-strong, #484f58);
    background: var(--kb-surface, #161b22);
    color: var(--kb-muted, #8b949e);
    border-radius: var(--kb-radius-xs, 2px);
    padding: 2px 8px;
    font-family: var(--kb-mono, ui-monospace, monospace);
    font-size: 0.78rem;
    cursor: pointer;
  }
  .kb-clear-btn:hover {
    border-color: var(--kb-border-strong, #484f58);
    color: var(--kb-fg-strong, #f0f6fc);
  }
  .kb-filter-row {
    display: flex;
    align-items: stretch;
    flex: 0 0 auto;
    flex-wrap: nowrap;
  }
  .kb-kind-btn {
    border: 1px solid var(--kb-border-strong, #484f58);
    margin-left: -1px;
    background: var(--kb-bg, #0d1117);
    color: var(--kb-muted, #8b949e);
    border-radius: 0;
    padding: 0 11px;
    font-family: var(--kb-mono, ui-monospace, monospace);
    font-size: 0.78rem;
    line-height: 1.3;
    letter-spacing: 0.01em;
    white-space: nowrap;
    cursor: pointer;
    transition: border-color 0.1s ease, color 0.1s ease, background-color 0.1s ease;
  }
  .kb-kind-btn:first-child {
    margin-left: 0;
    border-radius: var(--kb-radius, 3px) 0 0 var(--kb-radius, 3px);
  }
  .kb-kind-btn:last-child {
    border-radius: 0 var(--kb-radius, 3px) var(--kb-radius, 3px) 0;
  }
  .kb-kind-btn:hover {
    position: relative;
    z-index: 1;
    border-color: var(--kb-border-strong, #484f58);
    color: var(--kb-fg-strong, #f0f6fc);
    background: var(--kb-surface, #161b22);
  }
  .kb-kind-btn.active {
    position: relative;
    z-index: 2;
    background: var(--kb-accent, #e95420);
    color: #ffffff;
    border-color: var(--kb-accent, #e95420);
  }
  .kb-kind-btn.active:hover {
    border-color: var(--kb-border-strong, #484f58);
  }
  .kb-examples {
    display: flex;
    justify-content: flex-start;
    align-items: center;
    flex-wrap: wrap;
    gap: 6px;
    margin-top: 0.65rem;
    font-family: var(--kb-mono, ui-monospace, monospace);
    font-size: 0.78rem;
    color: var(--kb-dim, #6e7681);
  }
  .kb-chip {
    border: 1px dashed var(--kb-border-dashed, #3d444d);
    background: transparent;
    color: var(--kb-muted, #8b949e);
    border-radius: var(--kb-radius-xs, 2px);
    padding: 1px 8px;
    font-family: var(--kb-mono, ui-monospace, monospace);
    font-size: 0.72rem;
    line-height: 1.45;
    cursor: pointer;
    transition: background-color 0.1s ease, border-color 0.1s ease, color 0.1s ease;
  }
  .kb-chip:hover {
    background: var(--kb-accent-soft, rgba(233, 84, 32, 0.14));
    border-style: solid;
    border-color: var(--kb-border-strong, #484f58);
    color: var(--kb-accent-hi, #f27a4d);
  }

  /* Inline search results */
  .kb-results {
    margin: 0 0 1.5rem;
    text-align: left;
  }
  .kb-results-meta {
    font-family: var(--kb-mono, ui-monospace, monospace);
    font-size: 0.8rem;
    color: var(--kb-muted, #8b949e);
    margin-bottom: 0.85rem;
  }
  .kb-result-item {
    display: block;
    text-decoration: none;
    color: inherit;
    border: 1px solid var(--kb-border, #30363d);
    border-radius: var(--kb-radius-md, 4px);
    padding: 13px 16px;
    margin-bottom: 10px;
    background: var(--kb-bg, #0d1117);
    transition: border-color 0.1s ease, background-color 0.1s ease;
  }
  .kb-result-item:hover {
    border-color: var(--kb-border-strong, #484f58);
    background: var(--kb-surface, #161b22);
    text-decoration: none;
  }
  .kb-result-top {
    display: flex;
    align-items: baseline;
    justify-content: space-between;
    gap: 10px;
  }
  .kb-result-title {
    font-weight: 600;
    font-size: 0.98rem;
    letter-spacing: -0.015em;
    color: var(--kb-fg-strong, #f0f6fc);
  }
  .kb-badge {
    font-family: var(--kb-mono, ui-monospace, monospace);
    font-size: 0.7rem;
    font-weight: 400;
    text-transform: lowercase;
    letter-spacing: 0.02em;
    padding: 1px 6px;
    border-radius: var(--kb-radius-xs, 2px);
    border: 1px solid var(--kb-border-strong, #484f58);
    background: var(--kb-inset, #010409);
    color: var(--kb-muted, #8b949e);
    white-space: nowrap;
  }
  .kb-badge.note {
    border-color: var(--kb-badge-note-border, #3d444d);
    color: var(--kb-badge-note-fg, #b1bac4);
  }
  .kb-badge.project {
    border-color: var(--kb-badge-project-border, #484f58);
    color: var(--kb-badge-project-fg, #8b949e);
  }
  .kb-badge.collection {
    border-color: var(--kb-badge-collection-border, #484f58);
    color: var(--kb-badge-collection-fg, #e6edf3);
  }
  .kb-result-summary {
    margin: 5px 0 8px;
    font-size: 0.86rem;
    color: var(--kb-muted, #8b949e);
    line-height: 1.5;
  }

  .kb-note-main .kb-tags,
  .kb-project-mini-body .kb-tags {
    margin-top: 4px;
  }

  /* Section chrome: framed boxes with top-right inverted tab */
  .kb-section {
    margin: 0;
  }
  #kbFeatured > .kb-section + .kb-lower-grid,
  #kbFeatured > .kb-section + .kb-section {
    margin-top: 2rem;
  }
  .kb-section-head {
    display: flex;
    align-items: flex-end;
    justify-content: flex-end;
    margin-bottom: 0;
  }
  .kb-section-head a {
    font-family: var(--kb-mono, ui-monospace, monospace);
    font-size: 0.75rem;
    font-weight: 600;
    line-height: 1.3;
    letter-spacing: 0.01em;
    text-transform: lowercase;
    color: var(--kb-invert-fg, #0d1117);
    background: var(--kb-invert-bg, #f0f6fc);
    padding: 3px 10px 2px;
    border-radius: 0;
    text-decoration: none;
    white-space: nowrap;
    transition: color 0.1s ease, background-color 0.1s ease;
  }
  .kb-section-head a:hover,
  .kb-section-head a:focus-visible {
    color: #ffffff;
    background: var(--kb-accent, #e95420);
    text-decoration: none;
  }
  .kb-section-body {
    border: 3px solid var(--kb-invert-bg, #f0f6fc);
    border-radius: 0;
    padding: 0;
    overflow: hidden;
    background: var(--kb-bg, #0d1117);
    transition: border-color 0.1s ease;
  }
  .kb-section-head:has(a:hover) + .kb-section-body,
  .kb-section-head:has(a:focus-visible) + .kb-section-body {
    border-color: var(--kb-accent, #e95420);
  }

  /* 1) Projects: horizontal featured showcase + optional 2-col secondary grid */
  .kb-feature {
    display: grid;
    grid-template-columns: minmax(260px, 44%) minmax(0, 1fr);
    gap: 20px;
    align-items: stretch;
    padding: 20px 24px;
    border: none;
    border-radius: 0;
    overflow: hidden;
    background: var(--kb-bg, #0d1117);
    text-decoration: none;
    color: inherit;
    transition: background-color 0.14s ease;
  }
  .kb-feature.kb-feature--no-thumb {
    grid-template-columns: minmax(0, 1fr);
  }
  .kb-feature:hover {
    background: var(--kb-surface, #161b22);
    text-decoration: none;
  }
  .kb-feature-media {
    display: flex;
    align-items: center;
    justify-content: center;
    background: var(--kb-inset, #010409);
    border: 1px solid var(--kb-border, #30363d);
    border-radius: var(--kb-radius, 3px);
    padding: 8px;
    overflow: hidden;
  }
  .kb-feature-thumb {
    width: 100%;
    height: 200px;
    object-fit: contain;
    display: block;
    background: #ffffff;
  }
  .kb-feature-body {
    padding: 0;
    display: flex;
    flex-direction: column;
    gap: 10px;
    min-width: 0;
  }
  .kb-feature-title {
    font-family: var(--kb-sans, -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif);
    font-weight: 600;
    font-size: 1.24rem;
    line-height: 1.28;
    letter-spacing: -0.02em;
    color: var(--kb-fg-strong, #f0f6fc);
  }
  .kb-feature-desc {
    font-size: 0.9rem;
    color: var(--kb-muted, #8b949e);
    line-height: 1.58;
    flex: 1;
  }
  .kb-feature-foot {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 12px;
    padding-top: 8px;
    margin-top: 4px;
    flex-wrap: wrap;
  }
  .kb-project-subgrid {
    display: grid;
    grid-template-columns: repeat(auto-fit, minmax(300px, 1fr));
    gap: 2px;
    margin-top: 0;
    border-top: 2px solid var(--kb-border, #30363d);
    background: var(--kb-border, #30363d);
  }
  .kb-project-mini {
    display: flex;
    align-items: stretch;
    gap: 14px;
    padding: 14px 16px;
    border: none;
    border-radius: 0;
    overflow: hidden;
    background: var(--kb-bg, #0d1117);
    text-decoration: none;
    color: inherit;
    transition: background-color 0.12s ease;
  }
  .kb-project-mini:hover {
    background: var(--kb-surface, #161b22);
    text-decoration: none;
  }
  .kb-project-mini-media {
    width: 144px;
    flex-shrink: 0;
    display: flex;
    align-items: center;
    justify-content: center;
    background: var(--kb-inset, #010409);
    border: 1px solid var(--kb-border, #30363d);
    border-radius: var(--kb-radius, 3px);
    padding: 6px;
    overflow: hidden;
  }
  .kb-project-mini-thumb {
    width: 100%;
    height: 92px;
    object-fit: contain;
    display: block;
    background: #ffffff;
  }
  .kb-project-mini-body {
    padding: 0;
    display: flex;
    flex-direction: column;
    gap: 6px;
    min-width: 0;
    flex: 1;
  }
  .kb-project-mini-title {
    font-weight: 600;
    font-size: 0.96rem;
    letter-spacing: -0.01em;
    color: var(--kb-fg-strong, #f0f6fc);
  }
  .kb-project-mini-desc {
    font-size: 0.83rem;
    color: var(--kb-muted, #8b949e);
    line-height: 1.48;
    flex: 1;
  }

  /* 2) Lower asymmetric editorial band: Notes index + Collections paths */
  .kb-lower-grid {
    display: grid;
    grid-template-columns: minmax(0, 1.48fr) minmax(0, 1fr);
    gap: 28px;
    align-items: stretch;
  }
  .kb-lower-grid > .kb-section {
    display: flex;
    flex-direction: column;
  }
  .kb-lower-grid > .kb-section > .kb-section-body {
    flex: 1;
    display: flex;
    flex-direction: column;
  }
  .kb-lower-grid.kb-lower-grid--single {
    grid-template-columns: minmax(0, 1fr);
  }

  /* Notes: compact hairline-separated research index */
  .kb-note-list {
    display: flex;
    flex-direction: column;
    flex: 1;
  }
  .kb-note-row {
    display: grid;
    grid-template-columns: 78px minmax(0, 1fr);
    gap: 12px;
    align-items: start;
    align-content: center;
    flex: 1;
    padding: 14px 16px;
    border-bottom: 1.5px solid var(--kb-border, #30363d);
    text-decoration: none;
    color: inherit;
    transition: background-color 0.1s ease;
  }
  .kb-note-row:last-child {
    border-bottom: none;
  }
  .kb-note-row:hover {
    background: var(--kb-surface, #161b22);
    text-decoration: none;
  }
  .kb-note-meta {
    display: flex;
    flex-direction: column;
    gap: 3px;
    min-width: 0;
  }
  .kb-note-topic {
    font-family: var(--kb-mono, ui-monospace, monospace);
    font-size: 0.74rem;
    text-transform: lowercase;
    color: var(--kb-muted, #8b949e);
    white-space: nowrap;
    overflow: hidden;
    text-overflow: ellipsis;
  }
  .kb-note-date {
    font-family: var(--kb-mono, ui-monospace, monospace);
    font-size: 0.66rem;
    color: var(--kb-dim, #6e7681);
    white-space: nowrap;
  }
  .kb-note-main {
    display: flex;
    flex-direction: column;
    gap: 4px;
    min-width: 0;
  }
  .kb-note-title {
    font-weight: 600;
    font-size: 0.97rem;
    letter-spacing: -0.01em;
    color: var(--kb-fg-strong, #f0f6fc);
  }
  .kb-note-row:hover .kb-note-title {
    color: var(--kb-fg-strong, #f0f6fc);
  }
  .kb-note-desc {
    font-size: 0.84rem;
    color: var(--kb-muted, #8b949e);
    line-height: 1.5;
  }
  /* Collections: flush list layout overrides for the shared .kb-col-card component */
  .kb-collection-list {
    display: flex;
    flex-direction: column;
    gap: 0;
    flex: 1;
  }
  .kb-collection-list .kb-col-card {
    flex: 1;
    border: none;
    border-bottom: 2px solid var(--kb-border, #30363d);
  }
  .kb-collection-list .kb-col-card:last-child {
    border-bottom: none;
  }
  .kb-collection-list .kb-col-card:hover {
    border-bottom-color: var(--kb-border, #30363d);
  }
  @media (max-width: 860px) {
    .kb-toolbar {
      flex-direction: column;
    }
    .kb-filter-row {
      flex-wrap: wrap;
    }
    .kb-kind-btn {
      padding: 4px 10px;
    }
    .kb-feature {
      grid-template-columns: minmax(0, 1fr);
      gap: 16px;
      padding: 18px 20px;
    }
    .kb-lower-grid {
      grid-template-columns: minmax(0, 1fr);
      gap: 28px;
    }
  }
  @media (max-width: 640px) {
    .kb-frame {
      padding: 1rem 0.75rem 1.25rem;
    }
    section#footnotes.footnotes {
      padding: 0 0.75rem;
    }
    .kb-note-row {
      grid-template-columns: minmax(0, 1fr);
      gap: 4px 10px;
    }
    .kb-note-meta {
      grid-column: 1 / -1;
    }
  }
</style>
```

:::::: {.kb-frame}
::::: {.kb-frame-inner}
__MASTHEAD_BLOCK__

```{=html}
<section class="kb-hero">
  <div class="kb-toolbar">
    <div class="kb-search-box">
      <span class="kb-search-prompt" aria-hidden="true">?</span>
      <input id="kbSearchInput" type="search" placeholder="search notes, projects, collections, or #tags..." autocomplete="off" autofocus />
      <button id="kbClearBtn" class="kb-clear-btn" type="button" hidden>clear</button>
    </div>
    <div class="kb-filter-row" role="group" aria-label="Filter by type">
      <button class="kb-kind-btn active" data-kind="all" type="button">all (__TOTAL_COUNT__)</button>
      <button class="kb-kind-btn" data-kind="note" type="button">notes (__NOTES_COUNT__)</button>
      <button class="kb-kind-btn" data-kind="project" type="button">projects (__PROJECTS_COUNT__)</button>
      <button class="kb-kind-btn" data-kind="collection" type="button">collections (__COLLECTIONS_COUNT__)</button>
    </div>
  </div>
  <div class="kb-examples">
    <span>try:</span>
    __EXAMPLE_CHIPS__
  </div>
</section>

<section id="kbResultsSection" class="kb-results" hidden>
  <div id="kbResultsMeta" class="kb-results-meta"></div>
  <div id="kbResultsList"></div>
</section>

<div id="kbFeatured">
  __FEATURED_SECTIONS__
</div>
```
:::::
::::::

```{=html}
<script type="application/json" id="kb-search-index">__SEARCH_JSON__</script>
<script>
(function () {
  const items = JSON.parse(document.getElementById("kb-search-index").textContent);
  const input = document.getElementById("kbSearchInput");
  const clearBtn = document.getElementById("kbClearBtn");
  const resultsSec = document.getElementById("kbResultsSection");
  const resultsMeta = document.getElementById("kbResultsMeta");
  const resultsList = document.getElementById("kbResultsList");
  const featured = document.getElementById("kbFeatured");
  const kindBtns = Array.from(document.querySelectorAll(".kb-kind-btn"));
  const chips = Array.from(document.querySelectorAll(".kb-chip"));

  const kindLabel = { note: "note", project: "project", collection: "collection" };
  const kindPlural = { note: "notes", project: "projects", collection: "collections" };

  let selectedKind = "all";

  function escapeHtml(s) {
    return String(s || "")
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;");
  }

  function scoreItem(item, tokens) {
    if (!tokens.length) return 1;
    let score = 0;
    const title = item.title.toLowerCase();
    const id = item.id.toLowerCase();
    const summary = (item.summary || "").toLowerCase();
    const body = (item.text || "").toLowerCase();
    const tags = (item.tags || []).map((t) => t.toLowerCase());

    for (const rawTok of tokens) {
      const isTag = rawTok.startsWith("#");
      const tok = isTag ? rawTok.slice(1) : rawTok;
      if (!tok) continue;

      let matched = false;
      if (tags.some((t) => t === tok || t.includes(tok))) {
        score += isTag ? 12 : 7;
        matched = true;
      }
      if (!isTag) {
        if (title.includes(tok) || id.includes(tok)) {
          score += 10;
          matched = true;
        }
        if (summary.includes(tok)) {
          score += 5;
          matched = true;
        }
        if (body.includes(tok)) {
          score += 2;
          matched = true;
        }
      }
      if (!matched) return 0;
    }
    return score;
  }

  function runSearch() {
    const raw = input.value.trim();
    clearBtn.hidden = !raw && selectedKind === "all";

    if (!raw && selectedKind === "all") {
      resultsSec.hidden = true;
      featured.hidden = false;
      return;
    }

    const tokens = raw.toLowerCase().split(/\s+/).filter(Boolean);
    const matches = [];
    for (const item of items) {
      if (selectedKind !== "all" && item.kind !== selectedKind) continue;
      const sc = scoreItem(item, tokens);
      if (sc > 0) matches.push({ item, sc });
    }
    matches.sort((a, b) => b.sc - a.sc || a.item.title.localeCompare(b.item.title));

    featured.hidden = true;
    resultsSec.hidden = false;
    resultsMeta.textContent = matches.length + " result" + (matches.length === 1 ? "" : "s") +
      (raw ? ' for "' + raw + '"' : "") +
      (selectedKind !== "all" ? " in " + (kindPlural[selectedKind] || selectedKind) : "");

    if (!matches.length) {
      resultsList.innerHTML = '<div class="kb-results-meta">no matching notes, projects, or collections.</div>';
      return;
    }

    resultsList.innerHTML = matches.map(({ item }) => {
      const tagsHtml = (item.tags || []).map((t) => '<span class="kb-tag">' + escapeHtml(t) + '</span>').join("");
      const displayKind = kindLabel[item.kind] || item.kind;
      const subBadge = item.subtype && item.subtype !== item.kind ? " &middot; " + escapeHtml(item.subtype) : "";
      return (
        '<a class="kb-result-item" href="' + escapeHtml(item.href) + '">' +
          '<div class="kb-result-top">' +
            '<span class="kb-result-title">' + escapeHtml(item.title) + '</span>' +
            '<span class="kb-badge ' + escapeHtml(item.kind) + '">' + escapeHtml(displayKind) + subBadge + '</span>' +
          '</div>' +
          (item.summary ? '<div class="kb-result-summary">' + escapeHtml(item.summary) + '</div>' : '') +
          (tagsHtml ? '<div class="kb-tags">' + tagsHtml + '</div>' : '') +
        '</a>'
      );
    }).join("");
  }

  input.addEventListener("input", runSearch);
  input.addEventListener("keydown", (ev) => {
    if (ev.key === "Enter") {
      const first = resultsList.querySelector("a.kb-result-item");
      if (first) window.location.href = first.getAttribute("href");
    } else if (ev.key === "Escape") {
      input.value = "";
      selectedKind = "all";
      kindBtns.forEach((b) => b.classList.toggle("active", b.dataset.kind === "all"));
      runSearch();
    }
  });

  clearBtn.addEventListener("click", () => {
    input.value = "";
    selectedKind = "all";
    kindBtns.forEach((b) => b.classList.toggle("active", b.dataset.kind === "all"));
    runSearch();
    input.focus();
  });

  kindBtns.forEach((btn) => {
    btn.addEventListener("click", () => {
      selectedKind = btn.dataset.kind || "all";
      kindBtns.forEach((b) => b.classList.toggle("active", b === btn));
      runSearch();
    });
  });

  chips.forEach((chip) => {
    chip.addEventListener("click", () => {
      input.value = chip.dataset.query || "";
      runSearch();
      input.focus();
    });
  });
})();
</script>
```
"""


def _compact_plain_text(markdown_text: str, limit: int = 800) -> str:
    cleaned = _STRIP_MD_RE.sub(" ", markdown_text)
    collapsed = " ".join(cleaned.split())
    return collapsed[:limit]


def _render_tag_pills(tags: tuple[str, ...]) -> str:
    if not tags:
        return ""
    pills = "".join(f'<span class="kb-tag">{html.escape(t)}</span>' for t in tags[:5])
    return f'<div class="kb-tags">{pills}</div>'


def _select_home_projects(repo: RepositoryData, limit: int = 3) -> list[Project]:
    """Select featured Home projects using site.yaml order with active-first backfill."""
    presentable = [p for p in repo.projects if p.presentation is not None]
    by_id = {p.id: p for p in presentable}
    selected: list[Project] = []
    seen: set[str] = set()

    if repo.site is not None:
        for pid in repo.site.home.projects:
            proj = by_id.get(pid)
            if proj is not None and pid not in seen:
                selected.append(proj)
                seen.add(pid)
                if len(selected) >= limit:
                    return selected

    remaining = [p for p in presentable if p.id not in seen]
    remaining.sort(key=lambda p: (0 if p.status == "active" else 1, p.id))
    selected.extend(remaining[: max(0, limit - len(selected))])
    return selected


def _select_home_collections(repo: RepositoryData, limit: int = 2) -> list[Collection]:
    """Select featured Home collections using site.yaml order with non-draft backfill."""
    by_id = {c.id: c for c in repo.collections}
    selected: list[Collection] = []
    seen: set[str] = set()

    if repo.site is not None:
        for cid in repo.site.home.collections:
            col = by_id.get(cid)
            if col is not None and cid not in seen:
                selected.append(col)
                seen.add(cid)
                if len(selected) >= limit:
                    return selected

    remaining = [c for c in repo.collections if c.id not in seen]
    remaining.sort(key=lambda c: (1 if c.status == "draft" else 0, c.id))
    selected.extend(remaining[: max(0, limit - len(selected))])
    return selected


def _select_home_notes(repo: RepositoryData, limit: int = 4) -> list[Note]:
    """Select the latest Home notes ordered by updated/created date descending."""
    ordered = sorted(repo.notes, key=lambda n: n.id)
    ordered.sort(key=lambda n: n.updated or n.created or "", reverse=True)
    return ordered[:limit]


def build_home_qmd(
    repo: RepositoryData,
    project_thumbnails: dict[str, str | None],
) -> str:
    """Build the Home index.qmd with offline instant search, example chips, and featured cards."""
    search_records: list[dict[str, Any]] = []
    tag_counts: dict[str, int] = {}

    for note in repo.notes:
        note_tags = list(dict.fromkeys([*( [note.topic] if note.topic else [] ), *note.tags]))
        for t in note_tags:
            tag_counts[t] = tag_counts.get(t, 0) + 1
        search_records.append(
            {
                "kind": "note",
                "subtype": note.topic or "note",
                "id": note.id,
                "title": note.title,
                "summary": note.summary,
                "tags": note_tags,
                "href": f"notes/{note.id}/index.html",
                "text": _compact_plain_text(note.body),
            }
        )

    for proj in repo.projects:
        if proj.presentation is None:
            continue
        for t in proj.tags:
            tag_counts[t] = tag_counts.get(t, 0) + 1
        search_records.append(
            {
                "kind": "project",
                "subtype": "",
                "id": proj.id,
                "title": proj.title,
                "summary": proj.summary,
                "tags": list(proj.tags),
                "href": f"projects/{proj.id}/index.html",
                "text": " ".join([proj.summary, *proj.notes, *proj.tags]),
            }
        )

    for col in repo.collections:
        for t in col.tags:
            tag_counts[t] = tag_counts.get(t, 0) + 1
        search_records.append(
            {
                "kind": "collection",
                "subtype": f"{len(col.items)} items",
                "id": col.id,
                "title": col.title,
                "summary": col.description,
                "tags": list(col.tags),
                "href": f"collections/{col.id}/index.html",
                "text": " ".join(
                    [
                        col.description,
                        _compact_plain_text(col.overview),
                        *(it.target_id for it in col.items),
                    ]
                ).strip(),
            }
        )

    # Auto-build example queries from real entities & top tags
    examples: list[str] = []
    if repo.notes:
        examples.append(repo.notes[0].id)
    if len(repo.notes) > 1:
        examples.append(repo.notes[1].id)
    sorted_tags = [t for t, _ in sorted(tag_counts.items(), key=lambda kv: (-kv[1], kv[0]))]
    if sorted_tags:
        examples.append(f"#{sorted_tags[0]}")
    if len(sorted_tags) >= 2:
        examples.append(f"#{sorted_tags[0]} #{sorted_tags[-1]}")
    examples = list(dict.fromkeys(examples))[:4]
    chips_html = "".join(
        f'<button class="kb-chip" type="button" data-query="{html.escape(q)}">{html.escape(q)}</button>'
        for q in examples
    )

    sections: list[str] = []
    note_titles = {n.id: n.title for n in repo.notes}
    project_titles = {p.id: p.title for p in repo.projects}

    # 1) Featured Projects: lead horizontal showcase + compact secondary grid
    presentable_projects = [p for p in repo.projects if p.presentation is not None]
    home_projects = _select_home_projects(repo, limit=3)
    if home_projects:
        lead = home_projects[0]
        lead_thumb = project_thumbnails.get(lead.id)
        lead_media = (
            '<div class="kb-feature-media">'
            f'<img class="kb-feature-thumb" src="{html.escape(lead_thumb)}" alt="{html.escape(lead.title)}" />'
            "</div>"
            if lead_thumb
            else ""
        )
        lead_cls = "kb-feature" if lead_thumb else "kb-feature kb-feature--no-thumb"

        lead_html = (
            f'<a class="{lead_cls}" href="projects/{html.escape(lead.id)}/index.html">'
            f"{lead_media}"
            '<div class="kb-feature-body">'
            f'<div class="kb-feature-title">{html.escape(lead.title)}</div>'
            f'<div class="kb-feature-desc">{html.escape(lead.summary)}</div>'
            '<div class="kb-feature-foot">'
            f"{_render_tag_pills(lead.tags)}"
            "</div>"
            "</div></a>"
        )

        extra_html = ""
        if len(home_projects) > 1:
            mini_cards: list[str] = []
            for proj in home_projects[1:3]:
                thumb = project_thumbnails.get(proj.id)
                thumb_html = (
                    '<div class="kb-project-mini-media">'
                    f'<img class="kb-project-mini-thumb" src="{html.escape(thumb)}" alt="{html.escape(proj.title)}" />'
                    "</div>"
                    if thumb
                    else ""
                )
                mini_cards.append(
                    f'<a class="kb-project-mini" href="projects/{html.escape(proj.id)}/index.html">'
                    f"{thumb_html}"
                    '<div class="kb-project-mini-body">'
                    f'<div class="kb-project-mini-title">{html.escape(proj.title)}</div>'
                    f'<div class="kb-project-mini-desc">{html.escape(proj.summary)}</div>'
                    f"{_render_tag_pills(proj.tags)}"
                    "</div></a>"
                )
            extra_html = f'<div class="kb-project-subgrid">{"".join(mini_cards)}</div>'

        sections.append(
            '<section class="kb-section" aria-label="projects">'
            '<div class="kb-section-head">'
            '<a href="projects/index.html">all projects &rarr;</a></div>'
            f'<div class="kb-section-body">{lead_html}{extra_html}</div>'
            "</section>"
        )

    # 2) Lower asymmetric band: latest Notes (left) + curated Collections (right)
    lower_columns: list[str] = []

    home_notes = _select_home_notes(repo, limit=4)
    if home_notes:
        rows: list[str] = []
        for note in home_notes:
            topic_label = note.topic or "note"
            updated_date = note.updated or note.created
            rows.append(
                f'<a class="kb-note-row" href="notes/{html.escape(note.id)}/index.html">'
                '<div class="kb-note-meta">'
                f'<span class="kb-note-topic">{html.escape(topic_label)}</span>'
                + (
                    f'<span class="kb-note-date">{html.escape(updated_date)}</span>'
                    if updated_date
                    else ""
                )
                + "</div>"
                '<div class="kb-note-main">'
                f'<div class="kb-note-title">{html.escape(note.title)}</div>'
                + (
                    f'<div class="kb-note-desc">{html.escape(note.summary)}</div>'
                    if note.summary
                    else ""
                )
                + f"{_render_tag_pills(note.tags)}"
                "</div>"
                "</a>"
            )
        lower_columns.append(
            '<section class="kb-section" aria-label="notes">'
            '<div class="kb-section-head">'
            '<a href="notes/index.html">all notes &rarr;</a></div>'
            f'<div class="kb-section-body"><div class="kb-note-list">{"".join(rows)}</div></div>'
            "</section>"
        )

    home_collections = _select_home_collections(repo, limit=2)
    if home_collections:
        collection_cards = [
            render_collection_card_html(
                col,
                note_titles,
                project_titles,
                href=f"collections/{col.id}/index.html",
            )
            for col in home_collections
        ]
        lower_columns.append(
            '<section class="kb-section" aria-label="collections">'
            '<div class="kb-section-head">'
            '<a href="collections/index.html">all collections &rarr;</a></div>'
            f'<div class="kb-section-body"><div class="kb-collection-list">{"".join(collection_cards)}</div></div>'
            "</section>"
        )

    if lower_columns:
        lower_cls = "kb-lower-grid" if len(lower_columns) == 2 else "kb-lower-grid kb-lower-grid--single"
        sections.append(f'<div class="{lower_cls}">{"".join(lower_columns)}</div>')

    site_title = repo.site.title if repo.site is not None else "atlas"
    home_title = (repo.site.home.title if repo.site is not None and repo.site.home.title else site_title)
    home_desc = repo.site.home.description if repo.site is not None else ""
    desc_block = f"\n\n::: {{.kb-masthead-desc}}\n{home_desc}\n:::" if home_desc else ""
    masthead_block = (
        ':::: {.kb-masthead role="banner"}\n'
        "```{=html}\n"
        '<div class="kb-masthead-title" role="heading" aria-level="1">'
        '<svg class="kb-masthead-mark" viewBox="0 0 10.4 12" aria-hidden="true">'
        '<polygon points="5.2,0 10.4,3 10.4,9 5.2,12 0,9 0,3" fill="currentColor"/>'
        "</svg>"
        f"<span>{html.escape(home_title)}</span>"
        "</div>\n"
        "```"
        f"{desc_block}\n"
        "::::"
    )

    body_block = (
        _HOME_BLOCK_TEMPLATE.replace("__MASTHEAD_BLOCK__", masthead_block)
        .replace("__TOTAL_COUNT__", str(len(search_records)))
        .replace("__NOTES_COUNT__", str(len(repo.notes)))
        .replace("__PROJECTS_COUNT__", str(len(presentable_projects)))
        .replace("__COLLECTIONS_COUNT__", str(len(repo.collections)))
        .replace("__EXAMPLE_CHIPS__", chips_html)
        .replace("__FEATURED_SECTIONS__", "\n".join(sections))
        .replace("__SEARCH_JSON__", _safe_json_for_script_tag(search_records))
    )

    return (
        "---\n"
        'title: ""\n'
        f'pagetitle: "{home_title.replace(chr(34), chr(39))}"\n'
        "page-layout: full\n"
        "toc: false\n"
        "---\n\n"
        f"{body_block}"
    )
