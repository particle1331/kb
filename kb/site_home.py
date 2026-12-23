"""Generate the Home page with an offline search and a compact reading index."""

from __future__ import annotations

import html
import re
from typing import Any

from kb.loader import RepositoryData
from kb.schemas import Collection, Note, Project
from kb.site_routes import authored_course_codes, collection_page_path
from kb.site_theme import render_collection_card_html
from kb.source_explorer import _safe_json_for_script_tag

_STRIP_MD_RE = re.compile(r"[`*_#>\[\]()$]+")

_HOME_BLOCK_TEMPLATE = r"""```{=html}
<style>
  .kb-home {
    margin: 0 auto 4rem;
  }
  .kb-masthead-title {
    margin: 0;
    font-size: clamp(1.85rem, 4vw, 2.4rem);
    line-height: 1.18;
  }
  .kb-masthead-desc {
    max-width: 70ch;
    margin: -0.35rem 0 1.25rem;
    color: var(--kb-muted);
  }
  .kb-masthead-desc p {
    margin: 0 0 0.5rem;
  }
  section#footnotes.footnotes {
    max-width: var(--kb-page-width);
    margin: 0 auto 2rem;
    color: var(--kb-muted);
    font-size: 0.9rem;
  }
  section#footnotes.footnotes hr {
    border-top: 1px solid var(--kb-border);
    opacity: 1;
  }

  .kb-hero {
    margin-bottom: 2rem;
  }
  .kb-toolbar {
    display: flex;
    align-items: center;
    flex-wrap: wrap;
    gap: 0.55rem 1rem;
  }
  .kb-search-box {
    flex: 1 1 23rem;
    min-width: 0;
    display: flex;
    align-items: center;
    gap: 0.7rem;
    background: var(--kb-bg);
    border: 1px solid var(--kb-border-strong);
    border-radius: var(--kb-radius);
    padding: 0.25rem 0.65rem 0.25rem 0.8rem;
    color: var(--kb-muted);
  }
  .kb-search-box:focus-within {
    border-color: var(--kb-muted);
  }
  .kb-search-box input {
    flex: 1;
    min-width: 0;
    border: none;
    outline: none;
    font: inherit;
    font-size: 0.92rem;
    background: transparent;
    color: var(--kb-fg);
    padding: 0.3rem 0;
  }
  .kb-search-box input::placeholder {
    color: var(--kb-muted);
    opacity: 1;
  }
  .kb-search-box input::-webkit-search-cancel-button {
    display: none;
  }
  .kb-clear-btn,
  .kb-kind-btn,
  .kb-chip {
    border: 0;
    background: transparent;
    color: var(--kb-link);
    font: inherit;
    cursor: pointer;
  }
  .kb-clear-btn {
    font-size: 0.82rem;
    padding: 0.22rem 0.35rem;
  }
  /* Reserve space for Clear so typing cannot change the input's width. */
  .kb-clear-btn[hidden] {
    display: inline-block !important;
    visibility: hidden;
  }
  .kb-filter-row {
    display: flex;
    flex-wrap: wrap;
    gap: 0 0.8rem;
  }
  .kb-kind-btn {
    color: var(--kb-muted);
    border-bottom: 1px solid transparent;
    padding: 0.38rem 0;
    font-size: 0.85rem;
    white-space: nowrap;
  }
  .kb-kind-btn:hover {
    color: var(--kb-link);
  }
  .kb-kind-btn.active {
    color: var(--kb-accent-text);
    border-bottom-color: var(--kb-accent);
  }
  .kb-examples {
    display: flex;
    align-items: baseline;
    flex-wrap: wrap;
    gap: 0 0.85rem;
    margin-top: 0.5rem;
    font-size: 0.82rem;
    color: var(--kb-muted);
  }
  .kb-chip {
    padding: 0.15rem 0;
    text-align: left;
    overflow-wrap: anywhere;
  }
  .kb-chip:hover,
  .kb-clear-btn:hover {
    text-decoration: underline;
  }

  .kb-results-meta {
    font-size: 0.875rem;
    color: var(--kb-muted);
    margin-bottom: 0.55rem;
    overflow-wrap: anywhere;
  }
  .kb-result-top {
    display: flex;
    flex-wrap: wrap;
    align-items: baseline;
    gap: 0.2rem 0.85rem;
  }
  .kb-result-kind {
    font-size: 0.8rem;
    color: var(--kb-muted);
  }
  .kb-result-summary {
    margin: 0.2rem 0;
    font-size: 0.94rem;
    color: var(--kb-fg);
  }

  .kb-section + .kb-section {
    margin-top: 2rem;
  }
  .kb-section-head {
    display: flex;
    flex-wrap: wrap;
    align-items: baseline;
    justify-content: space-between;
    gap: 0.25rem 1rem;
    border-bottom: 1px solid var(--kb-border);
    padding-bottom: 0.5rem;
  }
  .kb-section-head h2 {
    margin: 0;
    padding: 0;
    border: 0;
    font-size: 1.35rem;
    font-weight: 500;
  }
  .kb-section-head a {
    font-size: 0.875rem;
  }
  .kb-home .kb-project-card:first-child {
    border-top: 0;
  }
  .kb-home .kb-collection-list {
    margin-block-start: 0.85rem;
  }

  .kb-note-list {
    --kb-timeline-date-width: 7.5rem;
    list-style: none;
    padding: 0;
    margin: 0.7rem 0 0;
  }
  .kb-note-row {
    display: grid;
    grid-template-columns: var(--kb-timeline-date-width) minmax(0, 1fr);
    color: inherit;
  }
  .kb-note-row:hover {
    color: inherit;
    text-decoration: none;
  }
  .kb-note-row:hover .kb-row-title {
    text-decoration: underline;
  }
  .kb-note-date {
    padding-top: 0.76rem;
    color: var(--kb-muted);
    font-size: 0.875rem;
    font-variant-numeric: tabular-nums;
  }
  .kb-note-main {
    position: relative;
    border-left: 1px solid var(--kb-border);
    padding: 0.55rem 0 0.65rem 1.15rem;
  }
  .kb-note-main::before {
    content: "";
    position: absolute;
    top: 1.13rem;
    left: -3px;
    width: 5px;
    height: 5px;
    border-radius: 50%;
    background: var(--kb-border-strong);
  }
  .kb-note-desc {
    margin: 0.18rem 0 0;
    font-size: 0.94rem;
  }
  .kb-note-main .kb-tags {
    margin-top: 0.22rem;
  }
  @media (max-width: 575.98px) {
    .kb-note-row {
      grid-template-columns: minmax(0, 1fr);
      position: relative;
      border-left: 1px solid var(--kb-border);
      padding: 0.55rem 0 0.7rem 0.9rem;
    }
    .kb-note-date,
    .kb-note-main {
      padding: 0;
      border: 0;
    }
    .kb-note-main::before {
      top: 0.55rem;
      left: calc(-0.9rem - 3px);
    }
  }
</style>
```

:::::: {.kb-home}
__MASTHEAD_BLOCK__

```{=html}
<section class="kb-hero" aria-label="Search Atlas">
  <div class="kb-toolbar">
    <div class="kb-search-box">
      <svg aria-hidden="true" viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round">
        <circle cx="10.5" cy="10.5" r="6.5"></circle><path d="M16 16l4.5 4.5"></path>
      </svg>
      <input id="kbSearchInput" type="search" aria-label="Search notes, projects, __COLLECTIONS_LABEL__, or tags" placeholder="Search the knowledge base…" autocomplete="off" autofocus />
      <button id="kbClearBtn" class="kb-clear-btn" type="button" hidden>Clear</button>
    </div>
    <div class="kb-filter-row" role="group" aria-label="Filter by type">
      <button class="kb-kind-btn active" data-kind="all" type="button" aria-pressed="true">all (__TOTAL_COUNT__)</button>
      <button class="kb-kind-btn" data-kind="note" type="button" aria-pressed="false">notes (__NOTES_COUNT__)</button>
      <button class="kb-kind-btn" data-kind="project" type="button" aria-pressed="false">projects (__PROJECTS_COUNT__)</button>
      <button class="kb-kind-btn" data-kind="collection" type="button" aria-pressed="false">__COLLECTIONS_LABEL__ (__COLLECTIONS_COUNT__)</button>
    </div>
  </div>
  __EXAMPLES__
</section>

<section id="kbResultsSection" aria-label="Search results" hidden>
  <div id="kbResultsMeta" class="kb-results-meta" role="status"></div>
  <div id="kbResultsList"></div>
</section>

<div id="kbFeatured">
  __LEARNING_HOME__
  __FEATURED_SECTIONS__
</div>
```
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

  const kindLabel = { note: "Note", project: "Project", collection: "Collection" };
  const kindPlural = { note: "notes", project: "projects", collection: "__COLLECTIONS_LABEL__" };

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
    const code = (item.code || "").toLowerCase();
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
        if (title.includes(tok) || id.includes(tok) || code.includes(tok)) {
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
      resultsList.replaceChildren();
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
      resultsList.innerHTML = '<div class="kb-results-meta">No matching entries.</div>';
      return;
    }

    resultsList.innerHTML = matches.map(({ item }) => {
      const tagsHtml = (item.tags || []).map((t) => '<span class="kb-tag">' + escapeHtml(t) + '</span>').join("");
      const displayKind = item.code ? "Course · " + item.code : (kindLabel[item.kind] || item.kind);
      const subtype = item.subtype && item.subtype !== item.kind ? " &middot; " + escapeHtml(item.subtype) : "";
      return (
        '<a class="kb-result-item kb-entry-row" href="' + escapeHtml(item.href) + '">' +
          '<div class="kb-result-top">' +
            '<span class="kb-row-title">' + escapeHtml(item.title) + '</span>' +
            '<span class="kb-result-kind">' + escapeHtml(displayKind) + subtype + '</span>' +
          '</div>' +
          (item.summary ? '<div class="kb-result-summary">' + escapeHtml(item.summary) + '</div>' : '') +
          (tagsHtml ? '<div class="kb-tags">' + tagsHtml + '</div>' : '') +
        '</a>'
      );
    }).join("");
  }

  function selectKind(kind) {
    selectedKind = kind;
    kindBtns.forEach((btn) => {
      const active = btn.dataset.kind === kind;
      btn.classList.toggle("active", active);
      btn.setAttribute("aria-pressed", String(active));
    });
    runSearch();
  }

  input.addEventListener("input", runSearch);
  input.addEventListener("keydown", (ev) => {
    if (ev.isComposing) return;
    if (ev.key === "Enter") {
      const first = resultsList.querySelector("a.kb-result-item");
      if (first) window.location.href = first.getAttribute("href");
    } else if (ev.key === "Escape") {
      input.value = "";
      selectKind("all");
    }
  });

  clearBtn.addEventListener("click", () => {
    input.value = "";
    selectKind("all");
    input.focus();
  });

  kindBtns.forEach((btn) => {
    btn.addEventListener("click", () => selectKind(btn.dataset.kind || "all"));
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


def _render_tags(tags: tuple[str, ...]) -> str:
    if not tags:
        return ""
    labels = "".join(f'<span class="kb-tag">{html.escape(t)}</span>' for t in tags[:5])
    return f'<div class="kb-tags">{labels}</div>'


def _select_home_projects(repo: RepositoryData, limit: int = 3) -> list[Project]:
    """Select featured Home projects using site.yaml order with active-first backfill."""
    presentable = [p for p in repo.projects if p.featured and p.presentation is not None]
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


def _render_section(
    kind: str, heading: str, body: str, *, href: str | None = None, link_label: str | None = None,
) -> str:
    target = href or f"{kind}/index.html"
    return (
        f'<section class="kb-section" aria-labelledby="kb-home-{kind}">'
        '<div class="kb-section-head">'
        f'<h2 id="kb-home-{kind}">{heading}</h2>'
        f'<a href="{target}">{link_label or f"All {kind}"} &rarr;</a>'
        f"</div>{body}</section>"
    )


def _render_home_note(note: Note) -> str:
    updated_date = note.updated or note.created
    date_html = (
        f'<time class="kb-note-date" datetime="{html.escape(updated_date)}">{html.escape(updated_date)}</time>'
        if updated_date
        else '<span class="kb-note-date" aria-hidden="true">—</span>'
    )
    summary_html = (
        f'<div class="kb-note-desc">{html.escape(note.summary)}</div>' if note.summary else ""
    )
    topic = html.escape(note.topic or "note")
    tags = "".join(f'<span class="kb-tag">{html.escape(t)}</span>' for t in note.tags[:5])
    return (
        '<li>'
        f'<a class="kb-note-row" href="notes/{html.escape(note.id)}/index.html">'
        f'{date_html}<div class="kb-note-main">'
        f'<span class="kb-row-title">{html.escape(note.title)}</span>'
        f'{summary_html}<div class="kb-tags"><span class="kb-topic">{topic}</span>{tags}</div>'
        '</div></a></li>'
    )


def _render_home_project(project: Project, thumbnail: str | None, *, lead: bool) -> str:
    media = (
        f'<img class="kb-project-thumb" src="{html.escape(thumbnail)}" alt="" loading="lazy">'
        if thumbnail
        else ""
    )
    title_class = "kb-row-title kb-project-lead" if lead else "kb-row-title"
    return (
        f'<a class="kb-project-card kb-entry-row" href="projects/{html.escape(project.id)}/index.html">'
        '<div class="kb-project-body">'
        f'<span class="{title_class}">{html.escape(project.title)}</span>'
        f'<div class="kb-project-desc">{html.escape(project.summary)}</div>'
        f"{_render_tags(project.tags)}</div>{media}</a>"
    )


def build_home_qmd(
    repo: RepositoryData,
    project_thumbnails: dict[str, str | None],
    *,
    learning_html: str = "",
) -> str:
    """Build the Home index.qmd with offline instant search and curated entries."""
    search_records: list[dict[str, Any]] = []
    tag_counts: dict[str, int] = {}
    presentable_projects = [p for p in repo.projects if p.featured and p.presentation is not None]
    has_curriculum = repo.curriculum is not None
    course_codes = authored_course_codes(repo.curriculum)

    for note in repo.notes:
        note_tags = list(dict.fromkeys((note.topic, *note.tags) if note.topic else note.tags))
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

    for proj in presentable_projects:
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
        text_parts = [col.description, _compact_plain_text(col.overview), *(it.target_id for it in col.items)]
        record: dict[str, Any] = {
            "kind": "collection",
            "subtype": f"{len(col.items)} items",
            "id": col.id,
            "title": col.title,
            "summary": col.description,
            "tags": list(col.tags),
            "href": collection_page_path(col.id, course_codes),
        }
        if code := course_codes.get(col.id):
            record["code"] = code
            count = len(col.lessons)
            if count:
                record["subtype"] = f"{count} {'lesson' if count == 1 else 'lessons'}"
            text_parts.extend(
                " ".join(filter(None, (lesson.title, lesson.abstract, lesson.question, lesson.body, lesson.objective)))
                for lesson in col.lessons
            )
        record["text"] = " ".join(text_parts).strip()
        search_records.append(record)

    examples = [note.id for note in repo.notes[:2]]
    sorted_tags = [t for t, _ in sorted(tag_counts.items(), key=lambda kv: (-kv[1], kv[0]))]
    if sorted_tags:
        examples.append(f"#{sorted_tags[0]}")
    if len(sorted_tags) >= 2:
        examples.append(f"#{sorted_tags[0]} #{sorted_tags[-1]}")
    chips_html = "".join(
        f'<button class="kb-chip" type="button" data-query="{html.escape(q)}">{html.escape(q)}</button>'
        for q in dict.fromkeys(examples)
    )
    examples_html = f'<div class="kb-examples"><span>Try:</span>{chips_html}</div>' if chips_html else ""

    sections: list[str] = []
    home_notes = _select_home_notes(repo)
    if home_notes:
        rows = "".join(_render_home_note(note) for note in home_notes)
        sections.append(_render_section("notes", "Recent notes", f'<ol class="kb-note-list">{rows}</ol>'))

    home_projects = _select_home_projects(repo)
    if home_projects:
        rows = "".join(
            _render_home_project(project, project_thumbnails.get(project.id), lead=idx == 0)
            for idx, project in enumerate(home_projects)
        )
        sections.append(_render_section("projects", "Selected projects", rows))

    home_collections = _select_home_collections(repo)
    if home_collections:
        note_titles = {n.id: n.title for n in repo.notes}
        project_titles = {p.id: p.title for p in repo.projects}
        rows = "".join(
            render_collection_card_html(
                col,
                note_titles,
                project_titles,
                href=collection_page_path(col.id, course_codes),
                course_code=course_codes.get(col.id, ""),
                show_importance=not has_curriculum,
            )
            for col in home_collections
        )
        sections.append(
            _render_section(
                "collections",
                "Courses and reading paths" if has_curriculum else "Awesome collections",
                f'<div class="kb-collection-list">{rows}</div>',
                href="curriculum/index.html" if has_curriculum else None,
                link_label="View curriculum" if has_curriculum else None,
            )
        )

    site_title = repo.site.title if repo.site is not None else "atlas"
    home_title = repo.site.home.title if repo.site is not None and repo.site.home.title else site_title
    home_desc = repo.site.home.description if repo.site is not None else ""
    desc_block = f"\n\n::: {{.kb-masthead-desc}}\n{home_desc}\n:::" if home_desc else ""
    masthead_block = (
        "```{=html}\n"
        f'<h1 class="kb-masthead-title">{html.escape(home_title)}</h1>\n'
        f"```{desc_block}"
    )

    body_block = (
        _HOME_BLOCK_TEMPLATE.replace("__MASTHEAD_BLOCK__", masthead_block)
        .replace("__TOTAL_COUNT__", str(len(search_records)))
        .replace("__NOTES_COUNT__", str(len(repo.notes)))
        .replace("__PROJECTS_COUNT__", str(len(presentable_projects)))
        .replace("__COLLECTIONS_COUNT__", str(len(repo.collections)))
        .replace("__COLLECTIONS_LABEL__", "courses and paths" if has_curriculum else "collections")
        .replace("__EXAMPLES__", examples_html)
        .replace("__FEATURED_SECTIONS__", "\n".join(sections))
        .replace("__SEARCH_JSON__", _safe_json_for_script_tag(search_records))
        .replace("__LEARNING_HOME__", learning_html)
    )

    return (
        "---\n"
        'title: ""\n'
        f'pagetitle: "{home_title.replace(chr(34), chr(39))}"\n'
        "page-layout: full\n"
        "body-classes: kb-home-page\n"
        "toc: false\n"
        "---\n\n"
        f"{body_block}"
    )
