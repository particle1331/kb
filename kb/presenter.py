"""Quarto presentation compiler for individual project showcases and the --all grid hub."""

from __future__ import annotations

import copy
import datetime
import html
import json
import os
import re
import shutil
import subprocess
import sys
import webbrowser
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml

from kb.loader import RepositoryData, load_repository, parse_frontmatter
from kb.paths import RepoPaths
from kb.runner import (
    StageCacheStatus,
    inspect_project_cache,
    run_project,
)
from kb.schemas import Collection, Note, Project, extract_citations, parse_ref
from kb.site_home import build_home_qmd
from kb.site_theme import (
    BRAND_ICON_LIGHT_SVG,
    BRAND_ICON_SVG,
    LOFI_DARK_THEME_SCSS,
    LOFI_LIGHT_THEME_SCSS,
    THEME_SYNC_SCRIPT_HTML,
    render_collection_card_inner_html,
)
from kb.source_explorer import (
    collect_public_project_files,
    write_project_source_explorer,
)

_CODE_OR_MATH_OR_WIKILINK_RE = re.compile(
    r"(?P<fence>(?:^|\n)(?:`{3,}|~{3,})[^\n]*\n.*?\n(?:`{3,}|~{3,})[ \t]*(?=\n|$))"
    r"|(?P<dmath>\$\$.*?\$\$)"
    r"|(?P<icode>`[^`\n]+`)"
    r"|(?P<imath>(?<!\\)\$(?!\$)[^\$\n]+?(?<!\\)\$)"
    r"|(?P<wiki>\[\[([^\]|\r\n]+?)(?:\|([^\]\r\n]+?))?\]\])",
    re.DOTALL,
)

_SOURCE_LINK_RE = re.compile(
    r"(?P<fence>(?:^|\n)(?:`{3,}|~{3,})[^\n]*\n.*?\n(?:`{3,}|~{3,})[ \t]*(?=\n|$))"
    r"|(?P<dmath>\$\$.*?\$\$)"
    r"|(?P<imath>(?<!\\)\$(?!\$)[^\$\n]+?(?<!\\)\$)"
    r"|(?P<mdlink>(?<!!)\[(?P<label>[^\]\r\n]+)\]\((?P<href>[^)\s]+)\))"
    r"|(?P<icode>`(?P<codepath>[^`\r\n]+)`)",
    re.DOTALL,
)


class PresentationError(RuntimeError):
    """Raised when a showcase cannot be staged or rendered."""


@dataclass(frozen=True)
class RenderResult:
    """Result of rendering one project showcase or the full showcase hub."""

    mode: str  # "project" | "all"
    output_html: str
    rendered_projects: list[str]
    placeholder_projects: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "mode": self.mode,
            "output_html": self.output_html,
            "rendered_projects": self.rendered_projects,
            "placeholder_projects": self.placeholder_projects,
            "warnings": self.warnings,
        }


def _entity_href(target_kind: str, target_id: str, *, from_kind: str) -> str:
    """Compute a relative HTML href from a rendered page (depth 2) or root (depth 0)."""
    folder_map = {"note": "notes", "project": "projects", "collection": "collections"}
    target_folder = folder_map[target_kind]
    if from_kind == "root":
        return f"{target_folder}/{target_id}/index.html"
    if from_kind == target_kind:
        return f"../{target_id}/index.html"
    return f"../../{target_folder}/{target_id}/index.html"


def resolve_wikilinks_for_presentation(
    markdown_text: str,
    repo: RepositoryData,
    *,
    current_project_id: str | None = None,
    from_kind: str | None = None,
) -> str:
    """Replace [[target]] wikilinks in prose with real relative links across the portal.

    Preserves fenced code blocks, inline code, and LaTeX math spans verbatim.
    """
    notes_by_id = {n.id: n.title for n in repo.notes}
    projects_by_id = {p.id: p.title for p in repo.projects}
    collections_by_id = {c.id: c.title for c in repo.collections}
    origin_kind = from_kind or ("project" if current_project_id is not None else "root")

    def _replace(match: re.Match[str]) -> str:
        if not match.group("wiki"):
            return match.group(0)
        target_raw = match.group(6).strip()
        alias = match.group(7).strip() if match.group(7) else None
        kind, target_id = parse_ref(target_raw, default_kind="note")

        if kind == "project" and target_id in projects_by_id:
            label = alias or projects_by_id[target_id]
            return f"[{label}]({_entity_href('project', target_id, from_kind=origin_kind)})"

        if kind == "note" and target_id in notes_by_id:
            label = alias or notes_by_id[target_id]
            return f"[{label}]({_entity_href('note', target_id, from_kind=origin_kind)})"

        if kind == "collection" and target_id in collections_by_id:
            label = alias or collections_by_id[target_id]
            return f"[{label}]({_entity_href('collection', target_id, from_kind=origin_kind)})"

        return alias or target_id

    return _CODE_OR_MATH_OR_WIKILINK_RE.sub(_replace, markdown_text)


def link_public_project_files(
    markdown_text: str,
    public_paths: set[str],
) -> str:
    """Link references to public project files to ``source.html#<path>`` in a new tab.

    Handles:
    - Inline code matching an exact public file path: `` `src/pkg/mod.py` ``
    - Explicit Markdown links targeting a public file path: ``[label](src/pkg/mod.py)``
      or ``[label](src/pkg/mod.py#L42)``.
    Leaves fenced code blocks, math spans, images, external URLs, and gitignored
    or nonexistent paths untouched.
    """
    if not public_paths:
        return markdown_text

    def _normalize_candidate(raw_path: str) -> tuple[str, str | None]:
        cleaned = raw_path.strip().replace("\\", "/")
        if cleaned.startswith("./"):
            cleaned = cleaned[2:]
        line_num: str | None = None
        m = re.match(r"^(.*?)(?:#L|:L|:)(\d+)$", cleaned)
        if m:
            cleaned, line_num = m.group(1), m.group(2)
        return cleaned, line_num

    def _replace(match: re.Match[str]) -> str:
        if match.group("mdlink"):
            label = match.group("label")
            href = match.group("href")
            if "://" in href or href.startswith(("#", "mailto:", "source.html")):
                return match.group(0)
            cand, line_num = _normalize_candidate(href)
            if cand in public_paths:
                suffix = f":L{line_num}" if line_num else ""
                return f'[{label}](source.html#{cand}{suffix}){{target="_blank"}}'
            return match.group(0)

        if match.group("icode"):
            raw_code = match.group("codepath")
            cand, line_num = _normalize_candidate(raw_code)
            if cand in public_paths:
                suffix = f":L{line_num}" if line_num else ""
                return f'[`{raw_code}`](source.html#{cand}{suffix}){{target="_blank"}}'
            return match.group(0)

        return match.group(0)

    return _SOURCE_LINK_RE.sub(_replace, markdown_text)


def _check_required_stage_outputs(
    root: Path,
    project: Project,
) -> tuple[list[str], list[str], str | None]:
    """Check cached outputs for presentation.requires_stages without running anything.

    Returns (missing_messages, stale_warnings, latest_run_date_iso).
    """
    statuses: dict[str, StageCacheStatus] = {
        s.stage: s for s in inspect_project_cache(root, project.id)
    }

    latest_ts: str | None = None
    for st in statuses.values():
        if st.cached_at and (latest_ts is None or st.cached_at > latest_ts):
            latest_ts = st.cached_at
    latest_date = latest_ts[:10] if latest_ts else None

    if project.presentation is None or not project.presentation.requires_stages:
        return [], [], latest_date

    missing: list[str] = []
    warnings: list[str] = []

    for req_stage in project.presentation.requires_stages:
        st = statuses.get(req_stage)
        if st is None:
            missing.append(f"stage '{req_stage}' is not defined in project.yaml")
            continue
        missing_outs = [out for out, exists in st.outputs_present.items() if not exists]
        if missing_outs:
            missing.append(f"{req_stage}: missing {', '.join(missing_outs)}")
        elif st.state == "stale":
            warnings.append(
                f"{project.id}/{req_stage}: using cached outputs ({st.cached_at or 'unknown time'}), "
                f"but cache is stale ({'; '.join(st.reasons)})"
            )

    return missing, warnings, latest_date


def _copy_tree_filtered(src: Path, dst: Path, *, ignore_names: set[str] | None = None) -> None:
    if dst.exists():
        shutil.rmtree(dst)
    ignored = ignore_names or set()

    def _ignore(_directory: str, names: list[str]) -> set[str]:
        return {n for n in names if n in ignored}

    shutil.copytree(src, dst, ignore=_ignore)


def _entry_wikilink_target(kind: str, entity_id: str) -> str:
    """Return the canonical wikilink target (URN) for an entry."""
    return f"{kind}:{entity_id}"


def _attach_wikilink_meta(meta: dict[str, Any], target: str) -> None:
    """Inject a <meta name="kb-wikilink"> tag into Quarto frontmatter for entry detail pages."""
    entry = {"text": f'<meta name="kb-wikilink" content="{html.escape(target, quote=True)}">'}
    fmt = meta.get("format")
    if isinstance(fmt, dict) and isinstance(fmt.get("html"), dict) and "include-in-header" in fmt["html"]:
        html_cfg = dict(fmt["html"])
        existing = html_cfg["include-in-header"]
        html_cfg["include-in-header"] = (
            [*existing, entry] if isinstance(existing, list) else [existing, entry]
        )
        meta["format"] = {**fmt, "html": html_cfg}
        return
    existing = meta.get("include-in-header")
    if existing is None:
        meta["include-in-header"] = [entry]
    elif isinstance(existing, list):
        meta["include-in-header"] = [*existing, entry]
    else:
        meta["include-in-header"] = [existing, entry]


def _prepare_project_qmd(
    project: Project,
    raw_qmd: str,
    repo: RepositoryData,
    *,
    has_bib: bool,
    public_paths: set[str] | None = None,
) -> str:
    """Normalize frontmatter, resolve wikilinks, and link public files to source.html."""
    meta, body, err = parse_frontmatter(raw_qmd)
    if err or meta is None:
        meta = {}
        body = raw_qmd

    staged_meta = dict(meta)
    staged_meta.setdefault("title", project.title)
    if project.summary and "subtitle" not in staged_meta and "description" not in staged_meta:
        staged_meta["subtitle"] = project.summary
    if project.tags and "categories" not in staged_meta:
        staged_meta["categories"] = list(project.tags)
    if has_bib:
        staged_meta["bibliography"] = "../../references.bib"
    else:
        staged_meta.pop("bibliography", None)
    _attach_wikilink_meta(staged_meta, _entry_wikilink_target("project", project.id))

    resolved_body = resolve_wikilinks_for_presentation(
        body,
        repo,
        current_project_id=project.id,
    )
    if public_paths:
        resolved_body = link_public_project_files(resolved_body, public_paths)
        source_btn = (
            '[Browse source files](source.html)'
            '{target="_blank" .btn .btn-outline-primary .btn-sm .kb-source-btn}'
        )
        existing_footer = staged_meta.get("margin-footer")
        if existing_footer is None:
            staged_meta["margin-footer"] = source_btn
        elif isinstance(existing_footer, list):
            staged_meta["margin-footer"] = [source_btn, *existing_footer]
        else:
            staged_meta["margin-footer"] = [source_btn, str(existing_footer)]

    # Append a compact linked-notes block when the project links notes
    if project.notes:
        notes_by_id = {n.id: n for n in repo.notes}
        note_items = [
            f"- [{notes_by_id[nid].title}]({_entity_href('note', nid, from_kind='project')})"
            for nid in project.notes
            if nid in notes_by_id
        ]
        if note_items and "## Related Notes" not in resolved_body:
            resolved_body = (
                resolved_body.rstrip()
                + "\n\n## Related Notes\n\n"
                + "\n".join(note_items)
                + "\n"
            )

    frontmatter_yaml = yaml.safe_dump(staged_meta, sort_keys=False, allow_unicode=True).strip()
    return f"---\n{frontmatter_yaml}\n---\n\n{resolved_body.lstrip()}"


def _make_placeholder_qmd(
    project: Project,
    missing_reasons: list[str],
    *,
    public_file_count: int = 0,
) -> str:
    meta: dict[str, Any] = {
        "title": project.title,
        "description": project.summary,
    }
    if project.tags:
        meta["categories"] = list(project.tags)
    _attach_wikilink_meta(meta, _entry_wikilink_target("project", project.id))
    if public_file_count > 0:
        meta["margin-footer"] = (
            '[Browse source files](source.html)'
            '{target="_blank" .btn .btn-outline-primary .btn-sm .kb-source-btn}'
        )
    fm = yaml.safe_dump(meta, sort_keys=False, allow_unicode=True).strip()
    reasons_md = "\n".join(f"- {r}" for r in missing_reasons)
    return (
        f"---\n{fm}\n---\n\n"
        "::: {.callout-note}\n"
        "## Computation Outputs Not Yet Generated\n\n"
        "This showcase is waiting on cached stage outputs:\n\n"
        f"{reasons_md}\n\n"
        "Run the project pipeline and re-render:\n\n"
        "```bash\n"
        f"uv run kb run {project.id}\n"
        f"uv run kb show {project.id}\n"
        "```\n"
        ":::\n\n"
        "## Overview\n\n"
        f"{project.summary}\n"
    )


def _topic_display_name(topic_slug: str) -> str:
    return " ".join(part.capitalize() for part in topic_slug.split("-")) if topic_slug else "General"


def _note_stage_entry_name(note: Note) -> str:
    return "index.ipynb" if note.source_format == "ipynb" else "index.qmd"


def _estimate_reading_minutes(body: str) -> int:
    words = len(re.findall(r"\S+", body))
    return max(1, round(words / 200))


_NOTES_TABLE_EJS = r"""```{=html}
<div class="kb-notes-table-wrap">
<table class="kb-notes-table">
  <thead>
    <tr>
      <th>updated</th>
      <th>title</th>
      <th>description</th>
      <th>tags</th>
      <th class="kb-nt-col-length">length</th>
    </tr>
  </thead>
  <tbody class="list">
  <% for (const item of items) { %>
    <tr <%= metadataAttrs(item) %>>
      <td class="kb-nt-date listing-date"><%= item.date || "—" %></td>
      <td class="kb-nt-title-cell">
        <a class="kb-nt-title listing-title" href="<%- item.path %>"><%= item.title %></a>
        <% if (item.topic) { %><span class="kb-nt-topic"><%= item.topic %></span><% } %>
      </td>
      <td class="kb-nt-desc listing-description"><%= item.description || "" %></td>
      <td class="kb-nt-tags-cell">
        <div class="kb-nt-tags listing-categories">
          <% for (const tag of (item.tags || [])) { %>
            <span class="kb-nt-tag"><%= tag %></span>
          <% } %>
        </div>
      </td>
      <td class="kb-nt-length"><%= item.length || "" %></td>
    </tr>
  <% } %>
  </tbody>
</table>
</div>
```
"""

_PROJECTS_LIST_EJS = r"""```{=html}
<div class="list kb-project-list">
<% for (const item of items) { %>
  <a class="kb-project-card<%= item.image ? '' : ' kb-project-card--no-thumb' %>" <%= metadataAttrs(item) %> href="<%- item.path %>">
    <% if (item.image) { %>
      <div class="kb-project-media">
        <img class="kb-project-thumb" src="<%- item.image %>" alt="<%= item.title %>" />
      </div>
    <% } %>
    <div class="kb-project-body">
      <div class="kb-project-title listing-title"><%= item.title %></div>
      <% if (item.description) { %>
        <div class="kb-project-desc listing-description"><%= item.description %></div>
      <% } %>
      <div class="kb-project-foot">
        <div class="kb-project-tags listing-categories">
          <% for (const cat of (item.categories || [])) { %>
            <span class="kb-project-tag"><%= cat %></span>
          <% } %>
        </div>
        <% if (item.date) { %>
          <span class="kb-project-date listing-date"><%= item.date %></span>
        <% } %>
      </div>
    </div>
  </a>
<% } %>
</div>
```
"""

def _build_collections_ejs(cards_by_path: dict[str, str]) -> str:
    """Build the Quarto collections listing EJS wrapper around shared card HTML."""
    cards_json = (
        json.dumps(cards_by_path, ensure_ascii=True)
        .replace("<", "\\u003c")
        .replace(">", "\\u003e")
    )
    return (
        "```{=html}\n"
        "<%\n"
        f"const _cardsByPath = {cards_json};\n"
        "%>\n"
        '<div class="list kb-collection-grid">\n'
        "<% for (const item of items) { %>\n"
        '  <a class="kb-col-card" <%= metadataAttrs(item) %> href="<%- item.path %>"><%= _cardsByPath[item.path] || "" %></a>\n'
        "<% } %>\n"
        "</div>\n"
        "```\n"
    )


def _write_site_scaffold(stage_dir: Path, paths: RepoPaths, repo: RepositoryData) -> bool:
    """Write _quarto.yml (lo-fi dark/light themes + topic-grouped Notes sidebar) and copy references.bib."""
    stage_dir.mkdir(parents=True, exist_ok=True)
    has_bib = False
    if paths.references_file.is_file():
        shutil.copy2(paths.references_file, stage_dir / "references.bib")
        has_bib = True

    assets_dir = stage_dir / "assets"
    assets_dir.mkdir(parents=True, exist_ok=True)
    _copy_tree_filtered(Path(__file__).with_name("fonts"), assets_dir / "fonts")
    (assets_dir / "brand.svg").write_text(BRAND_ICON_SVG, encoding="utf-8")
    (assets_dir / "brand-light.svg").write_text(BRAND_ICON_LIGHT_SVG, encoding="utf-8")
    (assets_dir / "theme-sync.html").write_text(THEME_SYNC_SCRIPT_HTML, encoding="utf-8")
    (stage_dir / "lofi-dark.scss").write_text(LOFI_DARK_THEME_SCSS, encoding="utf-8")
    (stage_dir / "lofi-light.scss").write_text(LOFI_LIGHT_THEME_SCSS, encoding="utf-8")

    notes_assets = paths.notes_dir / "assets"
    if notes_assets.is_dir():
        _copy_tree_filtered(notes_assets, stage_dir / "notes" / "assets")

    # Build topic-grouped sidebar for notes/ from the 1-level notes/<topic>/ folders
    notes_by_topic: dict[str, list[Note]] = {}
    for note in repo.notes:
        notes_by_topic.setdefault(note.topic or "general", []).append(note)

    sidebar_contents: list[Any] = [
        {"text": "all notes", "href": "notes/index.qmd"},
    ]
    for topic_slug in sorted(notes_by_topic):
        topic_notes = sorted(notes_by_topic[topic_slug], key=lambda n: n.title.lower())
        sidebar_contents.append(
            {
                "section": _topic_display_name(topic_slug),
                "contents": [
                    {
                        "text": n.title,
                        "href": f"notes/{n.id}/{_note_stage_entry_name(n)}",
                    }
                    for n in topic_notes
                ],
            }
        )

    site_title = repo.site.title if repo.site is not None else "atlas"

    quarto_cfg: dict[str, Any] = {
        "project": {
            "type": "website",
            "output-dir": "../site",
            "render": [
                "index.qmd",
                "notes/index.qmd",
                "notes/*/index.qmd",
                "notes/*/index.ipynb",
                "projects/index.qmd",
                "projects/*/index.qmd",
                "collections/index.qmd",
                "collections/*/index.qmd",
            ],
            "resources": ["assets/**", "thumbnails/**", "notes/assets/**"],
        },
        "website": {
            "title": site_title,
            "favicon": "assets/brand.svg",
            "search": False,
            "navbar": {
                "title": site_title,
                "logo": {
                    "light": "assets/brand-light.svg",
                    "dark": "assets/brand.svg",
                },
                "logo-alt": f"{site_title} home",
                "left": [
                    {"href": "notes/index.qmd", "text": "notes"},
                    {"href": "projects/index.qmd", "text": "projects"},
                    {"href": "collections/index.qmd", "text": "collections"},
                ],
            },
            "sidebar": [
                {
                    "id": "notes",
                    "title": "notes",
                    "style": "docked",
                    "contents": sidebar_contents,
                }
            ],
        },
        "format": {
            "html": {
                "theme": {
                    "dark": ["darkly", "lofi-dark.scss"],
                    "light": ["flatly", "lofi-light.scss"],
                },
                "highlight-style": "github",
                "css": "assets/fonts/fonts.css",
                "toc": True,
                "code-fold": False,
                "include-after-body": [
                    {"file": "assets/theme-sync.html"},
                ],
            }
        },
    }
    (stage_dir / "_quarto.yml").write_text(
        yaml.safe_dump(quarto_cfg, sort_keys=False),
        encoding="utf-8",
    )
    return has_bib


def _strip_leading_h1(markdown_body: str, title: str) -> str:
    """Drop a redundant top '# Title' heading since Quarto renders title from frontmatter."""
    stripped = markdown_body.lstrip()
    lines = stripped.splitlines()
    if lines and lines[0].startswith("# "):
        h1_text = lines[0][2:].strip().lower()
        if h1_text == title.strip().lower() or title.strip().lower() in h1_text:
            return "\n".join(lines[1:]).lstrip()
    return stripped


def _split_lines_keepends(text: str) -> list[str]:
    if not text:
        return []
    return text.splitlines(keepends=True)


def _escape_md_table_cell(text: str) -> str:
    """Collapse whitespace and escape pipe characters so a string fits safely in a Markdown table cell."""
    collapsed = " ".join(text.split())
    return collapsed.replace("|", r"\|")


def _file_mtime_date(path: Path) -> str | None:
    try:
        return datetime.date.fromtimestamp(path.stat().st_mtime).isoformat()
    except OSError:
        return None


def _note_last_modified(root: Path, note: Note) -> str:
    if note.updated:
        return note.updated
    if note.created:
        return note.created
    return _file_mtime_date(root / note.file_path) or "—"


def _project_last_modified(
    root: Path,
    project: Project,
    cache_dates: dict[str, str | None],
) -> str:
    cached = cache_dates.get(project.id)
    if cached:
        return cached
    candidates = [root / project.file_path]
    if project.presentation is not None:
        candidates.append(root / project.dir_path / project.presentation.entry)
    mtimes = [d for p in candidates if (d := _file_mtime_date(p)) is not None]
    return max(mtimes) if mtimes else "—"


def _stage_notes_and_collections(
    root: Path,
    stage_dir: Path,
    repo: RepositoryData,
    *,
    has_bib: bool,
) -> None:
    """Stage all notes (.ipynb and .qmd/.md), collections, and their listing pages."""
    notes_by_id = {n.id: n for n in repo.notes}
    projects_by_id = {p.id: p for p in repo.projects}

    # Build reverse maps (collection memberships + project backlinks)
    collections_for_note: dict[str, list[tuple[Collection, int]]] = {}
    for col in repo.collections:
        for pos, item in enumerate(col.items, start=1):
            if item.kind == "note":
                collections_for_note.setdefault(item.target_id, []).append((col, pos))

    projects_for_note: dict[str, list[Project]] = {}
    for proj in repo.projects:
        if proj.presentation is None:
            continue
        for nid in proj.notes:
            projects_for_note.setdefault(nid, []).append(proj)

    # 1. Stage individual notes
    note_listings: list[dict[str, Any]] = []
    for note in repo.notes:
        note_dir = stage_dir / "notes" / note.id
        if note_dir.exists():
            shutil.rmtree(note_dir)
        note_dir.mkdir(parents=True, exist_ok=True)

        categories = list(dict.fromkeys([*( [note.topic] if note.topic else [] ), *note.tags]))
        meta: dict[str, Any] = {
            "title": note.title,
        }
        if note.summary:
            meta["subtitle"] = note.summary
        if categories:
            meta["categories"] = categories
        if note.updated or note.created:
            meta["date"] = note.updated or note.created
        if has_bib:
            meta["bibliography"] = "../../references.bib"
        _attach_wikilink_meta(meta, _entry_wikilink_target("note", note.id))

        extra_sections: list[str] = []

        if note.prerequisites:
            prereq_links = [
                f"- [{notes_by_id[pid].title}]({_entity_href('note', pid, from_kind='note')})"
                for pid in note.prerequisites
                if pid in notes_by_id
            ]
            if prereq_links:
                extra_sections.append("## Prerequisites\n\n" + "\n".join(prereq_links))

        if note.related:
            rel_links = [
                f"- [{notes_by_id[rid].title}]({_entity_href('note', rid, from_kind='note')})"
                for rid in note.related
                if rid in notes_by_id
            ]
            if rel_links:
                extra_sections.append("## Related Notes\n\n" + "\n".join(rel_links))

        linked_projects = projects_for_note.get(note.id, [])
        if linked_projects:
            proj_links = [
                f"- [{p.title}]({_entity_href('project', p.id, from_kind='note')})"
                for p in linked_projects
            ]
            extra_sections.append("## Projects\n\n" + "\n".join(proj_links))

        memberships = collections_for_note.get(note.id, [])
        if memberships:
            collection_links = [
                f"- [{col.title}]({_entity_href('collection', col.id, from_kind='note')}) (item #{pos})"
                for col, pos in memberships
            ]
            extra_sections.append("## Collections\n\n" + "\n".join(collection_links))

        if has_bib and note.references and "{#refs}" not in note.body:
            extra_sections.append("## References\n\n::: {#refs}\n:::")

        if note.source_format == "ipynb":
            meta["execute"] = {"enabled": False}
            src_nb = json.loads((root / note.file_path).read_text(encoding="utf-8"))
            staged_nb = copy.deepcopy(src_nb)
            fm = yaml.safe_dump(meta, sort_keys=False, allow_unicode=True).strip()
            fm_text = f"---\n{fm}\n---"

            cells = staged_nb.get("cells") or []
            if cells and isinstance(cells[0], dict) and cells[0].get("cell_type") == "raw":
                cells[0]["source"] = _split_lines_keepends(fm_text)
            else:
                cells.insert(0, {"cell_type": "raw", "metadata": {}, "source": _split_lines_keepends(fm_text)})

            first_md_seen = False
            for cell in cells[1:]:
                if not isinstance(cell, dict) or cell.get("cell_type") != "markdown":
                    continue
                raw_src = cell.get("source", "")
                md_text = "".join(raw_src) if isinstance(raw_src, list) else str(raw_src)
                if not first_md_seen:
                    md_text = _strip_leading_h1(md_text, note.title)
                    first_md_seen = True
                md_text = resolve_wikilinks_for_presentation(md_text, repo, from_kind="note")
                cell["source"] = _split_lines_keepends(md_text)

            if extra_sections:
                cells.append(
                    {
                        "cell_type": "markdown",
                        "metadata": {},
                        "source": _split_lines_keepends("\n\n".join(extra_sections) + "\n"),
                    }
                )
            staged_nb["cells"] = cells
            (note_dir / "index.ipynb").write_text(
                json.dumps(staged_nb, indent=1, ensure_ascii=False) + "\n",
                encoding="utf-8",
            )
        else:
            body = _strip_leading_h1(note.body, note.title)
            body = resolve_wikilinks_for_presentation(body, repo, from_kind="note")
            if extra_sections:
                body = body.rstrip() + "\n\n" + "\n\n".join(extra_sections) + "\n"
            fm = yaml.safe_dump(meta, sort_keys=False, allow_unicode=True).strip()
            (note_dir / "index.qmd").write_text(f"---\n{fm}\n---\n\n{body}", encoding="utf-8")

        listing_cats = list(
            dict.fromkeys([*( [note.topic] if note.topic else [] ), *note.tags])
        )
        mins = _estimate_reading_minutes(note.body)
        entry: dict[str, Any] = {
            "path": f"{note.id}/index.html",
            "title": note.title,
            "description": note.summary,
            "topic": note.topic or "",
            "tags": list(note.tags),
            "categories": listing_cats,
            "length": f"{mins} min",
        }
        if note.updated or note.created:
            entry["date"] = note.updated or note.created
        note_listings.append(entry)

    # Sort notes latest-first by updated/created date (breaking ties by title)
    note_listings.sort(key=lambda e: str(e.get("title", "")).lower())
    note_listings.sort(key=lambda e: str(e.get("date", "")), reverse=True)

    # Notes listing tab (notes/index.qmd) — searchable table layout
    notes_dir = stage_dir / "notes"
    notes_dir.mkdir(parents=True, exist_ok=True)
    (notes_dir / "notes.yaml").write_text(
        yaml.safe_dump(note_listings, sort_keys=False, allow_unicode=True),
        encoding="utf-8",
    )
    (notes_dir / "notes.ejs").write_text(_NOTES_TABLE_EJS, encoding="utf-8")
    (notes_dir / "index.qmd").write_text(
        "---\n"
        'title: "notes"\n'
        'subtitle: "concepts, derivations, methods, and self-contained technical references"\n'
        "page-layout: full\n"
        "body-classes: kb-section-index\n"
        "listing:\n"
        "  id: notes-list\n"
        "  contents: notes.yaml\n"
        "  template: notes.ejs\n"
        "  categories: true\n"
        "  sort-ui: [date, title]\n"
        "  filter-ui: true\n"
        "  fields: [date, title, description, categories]\n"
        "---\n\n"
        "::: {#notes-list}\n"
        ":::\n",
        encoding="utf-8",
    )

    # 2. Stage individual collections + Collections listing tab (collections/index.qmd)
    project_cache_dates: dict[str, str | None] = {}
    for proj in repo.projects:
        _, _, latest_date = _check_required_stage_outputs(root, proj)
        project_cache_dates[proj.id] = latest_date

    note_titles = {n.id: n.title for n in repo.notes}
    project_titles = {p.id: p.title for p in repo.projects}

    collection_listings: list[dict[str, Any]] = []
    collection_cards_by_path: dict[str, str] = {}
    for col in repo.collections:
        col_dir = stage_dir / "collections" / col.id
        col_dir.mkdir(parents=True, exist_ok=True)

        col_prose_for_cites = "\n\n".join(
            p for p in (col.overview, *(it.note for it in col.items)) if p
        )
        col_has_citations = bool(has_bib and extract_citations(col_prose_for_cites))

        col_meta: dict[str, Any] = {
            "title": col.title,
            "subtitle": col.description,
        }
        if col.tags:
            col_meta["categories"] = list(col.tags)
        if col_has_citations:
            col_meta["bibliography"] = "../../references.bib"
        _attach_wikilink_meta(col_meta, _entry_wikilink_target("collection", col.id))

        table_rows: list[str] = []
        for idx, item in enumerate(col.items, start=1):
            if item.kind == "note" and item.target_id in notes_by_id:
                target = notes_by_id[item.target_id]
                href = _entity_href("note", item.target_id, from_kind="collection")
                title_cell = f"[{_escape_md_table_cell(target.title)}]({href})"
                summary_raw = item.note or target.summary
                last_mod = _note_last_modified(root, target)
            elif item.kind == "project" and item.target_id in projects_by_id:
                target_p = projects_by_id[item.target_id]
                href = _entity_href("project", item.target_id, from_kind="collection")
                title_cell = (
                    f"[{_escape_md_table_cell(target_p.title)}]({href})"
                    " [project]{.kb-kind-pill}"
                )
                summary_raw = item.note or target_p.summary
                last_mod = _project_last_modified(root, target_p, project_cache_dates)
            else:
                title_cell = f"`{item.urn}`"
                if item.kind == "project":
                    title_cell += " [project]{.kb-kind-pill}"
                summary_raw = item.note
                last_mod = "—"

            summary_resolved = resolve_wikilinks_for_presentation(
                summary_raw, repo, from_kind="collection"
            )
            summary_cell = _escape_md_table_cell(summary_resolved) or "—"
            table_rows.append(f"| {idx} | {title_cell} | {summary_cell} | {last_mod} |")

        body_sections: list[str] = []
        if col.overview:
            resolved_overview = resolve_wikilinks_for_presentation(
                col.overview, repo, from_kind="collection"
            )
            body_sections.append(f"## Overview\n\n{resolved_overview}")

        if table_rows:
            table_md = "\n".join(
                [
                    "::: {.kb-collection-table}",
                    "| # | Title | Summary | Last Modified |",
                    "|--:|---|---|---:|",
                    *table_rows,
                    ":::",
                ]
            )
            body_sections.append(f"## Content\n\n{table_md}")
        else:
            body_sections.append("## Content\n\n_No items yet._")

        if col_has_citations and "{#refs}" not in col.overview:
            body_sections.append("## References\n\n::: {#refs}\n:::")

        fm = yaml.safe_dump(col_meta, sort_keys=False, allow_unicode=True).strip()
        col_body = "\n\n".join(body_sections) + "\n"
        (col_dir / "index.qmd").write_text(f"---\n{fm}\n---\n\n{col_body}", encoding="utf-8")

        col_path = f"{col.id}/index.html"
        col_entry: dict[str, Any] = {
            "path": col_path,
            "title": col.title,
            "description": col.description,
            "categories": list(dict.fromkeys([col.status, *col.tags])),
        }
        if col.importance is not None:
            col_entry["importance"] = col.importance
        collection_listings.append(col_entry)
        collection_cards_by_path[col_path] = render_collection_card_inner_html(
            col, note_titles, project_titles
        )

    collections_dir = stage_dir / "collections"
    collections_dir.mkdir(parents=True, exist_ok=True)
    (collections_dir / "collections.yaml").write_text(
        yaml.safe_dump(collection_listings, sort_keys=False, allow_unicode=True),
        encoding="utf-8",
    )
    (collections_dir / "collections.ejs").write_text(
        _build_collections_ejs(collection_cards_by_path), encoding="utf-8"
    )
    (collections_dir / "index.qmd").write_text(
        "---\n"
        'title: "collections"\n'
        'subtitle: "study paths based on existing notes and projects"\n'
        "page-layout: full\n"
        "body-classes: kb-section-index\n"
        "listing:\n"
        "  id: collections-list\n"
        "  contents: collections.yaml\n"
        "  template: collections.ejs\n"
        "  categories: true\n"
        "  sort-ui: [title]\n"
        "  filter-ui: true\n"
        "  fields: [title, description, categories]\n"
        "---\n\n"
        "::: {#collections-list}\n"
        ":::\n",
        encoding="utf-8",
    )


def _stage_project(
    root: Path,
    stage_dir: Path,
    project: Project,
    repo: RepositoryData,
    *,
    has_bib: bool,
    placeholder_reasons: list[str] | None = None,
) -> str | None:
    """Stage one project into build/quarto-stage/projects/<id>/ and return relative thumbnail path."""
    proj_src_dir = (root / project.dir_path).resolve()
    proj_stage_dir = stage_dir / "projects" / project.id
    if proj_stage_dir.exists():
        shutil.rmtree(proj_stage_dir)
    proj_stage_dir.mkdir(parents=True, exist_ok=True)

    public_files = collect_public_project_files(root, project)
    public_paths = {pf.rel_path for pf in public_files}

    if placeholder_reasons is not None:
        (proj_stage_dir / "index.qmd").write_text(
            _make_placeholder_qmd(project, placeholder_reasons, public_file_count=len(public_paths)),
            encoding="utf-8",
        )
        return None

    assert project.presentation is not None
    entry_file = proj_src_dir / project.presentation.entry
    if not entry_file.is_file():
        raise PresentationError(
            f"Presentation entry '{project.presentation.entry}' not found for project '{project.id}'."
        )

    # Copy outputs (excluding .cache/) and optional static assets/figures folders
    outputs_src = proj_src_dir / "outputs"
    if outputs_src.is_dir():
        _copy_tree_filtered(outputs_src, proj_stage_dir / "outputs", ignore_names={".cache"})
    for static_sub in ("assets", "figures"):
        sub_src = proj_src_dir / static_sub
        if sub_src.is_dir():
            _copy_tree_filtered(sub_src, proj_stage_dir / static_sub)

    raw_qmd = entry_file.read_text(encoding="utf-8")
    prepared_qmd = _prepare_project_qmd(
        project,
        raw_qmd,
        repo,
        has_bib=has_bib,
        public_paths=public_paths,
    )
    (proj_stage_dir / "index.qmd").write_text(prepared_qmd, encoding="utf-8")

    # Copy optional thumbnail into stage_dir/thumbnails/ so the grid hub always finds it
    if project.presentation.thumbnail:
        thumb_src = proj_src_dir / project.presentation.thumbnail
        if thumb_src.is_file():
            thumbs_dir = stage_dir / "thumbnails"
            thumbs_dir.mkdir(parents=True, exist_ok=True)
            thumb_name = f"{project.id}{thumb_src.suffix}"
            shutil.copy2(thumb_src, thumbs_dir / thumb_name)
            return f"thumbnails/{thumb_name}"
    return None


def _write_hub_files(
    stage_dir: Path,
    repo: RepositoryData,
    project_listing_entries: list[dict[str, Any]],
    project_thumbnails: dict[str, str | None],
) -> None:
    # Projects tab listing (projects/index.qmd) — horizontal cards with thumbnail on left
    projects_dir = stage_dir / "projects"
    projects_dir.mkdir(parents=True, exist_ok=True)
    (projects_dir / "projects.yaml").write_text(
        yaml.safe_dump(project_listing_entries, sort_keys=False, allow_unicode=True),
        encoding="utf-8",
    )
    (projects_dir / "projects.ejs").write_text(_PROJECTS_LIST_EJS, encoding="utf-8")
    (projects_dir / "index.qmd").write_text(
        "---\n"
        'title: "projects"\n'
        'subtitle: "reproducible computational experiments, models, and mathematical explorations"\n'
        "page-layout: full\n"
        "body-classes: kb-section-index\n"
        "listing:\n"
        "  id: projects\n"
        "  contents: projects.yaml\n"
        "  template: projects.ejs\n"
        "  categories: true\n"
        "  sort-ui: [title, date]\n"
        "  filter-ui: true\n"
        "  fields: [image, title, description, categories, date]\n"
        "---\n\n"
        "::: {#projects}\n"
        ":::\n",
        encoding="utf-8",
    )

    # Home page (index.qmd) with instant search bar + example chips + Featured Projects & Notes
    (stage_dir / "index.qmd").write_text(
        build_home_qmd(repo, project_thumbnails),
        encoding="utf-8",
    )


def _invoke_quarto(stage_dir: Path, target: str | None = None, *, quiet: bool = False) -> None:
    quarto_bin = shutil.which("quarto")
    if not quarto_bin:
        raise PresentationError(
            "Quarto CLI ('quarto') was not found on PATH. Install Quarto to render HTML showcases."
        )

    cmd = [quarto_bin, "render"]
    if target is not None:
        cmd.append(target)

    env = os.environ.copy()
    env["QUARTO_PYTHON"] = sys.executable

    proc = subprocess.run(
        cmd,
        cwd=stage_dir,
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )
    if proc.returncode != 0:
        err_text = (proc.stderr or proc.stdout or "").strip()
        raise PresentationError(f"Quarto render failed (exit {proc.returncode}):\n{err_text}")
    if not quiet and proc.stdout.strip():
        # Quarto writes progress to stderr; only surface errors above
        pass


def render_project_showcase(
    root: Path,
    project_id: str,
    *,
    auto_run: bool = False,
    open_browser: bool = False,
    quiet: bool = False,
) -> RenderResult:
    """Render one project's Quarto HTML showcase using cached computation outputs."""
    root = root.resolve()
    paths = RepoPaths(root)
    repo = load_repository(root)

    project = next((p for p in repo.projects if p.id == project_id), None)
    if project is None:
        available = ", ".join(p.id for p in repo.projects) or "(none)"
        raise PresentationError(
            f"Project '{project_id}' not found. Available projects: {available}."
        )
    if project.presentation is None:
        raise PresentationError(
            f"Project '{project_id}' does not define a 'presentation' section in project.yaml."
        )

    missing, warnings, _ = _check_required_stage_outputs(root, project)
    if missing:
        if auto_run:
            for req_stage in project.presentation.requires_stages:
                run_project(root, project.id, stage=req_stage, quiet=quiet)
            missing, warnings, _ = _check_required_stage_outputs(root, project)
        if missing:
            raise PresentationError(
                f"Required outputs are missing for '{project.id}' ({'; '.join(missing)}). "
                f"Run 'uv run kb run {project.id}' first or pass '--run'."
            )

    if not quiet:
        for warn in warnings:
            print(f"[WARN] {warn}")

    stage_dir = paths.quarto_stage_dir
    has_bib = _write_site_scaffold(stage_dir, paths, repo)
    _stage_notes_and_collections(root, stage_dir, repo, has_bib=has_bib)
    _stage_project(root, stage_dir, project, repo, has_bib=has_bib)
    for nav_stub in (stage_dir / "index.qmd", stage_dir / "projects" / "index.qmd"):
        if not nav_stub.is_file():
            nav_stub.parent.mkdir(parents=True, exist_ok=True)
            nav_stub.write_text("---\ntitle: Projects\n---\n", encoding="utf-8")

    _invoke_quarto(stage_dir, target=f"projects/{project.id}/index.qmd", quiet=quiet)

    output_html = paths.site_dir / "projects" / project.id / "index.html"
    if not output_html.is_file():
        raise PresentationError(
            f"Quarto finished without producing expected output: {paths.rel(output_html)}"
        )

    write_project_source_explorer(
        root,
        project,
        paths.site_dir / "projects" / project.id / "source.html",
    )

    if open_browser:
        webbrowser.open(output_html.as_uri())

    return RenderResult(
        mode="project",
        output_html=paths.rel(output_html),
        rendered_projects=[project.id],
        warnings=warnings,
    )


def render_all_showcases(
    root: Path,
    *,
    auto_run: bool = False,
    open_browser: bool = False,
    quiet: bool = False,
) -> RenderResult:
    """Render the searchable/tag-filterable Quarto grid hub and all project showcases."""
    root = root.resolve()
    paths = RepoPaths(root)
    repo = load_repository(root)

    stage_dir = paths.quarto_stage_dir
    if stage_dir.exists():
        shutil.rmtree(stage_dir)
    has_bib = _write_site_scaffold(stage_dir, paths, repo)

    rendered_projects: list[str] = []
    placeholder_projects: list[str] = []
    all_warnings: list[str] = []
    listing_entries: list[dict[str, Any]] = []
    project_thumbnails: dict[str, str | None] = {}

    for project in repo.projects:
        if project.presentation is None:
            continue

        missing, warnings, latest_date = _check_required_stage_outputs(root, project)
        if missing and auto_run and project.presentation.requires_stages:
            for req_stage in project.presentation.requires_stages:
                run_project(root, project.id, stage=req_stage, quiet=quiet)
            missing, warnings, latest_date = _check_required_stage_outputs(root, project)

        all_warnings.extend(warnings)
        if not quiet:
            for warn in warnings:
                print(f"[WARN] {warn}")

        categories = list(dict.fromkeys(project.tags))
        if missing:
            thumb_rel = _stage_project(
                root,
                stage_dir,
                project,
                repo,
                has_bib=has_bib,
                placeholder_reasons=missing,
            )
            placeholder_projects.append(project.id)
            categories.append("not-run")
        else:
            thumb_rel = _stage_project(
                root,
                stage_dir,
                project,
                repo,
                has_bib=has_bib,
            )
            rendered_projects.append(project.id)

        project_thumbnails[project.id] = thumb_rel
        entry: dict[str, Any] = {
            "path": f"{project.id}/index.html",
            "title": project.title,
            "description": project.summary,
            "categories": categories,
        }
        if latest_date:
            entry["date"] = latest_date
        if thumb_rel:
            entry["image"] = f"../{thumb_rel}"
        listing_entries.append(entry)

    _stage_notes_and_collections(root, stage_dir, repo, has_bib=has_bib)
    _write_hub_files(stage_dir, repo, listing_entries, project_thumbnails)
    _invoke_quarto(stage_dir, target=None, quiet=quiet)

    hub_html = paths.site_dir / "index.html"
    if not hub_html.is_file():
        raise PresentationError(
            f"Quarto finished without producing expected hub page: {paths.rel(hub_html)}"
        )

    for project in repo.projects:
        if project.presentation is not None:
            write_project_source_explorer(
                root,
                project,
                paths.site_dir / "projects" / project.id / "source.html",
            )

    if open_browser:
        webbrowser.open(hub_html.as_uri())

    return RenderResult(
        mode="all",
        output_html=paths.rel(hub_html),
        rendered_projects=rendered_projects,
        placeholder_projects=placeholder_projects,
        warnings=all_warnings,
    )
