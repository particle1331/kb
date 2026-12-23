"""Quarto presentation compiler for individual project showcases and the --all grid hub."""

from __future__ import annotations

import copy
import datetime
import html
import json
import os
import posixpath
import re
import shutil
import subprocess
import sys
from time import monotonic
import webbrowser
from dataclasses import dataclass, field
from pathlib import Path
from textwrap import indent
from typing import Any

import yaml

from kb.guide import GUIDE_CSS, GUIDE_JS, GUIDE_MARKUP
from kb.learning import Session, load_sessions, project_learning, project_progress
from kb.learning_site import (
    LEARNING_CSS,
    render_course_learning,
    render_curriculum_tracks,
    render_learning_board,
    render_learning_home,
    render_lesson_learning,
    render_track_navigation,
)
from kb.loader import RepositoryData, load_repository, parse_frontmatter
from kb.paths import RepoPaths
from kb.runner import (
    StageCacheStatus,
    inspect_project_cache,
    run_project,
)
from kb.schemas import Collection, Lesson, Note, Project, School, extract_citations, parse_ref
from kb.site_home import build_home_qmd
from kb.site_build import SiteBuild, paint, status
from kb.site_routes import authored_course_codes, collection_page_path, lesson_anchor, lesson_filename, lesson_page_path
from kb.site_theme import (
    BRAND_ICON_LIGHT_SVG,
    BRAND_ICON_SVG,
    FAVICON_DARK_SVG,
    FAVICON_SVG,
    LOFI_DARK_THEME_SCSS,
    LOFI_LIGHT_THEME_SCSS,
    NOTES_PAGINATION_SCRIPT_HTML,
    THEME_SYNC_SCRIPT_HTML,
    render_collection_card_html,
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

_PLAN_DONE_ICON = "eo-circle-green-checkmark.svg"
_PLAN_DONE_CREDIT = (
    "[Checkmark by Emoji One](https://commons.wikimedia.org/wiki/File:Eo_circle_green_checkmark.svg) "
    "· [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/) · Unmodified"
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
    rebuilt_pages: int = 0
    reused_pages: int = 0

    def to_dict(self) -> dict[str, Any]:
        return {
            "mode": self.mode,
            "output_html": self.output_html,
            "rendered_projects": self.rendered_projects,
            "placeholder_projects": self.placeholder_projects,
            "warnings": self.warnings,
            "rebuilt_pages": self.rebuilt_pages,
            "reused_pages": self.reused_pages,
        }


def _entity_href(
    target_kind: str, target_id: str, *, from_kind: str, courses: dict[str, str] | None = None,
) -> str:
    """Compute a relative HTML href from a rendered page (depth 2) or root (depth 0)."""
    if target_kind == "collection":
        path = collection_page_path(target_id, courses or ())
        return path if from_kind == "root" else f"../../{path}"
    folder_map = {"note": "notes", "project": "projects"}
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
    courses = authored_course_codes(repo.curriculum)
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
            href = _entity_href("collection", target_id, from_kind=origin_kind, courses=courses)
            return f"[{label}]({href})"

        return alias or target_id

    return _CODE_OR_MATH_OR_WIKILINK_RE.sub(_replace, markdown_text)


def resolve_imported_note_links(markdown: str, note: Note, repo: RepositoryData, root: Path) -> str:
    """Relocate relative links from imported Markdown without changing authored bytes.

    The source_path metadata identifies each document's original location, independent
    of whether the import directory still exists.
    """
    source = note.raw_metadata.get("source_path")
    if not isinstance(source, str):
        return markdown
    destinations = {}
    for other in repo.notes:
        path = other.raw_metadata.get("source_path")
        if isinstance(path, str):
            destinations[path] = _entity_href("note", other.id, from_kind="note")
    for project in repo.projects:
        prefix = project.raw_metadata.get("source_path")
        if isinstance(prefix, str):
            viewer = f"../../projects/{project.id}/source.html"
            for public in collect_public_project_files(root, project):
                destinations[posixpath.join(prefix, public.rel_path)] = f"{viewer}#{public.rel_path}"

    def relocate(match: re.Match[str]) -> str:
        href = match.group("href")
        if not href or href.startswith(("#", "/")) or ":" in href:
            return match.group(0)
        path, sep, anchor = href.partition("#")
        target = posixpath.normpath(posixpath.join(posixpath.dirname(source), path))
        destination = destinations.get(target) or destinations.get(posixpath.join(target, "README.md"))
        if destination:
            if sep and "#" not in destination:
                destination += "#" + anchor
            return f"[{match.group('label')}]({destination})"
        return match.group(0)

    return _SOURCE_LINK_RE.sub(relocate, markdown)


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


def _copy_tree_filtered(
    src: Path, dst: Path, *, ignore_names: set[str] | None = None,
    public_entries: set[Path] | None = None,
) -> None:
    if dst.exists():
        shutil.rmtree(dst)
    if src.is_symlink():
        return
    ignored = ignore_names or set()

    def _ignore(directory: str, names: list[str]) -> set[str]:
        parent = Path(directory)
        return {
            n for n in names
            if n in ignored or (entry := parent / n).is_symlink()
            or (public_entries is not None and entry not in public_entries)
        }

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


def _set_roadmap_layout(meta: dict[str, Any], project: Project) -> None:
    if project.roadmap is not None:
        meta["page-layout"] = "full"
        body_classes = meta.get("body-classes") or ""
        if isinstance(body_classes, list):
            meta["body-classes"] = [*body_classes, "kb-roadmap-page"]
        else:
            meta["body-classes"] = f"{body_classes} kb-roadmap-page".strip()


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
    _set_roadmap_layout(staged_meta, project)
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
            '{target="_blank" .kb-source-btn}'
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
    has_bib: bool = False,
) -> str:
    meta: dict[str, Any] = {
        "title": project.title,
        "description": project.summary,
    }
    if project.tags:
        meta["categories"] = list(project.tags)
    if has_bib:
        meta["bibliography"] = "../../references.bib"
    _set_roadmap_layout(meta, project)
    _attach_wikilink_meta(meta, _entry_wikilink_target("project", project.id))
    if public_file_count > 0:
        meta["margin-footer"] = (
            '[Browse source files](source.html)'
            '{target="_blank" .kb-source-btn}'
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
        f"kb run {project.id}\n"
        f"kb show {project.id}\n"
        "```\n"
        ":::\n\n"
        "## Overview\n\n"
        f"{project.summary}\n"
    )


def _note_stage_entry_name(note: Note) -> str:
    return "index.ipynb" if note.source_format == "ipynb" else "index.qmd"


def _estimate_reading_minutes(body: str) -> int:
    words = len(re.findall(r"\S+", body))
    return max(1, round(words / 200))


_NOTES_LIST_EJS = r"""```{=html}
<div class="list kb-notes-list">
  <% for (const item of items) { %>
    <div class="kb-note-entry kb-entry-row" <%= metadataAttrs(item) %>>
      <div>
        <a class="kb-row-title listing-title" href="<%- item.path %>"><%= item.title %></a>
        <% if (item.description) { %>
          <div class="kb-nt-desc listing-description"><%= item.description %></div>
        <% } %>
        <div class="kb-tags listing-categories">
          <% if (item.topic) { %><span class="kb-topic"><%= item.topic %></span><% } %>
          <% for (const tag of (item.tags || [])) { %><span class="kb-tag"><%= tag %></span><% } %>
          <% if (item.length) { %><span class="kb-nt-length"><%= item.length %> read</span><% } %>
        </div>
      </div>
      <div class="kb-nt-date listing-date"><%= item.date || "" %></div>
    </div>
  <% } %>
</div>
```
"""

_PROJECTS_LIST_EJS = r"""```{=html}
<div class="list kb-project-list">
<% for (const item of items) { %>
  <a class="kb-project-card kb-entry-row" <%= metadataAttrs(item) %> href="<%- item.path %>">
    <div class="kb-project-body">
      <span class="kb-row-title listing-title"><%= item.title %></span>
      <% if (item.description) { %>
        <div class="kb-project-desc listing-description"><%= item.description %></div>
      <% } %>
      <div class="kb-tags listing-categories">
        <% if (item.date) { %>
          <span class="listing-date"><%= item.date %></span>
        <% } %>
        <% for (const cat of (item.categories || [])) { %>
          <span class="kb-tag"><%= cat %></span>
        <% } %>
      </div>
    </div>
    <% if (item.image) { %>
      <img class="kb-project-thumb" src="<%- item.image %>" alt="" loading="lazy">
    <% } %>
  </a>
<% } %>
</div>
```
"""

def _build_collections_ejs(cards_by_path: dict[str, str]) -> str:
    """Build the Quarto collections listing EJS wrapper around shared row HTML."""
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
        '<div class="list kb-collection-list">\n'
        "<% for (const item of items) { %>\n"
        '  <a class="kb-col-card kb-entry-row" <%= metadataAttrs(item) %> href="<%- item.path %>"><%= _cardsByPath[item.path] || "" %></a>\n'
        "<% } %>\n"
        "</div>\n"
        "```\n"
    )


def _write_site_scaffold(stage_dir: Path, paths: RepoPaths, repo: RepositoryData) -> bool:
    """Write _quarto.yml (dark/light themes + topic-grouped Notes sidebar) and copy references.bib."""
    stage_dir.mkdir(parents=True, exist_ok=True)
    has_bib = False
    if paths.references_file.is_file():
        shutil.copy2(paths.references_file, stage_dir / "references.bib")
        has_bib = True

    assets_dir = stage_dir / "assets"
    assets_dir.mkdir(parents=True, exist_ok=True)
    (assets_dir / "brand.svg").write_text(BRAND_ICON_SVG, encoding="utf-8")
    (assets_dir / "brand-light.svg").write_text(BRAND_ICON_LIGHT_SVG, encoding="utf-8")
    (assets_dir / "favicon.svg").write_text(FAVICON_SVG, encoding="utf-8")
    (assets_dir / "favicon-dark.svg").write_text(FAVICON_DARK_SVG, encoding="utf-8")
    (assets_dir / "theme-sync.html").write_text(THEME_SYNC_SCRIPT_HTML, encoding="utf-8")
    (assets_dir / "notes-pagination.html").write_text(NOTES_PAGINATION_SCRIPT_HTML, encoding="utf-8")
    (assets_dir / "guide.html").write_text(
        f"<style>\n{GUIDE_CSS}</style>\n{GUIDE_MARKUP}\n<script>\n{GUIDE_JS}</script>\n",
        encoding="utf-8",
    )
    if repo.curriculum is not None:
        (assets_dir / "learning.css").write_text(LEARNING_CSS, encoding="utf-8")
    if repo.curriculum is not None or any(project.roadmap is not None for project in repo.projects):
        shutil.copyfile(Path(__file__).with_name("assets") / _PLAN_DONE_ICON, assets_dir / _PLAN_DONE_ICON)
    (stage_dir / "lofi-dark.scss").write_text(LOFI_DARK_THEME_SCSS, encoding="utf-8")
    (stage_dir / "lofi-light.scss").write_text(LOFI_LIGHT_THEME_SCSS, encoding="utf-8")

    notes_assets = paths.notes_dir / "assets"
    if notes_assets.is_dir():
        _copy_tree_filtered(notes_assets, stage_dir / "notes" / "assets")

    # Build topic-grouped sidebar for notes/ from the 1-level notes/<topic>/ folders
    notes_by_topic: dict[str, list[Note]] = {}
    for note in repo.notes:
        notes_by_topic.setdefault(note.topic or "general", []).append(note)

    sidebar_contents: list[dict[str, Any]] = []
    for topic_slug in sorted(notes_by_topic):
        topic_notes = sorted(notes_by_topic[topic_slug], key=lambda n: n.title.lower())
        sidebar_contents.append(
            {
                "section": topic_slug,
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
                "collections/*/index.qmd",
                "collections/*/lesson-*.qmd",
                *(
                    ["curriculum/index.qmd", "curriculum/board.qmd", "curriculum/*/index.qmd", "curriculum/*/lesson-*.qmd"]
                    if repo.curriculum is not None else ["collections/index.qmd"]
                ),
            ],
            "resources": ["assets/**", "thumbnails/**", "notes/assets/**"],
        },
        "language": {
            "listing-page-field-categories": "categories",
            "listing-page-category-all": "all",
        },
        "website": {
            "title": site_title,
            "favicon": "assets/favicon.svg",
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
                    {
                        "href": "curriculum/index.qmd" if repo.curriculum is not None else "collections/index.qmd",
                        "text": "curriculum" if repo.curriculum is not None else "collections",
                    },
                ],
            },
            "sidebar": [
                {
                    "id": "notes",
                    "title": "Notes",
                    "style": "docked",
                    "contents": sidebar_contents,
                }
            ],
        },
        "format": {
            "html": {
                "theme": {
                    "light": ["flatly", "lofi-light.scss"],
                    "dark": ["darkly", "lofi-dark.scss"],
                },
                "respect-user-color-scheme": False,
                "highlight-style": "github",
                "toc": True,
                "code-fold": False,
                **({"css": "assets/learning.css"} if repo.curriculum is not None else {}),
                "include-after-body": [
                    {"file": "assets/theme-sync.html"},
                    {"file": "assets/notes-pagination.html"},
                    {"file": "assets/guide.html"},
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


def _md_inline_text(text: str) -> str:
    """Escape plain source labels for a generated Markdown heading or link."""
    collapsed = html.escape(" ".join(text.split()), quote=False)
    return re.sub(r"([\\`*_$#~^\[\]{}])", r"\\\1", collapsed)


def _plan_done_icon(alt: str) -> str:
    return f'<img src="../../assets/{_PLAN_DONE_ICON}" width="20" height="20" alt="{html.escape(alt)}">'


def _project_roadmap_qmd(
    project: Project, repo: RepositoryData, sessions: list[Session],
) -> str:
    roadmap = project.roadmap
    if roadmap is None:
        return ""

    progress = project_progress(repo, project, sessions)
    milestones = {item.id: item for item in roadmap.milestones}
    courses = authored_course_codes(repo.curriculum)
    course_lessons = {
        f"{collection.id}/{lesson.id}": lesson
        for collection in repo.collections for lesson in collection.lessons
    }
    sections = [
        "## Roadmap",
        f"**{progress['done']} of {progress['total']} milestones complete.**"
        + (f" · {_md_inline_text(project.language)}" if project.language else ""),
    ]
    if next_id := progress["next_milestone"]:
        title = _md_inline_text(milestones[next_id].title)
        sections.append(f"**[Continue: {title}](#milestone-{next_id})**")

    sections.append(
        '```{=html}\n'
        '<div class="kb-course-table-scroll" role="region" aria-label="Milestone table" tabindex="0">\n'
        '<table class="kb-course-table kb-roadmap-table" aria-labelledby="roadmap">\n'
        '<thead><tr><th class="kb-roadmap-milestone" scope="col">Milestone</th>'
        '<th scope="col">Task</th><th class="kb-roadmap-resources" scope="col">Resources</th>'
        '<th class="kb-roadmap-status" scope="col">Status</th></tr></thead>\n'
        '<tbody>\n```'
    )
    for idx, item in enumerate(roadmap.milestones, start=1):
        state = progress["milestones"][item.id]
        label = {
            "up-next": "Up next", "underway": "Underway", "review": "Ready for review",
            "done": "Complete", "not-started": "Not started",
        }[state["state"]]
        anchor = f"milestone-{html.escape(item.id)}"
        sections.append(
            '```{=html}\n<tr><td>\n'
            f'<h3 id="{anchor}" class="kb-course-lesson-title">'
            f'<span class="kb-course-lesson-number">{idx:02}</span> '
            f'<a href="#{anchor}">{html.escape(item.title)}</a></h3>\n'
            f'<p class="kb-course-lesson-meta">{html.escape(item.mode.title())}</p>\n'
            '</td><td class="kb-roadmap-task">\n```'
        )
        sections.append(item.objective)
        if state["next_action"]:
            sections.append(f"**Saved next action:** {_md_inline_text(state['next_action'])}")
        if handout := item.body.strip():
            sections.append(f":::: {{.kb-roadmap-handout}}\n\n{handout}\n\n::::")

        sections.append('```{=html}\n</td><td class="kb-roadmap-resources">\n```')
        links = []
        if item.depends_on:
            requirements = ", ".join(
                f"[{_md_inline_text(milestones[dep].title)}](#milestone-{dep})"
                for dep in item.depends_on if dep in milestones
            )
            if requirements:
                links.append(f"**Builds on:** {requirements}")
        if item.lesson and (lesson := course_lessons.get(item.lesson)):
            course_id = item.lesson.split("/", 1)[0]
            href = lesson_page_path(course_id, lesson.id, courses)
            links.append(f"**Curriculum:** [{_md_inline_text(lesson.title)}](../../{href})")
        sections.extend(links or ["—"])

        status = _plan_done_icon(label) if state["state"] == "done" else html.escape(label)
        sections.append(f'```{{=html}}\n</td><td class="kb-roadmap-status">{status}</td></tr>\n```')

    sections.append('```{=html}\n</tbody></table>\n</div>\n```')
    if progress["done"]:
        sections.append(f"::: {{.kb-course-credits}}\n{_PLAN_DONE_CREDIT}\n:::")

    if roadmap.repositories or roadmap.videos:
        references = [
            f"- [{_md_inline_text(source.title)}](<{source.url}>) · commit `{source.commit}`"
            for source in roadmap.repositories
        ] + [
            f"- [{_md_inline_text(video.title)}](<{video.url}>) · video"
            for video in roadmap.videos
        ]
        sections.extend(("## Upstream references", "\n".join(references)))
    return "\n\n".join(sections) + "\n"


def _material_table(rows: list[str], label: str) -> str:
    """Wrap each materials table in the existing keyboard-scrollable region."""
    return "\n".join(
        [
            f'::: {{.kb-collection-table role="region" aria-label="{html.escape(label)}" tabindex="0"}}',
            "| # | Title | Summary | Updated |",
            "|--:|---|---|---:|",
            *rows,
            ":::",
        ]
    )


def _school_paths_html(
    school: School, collections: dict[str, Collection], state: dict[str, Any] | None,
) -> str:
    """One visible sequence, with additional paths available on demand."""
    progress = next((s for s in state["schools"] if s["id"] == school.id), None) if state else None
    upcoming = progress["next"] if progress else None
    parts = []
    for index, (path, entries) in enumerate(school.paths):
        assert path is not None
        courses = [entry for entry in entries if not entry.is_outline]
        count = len(courses)
        pending = not count
        current = upcoming and any(entry.id == upcoming["course_id"] for entry in courses)
        title = html.escape(path.title)
        if index:
            label = "Planned" if pending else f"{count} course{'s' if count != 1 else ''}"
            parts.append(
                f'<details class="kb-path-option"{" open" if current else ""}>'
                f'<summary>{title} <span>{label}</span></summary>'
            )
        else:
            parts.append(f'<div class="kb-path-main"><h3>{title}</h3>')
        parts.append(f'<p class="kb-path-outcome">{html.escape(path.outcome)}</p>')
        if current:
            action = "Resume" if progress["last_session_date"] else "Start"
            parts.append(
                f'<a class="kb-path-start" href="{upcoming["course_id"]}/{lesson_filename(upcoming["lesson_id"])}">'
                f'{action}: {html.escape(upcoming["title"])} →</a>'
            )
        parts.append('<ol class="kb-path-steps">')
        for entry in entries:
            if entry.is_outline:
                parts.append(f'<li><span>{html.escape(entry.code)} · {html.escape(entry.title)} (planned)'
                             f'</span><p>{html.escape(entry.question)}</p></li>')
                continue
            course = collections[entry.id]
            total = len(course.lessons)
            done = state["courses"][entry.id]["done"] if state else 0
            covered = f"{done} / {total} done" if done else f"{total} lesson{'s' if total != 1 else ''}"
            parts.append(
                f'<li><a href="{course.id}/index.html"><span class="kb-course-code">{html.escape(entry.code)}</span>'
                f'<span>{html.escape(course.title)}</span><small>{covered}</small></a>'
                f'<p>{html.escape(course.description)}</p></li>'
            )
        parts.append("</ol></details>" if index else "</ol></div>")
        if index == 0 and len(school.paths) > 1:
            label = "Optional paths" if any(not e.is_outline for _, g in school.paths[1:] for e in g) else "Planned paths"
            parts.append(f'<h3 class="kb-path-more">{label}</h3>')
    return "\n".join(parts)


def _path_navigation(repo: RepositoryData) -> dict[str, tuple[str, str]]:
    """Course position and adjacent links, derived solely from the catalog order."""
    result = {}
    collections = {col.id: col for col in repo.collections}
    for school in repo.curriculum.schools if repo.curriculum else ():
        for index, (path, group) in enumerate(school.paths):
            if path is None:
                continue
            entries = [entry for entry in group if not entry.is_outline]
            for pos, entry in enumerate(entries):
                label = "Optional path" if index else "Main path"
                back = f"../index.html#school-{school.id}"
                header = (
                    f'<p class="kb-path-position"><a href="{back}">← {html.escape(school.title)}</a>'
                    f' · {label}: {html.escape(path.title)} · {pos + 1} of {len(entries)}</p>'
                )
                links = []
                if pos:
                    prev = entries[pos - 1]
                    links.append(f'<a href="../{prev.id}/index.html">← {html.escape(collections[prev.id].title)}</a>')
                if pos + 1 < len(entries):
                    nxt = entries[pos + 1]
                    links.append(f'<a href="../{nxt.id}/index.html">Next: {html.escape(collections[nxt.id].title)} →</a>')
                else:
                    links.append(f'<a href="{back}">End of path · Browse {html.escape(school.title)} →</a>')
                footer = '<nav class="kb-path-nav" aria-label="Course sequence">' + "".join(links) + "</nav>"
                result[entry.id] = (header, footer)
    return result


def _curriculum_index_qmd(
    repo: RepositoryData,
    note_titles: dict[str, str],
    project_titles: dict[str, str],
    learning_state: dict[str, Any] | None = None,
) -> str:
    """Render the ordered school catalog at the Curriculum route."""
    assert repo.curriculum is not None
    collections = {col.id: col for col in repo.collections}
    sections: list[str] = []
    authored: set[str] = set()
    if any(s.courses and s.courses[0].path for s in repo.curriculum.schools):
        jumps = "".join(f'<a href="#school-{s.id}">{html.escape(s.title)}</a>' for s in repo.curriculum.schools)
        sections.append(f'```{{=html}}\n<nav class="kb-path-nav" aria-label="Schools">{jumps}</nav>\n```')

    for school in repo.curriculum.schools:
        body = [f"<p>{html.escape(school.purpose)}</p>"] if school.purpose else []
        progress = next((s for s in learning_state["schools"] if s["id"] == school.id), None) if learning_state else None
        has_tracks = bool(progress and progress.get("tracks"))
        if has_tracks:
            body.append(render_curriculum_tracks(progress, learning_state))
        if school.courses and school.courses[0].path:
            authored.update(entry.id for entry in school.courses if not entry.is_outline)
            if has_tracks:
                body.append('<details class="kb-path-option"><summary>Full sequential roadmap &amp; optional electives</summary>'
                            + _school_paths_html(school, collections, learning_state) + '</details>')
            else:
                body.append(_school_paths_html(school, collections, learning_state))
            sections.append(
                f"## {_md_inline_text(school.title)} {{#school-{school.id}}}\n\n"
                "```{=html}\n" + "\n".join(body) + "\n```"
            )
            continue
        cards: list[str] = []
        for entry in school.courses:
            if entry.is_outline:
                cards.append(
                    '<article class="kb-col-card kb-entry-row kb-planned-course">'
                    '<p class="kb-planned-title">'
                    f'<span class="kb-course-code">{html.escape(entry.code)}</span> '
                    f'{html.escape(entry.title)}</p>'
                    f'<p class="kb-col-desc">{html.escape(entry.question)}</p>'
                    '<div class="kb-tags"><span>Planned</span></div></article>'
                )
            elif (col := collections.get(entry.id)) is not None:
                authored.add(col.id)
                cards.append(
                    render_collection_card_html(
                        col,
                        note_titles,
                        project_titles,
                        href=f"{col.id}/index.html",
                        course_code=entry.code,
                        show_importance=False,
                    )
                )

        if cards:
            catalog = '<div class="kb-collection-list">\n' + "\n".join(cards) + "\n</div>"
            body.append('<details class="kb-path-option"><summary>All courses</summary>' + catalog + '</details>'
                        if has_tracks else catalog)
        else:
            body.append("<p>No courses yet.</p>")
        sections.append(
            f"## {_md_inline_text(school.title)} {{#school-{school.id}}}\n\n"
            "```{=html}\n" + "\n".join(body) + "\n```"
        )

    if not sections:
        sections.append("No schools yet.")

    other_cards = [
        render_collection_card_html(
            col, note_titles, project_titles,
            href=f"../collections/{col.id}/index.html", show_importance=False,
        )
        for col in repo.collections
        if col.id not in authored and col.status != "paused"
    ]
    if other_cards:
        sections.append(
            "## Other reading paths\n\n"
            '```{=html}\n<div class="kb-collection-list">\n'
            + "\n".join(other_cards)
            + "\n</div>\n```"
        )

    return (
        "---\n"
        "title: curriculum\n"
        "subtitle: Study paths by school. Follow your next lesson in each track.\n"
        "aliases: [/collections/index.html]\n"
        "page-layout: full\n"
        "body-classes: kb-section-index\n"
        "---\n\n"
        "[Board →](board.html)\n\n"
        + "\n\n".join(sections) + "\n"
    )


def _lesson_listing(col: Collection, learning_state: dict[str, Any] | None) -> str:
    """Render abstracts only. Old fragments can still reach the matching lesson."""
    progress = learning_state["lessons"] if learning_state is not None else {}
    rows = []
    for index, lesson in enumerate(col.lessons, 1):
        abstract = lesson.abstract or lesson.question
        description = f'<p>{html.escape(abstract)}</p>' if abstract else ""
        minutes = f'<span>{lesson.minutes} min</span>' if lesson.minutes is not None else ""
        done = (
            '<span class="kb-lesson-list-done">Done</span>'
            if progress.get(f"{col.id}/{lesson.id}", {}).get("phase") == "done" else ""
        )
        rows.append(
            f'<li id="{lesson_anchor(lesson.id)}" class="kb-lesson-list-entry">'
            f'<span class="kb-lesson-list-number" aria-hidden="true">{index:02}</span>'
            f'<div><h3><a href="{lesson_filename(lesson.id)}">{html.escape(lesson.title)}</a></h3>{description}</div>'
            f'<div class="kb-lesson-list-meta">{minutes}{done}</div></li>'
        )
    return (
        '```{=html}\n<ol class="kb-lesson-list" role="list">\n' + "\n".join(rows) + "\n</ol>\n"
        # Keep bookmarks and legacy collection aliases that added #lesson-… working.
        '<script>\n'
        '  const linkedLesson = document.getElementById(location.hash.slice(1));\n'
        '  if (linkedLesson?.classList.contains("kb-lesson-list-entry")) {\n'
        '    location.replace(linkedLesson.querySelector("h3 a").href);\n'
        '  }\n'
        '</script>\n```'
    )


def _lesson_page_qmd(
    col: Collection,
    index: int,
    repo: RepositoryData,
    notes: list[tuple[str, str, str]],
    projects: list[tuple[str, str]],
    *,
    course_code: str | None,
    has_bib: bool,
    learning_state: dict[str, Any] | None,
) -> str:
    """Render one canonical lesson document, without the course overview around it."""
    lesson = col.lessons[index]
    state = learning_state["lessons"].get(f"{col.id}/{lesson.id}", {}) if learning_state else {}
    label = html.escape(f"{course_code} · {col.title}" if course_code else col.title)
    meta = [f"Lesson {index + 1} of {len(col.lessons)}"]
    if lesson.minutes:
        meta.append(f"{lesson.minutes} min")
    if state.get("phase") == "done":
        meta.append("Done")
    doc = [
        '```{=html}\n<nav class="kb-lesson-context" aria-label="Course">'
        f'<a href="index.html">← {label}</a><span>{" · ".join(meta)}</span></nav>\n```'
    ]
    if learning_state is not None:
        if mastery := render_lesson_learning(learning_state, col.id, lesson.id):
            doc.append(f"```{{=html}}\n{mastery}\n```")

    def resolve(text: str) -> str:
        return resolve_wikilinks_for_presentation(text, repo, from_kind="collection")

    if lesson.body:
        doc.append(resolve(lesson.body))
    if notes:
        note_kind = "Companion notes" if lesson.body else "Lesson reading"
        doc.append(f"## {note_kind}\n\n" + "\n".join(
            f"- [{_md_inline_text(title)}]({href})" + (f" — {description}" if description else "")
            for href, title, description in notes
        ))
    elif not lesson.body:
        doc.append("_This lesson has an exercise but no walkthrough yet._")
    doc.append("## Exercise\n\n" + resolve(lesson.objective))
    if lesson.answer:
        doc.extend([
            '```{=html}\n<details class="kb-lesson-check"><summary>Check your answer</summary>\n```',
            resolve(lesson.answer),
            '```{=html}\n</details>\n```',
        ])
    if lesson.resources or projects:
        doc.append("## Resources")
        if lesson.resources:
            doc.append(resolve(lesson.resources))
        if projects:
            doc.append("\n\n".join(
                f"- {link}" + (f"\n\n{indent(summary.strip(), '    ')}" if summary.strip() else "")
                for link, summary in projects
            ))
    meta_fields = {
        "title": lesson.title, "body-classes": "kb-lesson-page", "page-layout": "full",
        "toc": False, "html-math-method": "mathml",
    }
    if lesson.question:
        meta_fields["subtitle"] = lesson.question
    if has_bib and extract_citations("\n\n".join(doc)):
        meta_fields["bibliography"] = "../../references.bib"
        doc.append("## References\n\n::: {#refs}\n:::")
    links = []
    if index:
        links.append(_lesson_sequence_link(col.lessons[index - 1], previous=True))
    if index + 1 < len(col.lessons):
        links.append(_lesson_sequence_link(col.lessons[index + 1], previous=False))
    else:
        links.append('<a rel="up" href="index.html">Return to course overview →</a>')
    track_navigation = render_track_navigation(learning_state, col.id, lesson.id) if learning_state else ""
    doc.append('```{=html}\n' + (track_navigation or (
        '<nav class="kb-lesson-sequence" aria-label="Lesson sequence">' + "".join(links) + '</nav>'
    )) + '\n```')
    fm = yaml.safe_dump(meta_fields, sort_keys=False, allow_unicode=True).strip()
    return f"---\n{fm}\n---\n\n" + "\n\n".join(doc) + "\n"


def _lesson_sequence_link(lesson: Lesson, *, previous: bool) -> str:
    label, rel = ("← Previous", "prev") if previous else ("Next →", "next")
    return (
        f'<a rel="{rel}" href="{lesson_filename(lesson.id)}"><small>{label}</small>'
        f'{html.escape(lesson.title)}</a>'
    )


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
    learning_state: dict[str, Any] | None = None,
) -> None:
    """Stage all notes (.ipynb and .qmd/.md), collections, and their listing pages."""
    notes_by_id = {n.id: n for n in repo.notes}
    projects_by_id = {p.id: p for p in repo.projects}
    course_codes = authored_course_codes(repo.curriculum)

    # Derive note backlinks from the course and reading-path manifests.
    curriculum_for_note: dict[str, list[str]] = {}
    lessons_for_note: dict[str, list[str]] = {}
    reading_paths_for_note: dict[str, list[str]] = {}
    for col in repo.collections:
        course_href = _entity_href("collection", col.id, from_kind="note", courses=course_codes)
        lesson_titles = {lesson.id: lesson.title for lesson in col.lessons}
        for item in col.items:
            if item.kind != "note":
                continue
            label, href = col.title, course_href
            links = curriculum_for_note if col.id in course_codes else reading_paths_for_note
            if item.lesson and item.lesson in lesson_titles:
                label += f" · {lesson_titles[item.lesson]}"
                href = f"../../{lesson_page_path(col.id, item.lesson, course_codes)}"
                links = lessons_for_note
            links.setdefault(item.target_id, []).append(f"- [{_md_inline_text(label)}]({href})")

    projects_for_note: dict[str, list[Project]] = {}
    for proj in repo.projects:
        if proj.presentation is None and proj.featured:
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

        if curriculum_links := curriculum_for_note.get(note.id):
            extra_sections.append("## Curriculum\n\n" + "\n".join(curriculum_links))
        if reading_path_links := reading_paths_for_note.get(note.id):
            extra_sections.append("## Reading paths\n\n" + "\n".join(reading_path_links))

        if has_bib and note.references and "{#refs}" not in note.body:
            extra_sections.append("## References\n\n::: {#refs}\n:::")

        lesson_links = lessons_for_note.get(note.id, [])
        lesson_nav = ""
        if lesson_links:
            lesson_nav = "**Used in lessons:**\n\n" + "\n".join(lesson_links) + "\n\n"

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

            if lesson_nav:
                cells.insert(1, {
                    "cell_type": "markdown",
                    "metadata": {},
                    "source": _split_lines_keepends(lesson_nav),
                })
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
            body = resolve_imported_note_links(body, note, repo, root)
            body = lesson_nav + body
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

    # Notes listing tab (notes/index.qmd) — searchable dated entries
    notes_dir = stage_dir / "notes"
    notes_dir.mkdir(parents=True, exist_ok=True)
    (notes_dir / "notes.yaml").write_text(
        yaml.safe_dump(note_listings, sort_keys=False, allow_unicode=True),
        encoding="utf-8",
    )
    (notes_dir / "notes.ejs").write_text(_NOTES_LIST_EJS, encoding="utf-8")
    (notes_dir / "index.qmd").write_text(
        "---\n"
        'title: "notes"\n'
        'subtitle: "self-contained notebooks on concepts, derivations, and methods"\n'
        "page-layout: full\n"
        "sidebar: notes\n"
        "body-classes: kb-section-index\n"
        "listing:\n"
        "  id: notes-list\n"
        "  contents: notes.yaml\n"
        "  template: notes.ejs\n"
        "  page-size: 8\n"
        "  categories: true\n"
        "  sort-ui: [date, title]\n"
        "  filter-ui: true\n"
        "  fields: [date, title, description, categories]\n"
        "---\n\n"
        "::: {#notes-list}\n"
        ":::\n",
        encoding="utf-8",
    )

    # 2. Stage individual collections and the curriculum/collections index
    navigation = _path_navigation(repo)
    project_cache_dates: dict[str, str | None] = {}
    for proj in repo.projects:
        _, _, latest_date = _check_required_stage_outputs(root, proj)
        project_cache_dates[proj.id] = latest_date

    note_titles = {n.id: n.title for n in repo.notes}
    project_titles = {p.id: p.title for p in repo.projects}
    collection_listings: list[dict[str, Any]] = []
    collection_cards_by_path: dict[str, str] = {}
    for col in repo.collections:
        col_dir = (stage_dir / collection_page_path(col.id, course_codes)).parent
        col_dir.mkdir(parents=True, exist_ok=True)
        for stale in col_dir.glob("lesson-*.qmd"):
            stale.unlink()

        col_prose_for_cites = "\n\n".join(
            p
            for p in (
                col.overview,
                *(it.note for it in col.items if it.lesson is None),
            )
            if p
        )
        col_has_citations = bool(has_bib and extract_citations(col_prose_for_cites))

        course_code = course_codes.get(col.id)
        col_meta: dict[str, Any] = {
            "title": col.title,
            "subtitle": " · ".join(part for part in (course_code, col.description) if part),
        }
        if col.tags:
            col_meta["categories"] = list(col.tags)
        if course_code:
            col_meta["aliases"] = [f"/collections/{col.id}/index.html"]
        if col.lessons:
            col_meta.update({
                "body-classes": "kb-course-page",
                "page-layout": "full",
                "toc": False,
                "html-math-method": "mathml",
            })
        if col_has_citations:
            col_meta["bibliography"] = "../../references.bib"
        _attach_wikilink_meta(col_meta, _entry_wikilink_target("collection", col.id))

        further_rows: list[str] = []
        lesson_notes: dict[str, list[tuple[str, str, str]]] = {}
        project_materials: dict[str, list[tuple[str, str]]] = {}
        for idx, item in enumerate(col.items, start=1):
            if item.kind == "note" and item.target_id in notes_by_id:
                target = notes_by_id[item.target_id]
                href = _entity_href("note", item.target_id, from_kind="collection")
                if item.lesson is not None:
                    description = resolve_wikilinks_for_presentation(item.note, repo, from_kind="collection")
                    lesson_notes.setdefault(item.lesson, []).append((href, target.title, description))
                    continue
                title_cell = f"[{_md_inline_text(target.title)}]({href})"
                summary_raw = item.note or target.summary
                last_mod = _note_last_modified(root, target)
            elif item.kind == "project" and item.target_id in projects_by_id:
                target_p = projects_by_id[item.target_id]
                href = _entity_href("project", item.target_id, from_kind="collection")
                title_cell = (
                    f"[{_md_inline_text(target_p.title)}]({href})"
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
            if item.lesson is not None:
                project_materials.setdefault(item.lesson, []).append((title_cell, summary_resolved))
            else:
                summary_cell = _escape_md_table_cell(summary_resolved) or "—"
                further_rows.append(f"| {idx} | {_escape_md_table_cell(title_cell)} | {summary_cell} | {last_mod} |")

        body_sections: list[str] = []
        if col.id in navigation:
            body_sections.append(f"```{{=html}}\n{navigation[col.id][0]}\n```")
        elif course_code:
            body_sections.append("[← Curriculum](../index.html)")
        if col.overview:
            resolved_overview = resolve_wikilinks_for_presentation(
                col.overview, repo, from_kind="collection"
            )
            body_sections.append(f"## Overview\n\n{resolved_overview}")

        if course_code or col.lessons:
            body_sections.append("## Lessons")
            if learning_state is not None:
                if coverage := render_course_learning(learning_state, col.id):
                    body_sections.append(f"```{{=html}}\n{coverage}\n```")
            if col.lessons:
                body_sections.append(_lesson_listing(col, learning_state))
                for index, lesson in enumerate(col.lessons):
                    source = col_dir / Path(lesson_filename(lesson.id)).with_suffix(".qmd")
                    source.write_text(_lesson_page_qmd(
                        col, index, repo, lesson_notes.get(lesson.id, []),
                        project_materials.get(lesson.id, []), course_code=course_code,
                        has_bib=has_bib, learning_state=learning_state,
                    ), encoding="utf-8")
            else:
                body_sections.append("_No lessons yet._")
            if further_rows:
                body_sections.append(
                    "## Further material\n\n" + _material_table(further_rows, "Further material")
                )
        elif further_rows:
            body_sections.append("## Content\n\n" + _material_table(further_rows, "Collection contents"))
        else:
            body_sections.append("## Content\n\n_No items yet._")

        if col.id in navigation:
            body_sections.append(f"```{{=html}}\n{navigation[col.id][1]}\n```")
        if col_has_citations and "{#refs}" not in col.overview:
            body_sections.append("## References\n\n::: {#refs}\n:::")

        fm = yaml.safe_dump(col_meta, sort_keys=False, allow_unicode=True).strip()
        col_body = "\n\n".join(body_sections) + "\n"
        (col_dir / "index.qmd").write_text(f"---\n{fm}\n---\n\n{col_body}", encoding="utf-8")

        if repo.curriculum is not None:
            continue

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
    if repo.curriculum is not None:
        curriculum_dir = stage_dir / "curriculum"
        curriculum_dir.mkdir(parents=True, exist_ok=True)
        (curriculum_dir / "index.qmd").write_text(
            _curriculum_index_qmd(repo, note_titles, project_titles, learning_state),
            encoding="utf-8",
        )
        if learning_state is not None:
            (curriculum_dir / "board.qmd").write_text(
                "---\ntitle: learning board\npage-layout: full\ntoc: false\n"
                "aliases: [/collections/board.html]\n"
                "body-classes: kb-section-index\n---\n\n"
                f"```{{=html}}\n{render_learning_board(learning_state)}\n```\n",
                encoding="utf-8",
            )
        return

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
        'subtitle: "a suggested order for exploring related notes and projects”"\n'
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
    sessions: list[Session] | None = None,
) -> str | None:
    """Stage one project into build/quarto-stage/projects/<id>/ and return relative thumbnail path."""
    proj_src_dir = (root / project.dir_path).resolve()
    proj_stage_dir = stage_dir / "projects" / project.id
    if proj_stage_dir.exists():
        shutil.rmtree(proj_stage_dir)
    proj_stage_dir.mkdir(parents=True, exist_ok=True)

    public_files = collect_public_project_files(root, project)
    public_paths = {pf.rel_path for pf in public_files}
    roadmap_body = _project_roadmap_qmd(project, repo, sessions or [])
    if placeholder_reasons is None or roadmap_body:
        # Match the Source Explorer's public-file boundary for static source
        # assets. Cached outputs are handled separately below.
        public_entries = set()
        for path in public_paths:
            entry = Path(path)
            public_entries.add(proj_src_dir / entry)
            public_entries.update(proj_src_dir / parent for parent in entry.parents)
        for static_sub in ("assets", "figures"):
            sub_src = proj_src_dir / static_sub
            if sub_src in public_entries and sub_src.is_dir():
                _copy_tree_filtered(sub_src, proj_stage_dir / static_sub, public_entries=public_entries)

    if placeholder_reasons is not None:
        placeholder = _make_placeholder_qmd(
            project, placeholder_reasons, public_file_count=len(public_paths),
            has_bib=has_bib and bool(roadmap_body),
        )
        if roadmap_body:
            roadmap_body = resolve_wikilinks_for_presentation(roadmap_body, repo, current_project_id=project.id)
            placeholder += "\n" + link_public_project_files(roadmap_body, public_paths)
        (proj_stage_dir / "index.qmd").write_text(
            placeholder,
            encoding="utf-8",
        )
        return None

    assert project.presentation is not None
    entry_file = proj_src_dir / project.presentation.entry
    if not entry_file.is_file():
        raise PresentationError(
            f"Presentation entry '{project.presentation.entry}' not found for project '{project.id}'."
        )

    # Copy outputs (excluding .cache/) for the ready report.
    outputs_src = proj_src_dir / "outputs"
    if outputs_src.is_dir():
        _copy_tree_filtered(outputs_src, proj_stage_dir / "outputs", ignore_names={".cache"})
    raw_qmd = entry_file.read_text(encoding="utf-8")
    if roadmap_body:
        raw_qmd = raw_qmd.rstrip() + "\n\n" + roadmap_body
    prepared_qmd = _prepare_project_qmd(
        project,
        raw_qmd,
        repo,
        has_bib=has_bib,
        public_paths=public_paths,
    )
    (proj_stage_dir / "index.qmd").write_text(prepared_qmd, encoding="utf-8")

    # Copy the optional thumbnail into stage_dir/thumbnails/ for the portal listings.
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
    learning_state: dict[str, Any] | None = None,
) -> None:
    # Projects tab listing (projects/index.qmd) — summaries with optional thumbnails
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
        'subtitle: "guided engineering projects and reproducible computational experiments"\n'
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

    # Home page (index.qmd) with instant search and curated entries.
    (stage_dir / "index.qmd").write_text(
        build_home_qmd(
            repo, project_thumbnails,
            learning_html=render_learning_home(learning_state) if learning_state is not None else "",
        ),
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
    cmd.append("--no-clean")

    env = os.environ.copy()
    env["QUARTO_PYTHON"] = sys.executable

    start = monotonic()
    output: list[str] = []
    progress_line = False
    with subprocess.Popen(
        cmd, cwd=stage_dir, env=env, stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT, text=True, bufsize=1,
    ) as proc:
        assert proc.stdout is not None
        for line in proc.stdout:
            output.append(line)
            if quiet:
                continue
            clean = re.sub(r"\x1b\[[0-9;]*[A-Za-z]", "", line).strip()
            match = re.match(r"\[\s*(\d+)\s*/\s*(\d+)\]\s*(.*)", clean)
            if match:
                done, total = int(match[1]), int(match[2])
                filled = round(18 * done / max(total, 1))
                bar = "━" * filled + "─" * (18 - filled)
                message = f"  {bar} {done}/{total} · {monotonic() - start:.1f}s · {match[3]}"
                if sys.stderr.isatty():
                    width = shutil.get_terminal_size().columns
                    visible = message[:max(1, width - 1)]
                    visible = visible.replace(bar, paint(bar, "cyan"), 1)
                    print("\r\x1b[2K" + visible, end="", file=sys.stderr, flush=True)
                    progress_line = True
                else:
                    status(message)
            elif "WARN" in clean or "ERROR" in clean:
                if progress_line:
                    print(file=sys.stderr)
                    progress_line = False
                status(clean)
        returncode = proc.wait()
    if progress_line:
        print(file=sys.stderr)
    if returncode != 0:
        raise PresentationError(f"Quarto render failed (exit {returncode}):\n{''.join(output).strip()}")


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
        if not project.featured:
            output_html = paths.site_dir / "projects" / project.id / "source.html"
            write_project_source_explorer(root, project, output_html)
            if open_browser:
                webbrowser.open(output_html.as_uri())
            return RenderResult(mode="project", output_html=paths.rel(output_html), rendered_projects=[project.id])
        raise PresentationError(
            f"Project '{project_id}' does not define a 'presentation' section in project.yaml."
        )
    sessions: list[Session] = []
    if project.roadmap is not None:
        sessions, diagnostics = load_sessions(repo)
        if diagnostics:
            first = diagnostics[0]
            raise PresentationError(f"{first.path}: {first.message}")

    missing, warnings, _ = _check_required_stage_outputs(root, project)
    if missing:
        if auto_run:
            for req_stage in project.presentation.requires_stages:
                run_project(root, project.id, stage=req_stage, quiet=quiet)
            missing, warnings, _ = _check_required_stage_outputs(root, project)
        if missing and project.roadmap is None:
            raise PresentationError(
                f"Required outputs are missing for '{project.id}' ({'; '.join(missing)}). "
                f"Run 'kb run {project.id}' first or pass '--run'."
            )

    if not quiet:
        for warn in warnings:
            print(f"[WARN] {warn}")

    stage_dir = paths.quarto_stage_dir
    # A targeted showcase render bypasses the full-site dependency manifest.
    # Recheck the complete site on the next build rather than certify stale HTML.
    (paths.build_dir / "site-manifest.json").unlink(missing_ok=True)
    has_bib = _write_site_scaffold(stage_dir, paths, repo)
    learning_state = (
        project_learning(repo, sessions)
        if project.roadmap is not None and repo.curriculum is not None else None
    )
    _stage_notes_and_collections(root, stage_dir, repo, has_bib=has_bib, learning_state=learning_state)
    _stage_project(root, stage_dir, project, repo, has_bib=has_bib,
                   placeholder_reasons=missing or None, sessions=sessions)
    for nav_stub in (stage_dir / "index.qmd", stage_dir / "projects" / "index.qmd"):
        if not nav_stub.is_file():
            nav_stub.parent.mkdir(parents=True, exist_ok=True)
            nav_stub.write_text("---\ntitle: projects\n---\n", encoding="utf-8")

    if project.roadmap is not None:
        related_courses = {item.lesson.split("/", 1)[0] for item in project.roadmap.milestones if item.lesson}
        course_codes = authored_course_codes(repo.curriculum)
        for collection in repo.collections:
            if collection.id in related_courses:
                target = Path(collection_page_path(collection.id, course_codes)).with_suffix(".qmd")
                _invoke_quarto(stage_dir, target=target.as_posix(), quiet=quiet)
                for lesson in collection.lessons:
                    target = Path(lesson_page_path(collection.id, lesson.id, course_codes)).with_suffix(".qmd")
                    _invoke_quarto(stage_dir, target=target.as_posix(), quiet=quiet)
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
        rendered_projects=[] if missing else [project.id],
        placeholder_projects=[project.id] if missing else [],
        warnings=warnings,
    )


def render_all_showcases(
    root: Path,
    *,
    auto_run: bool = False,
    open_browser: bool = False,
    quiet: bool = False,
    full: bool = False,
) -> RenderResult:
    """Render the searchable/tag-filterable Quarto grid hub and all project showcases."""
    root = root.resolve()
    paths = RepoPaths(root)
    repo = load_repository(root)
    learning_state = None
    sessions: list[Session] = []
    if repo.curriculum is not None or any(project.roadmap is not None for project in repo.projects):
        sessions, diagnostics = load_sessions(repo)
        if diagnostics:
            first = diagnostics[0]
            raise PresentationError(f"{first.path}: {first.message}")
        if repo.curriculum is not None:
            learning_state = project_learning(repo, sessions)

    site_build = SiteBuild(paths.build_dir, full=full, quiet=quiet)
    status("[STAGE] Preparing site inputs…", quiet=quiet)
    with site_build as stage_dir:
        has_bib = _write_site_scaffold(stage_dir, paths, repo)

        rendered_projects: list[str] = []
        placeholder_projects: list[str] = []
        all_warnings: list[str] = []
        listing_entries: list[dict[str, Any]] = []
        project_thumbnails: dict[str, str | None] = {}

        for project in repo.projects:
            if project.presentation is None:
                if not project.featured:
                    project_dir = stage_dir / "projects" / project.id
                    project_dir.mkdir(parents=True, exist_ok=True)
                    fm = yaml.safe_dump({"title": project.title}, allow_unicode=True).strip()
                    (project_dir / "index.qmd").write_text(
                        f"---\n{fm}\n---\n\n[Browse source files](source.html)\n", encoding="utf-8",
                    )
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
                    sessions=sessions,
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
                    sessions=sessions,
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
            if project.featured:
                listing_entries.append(entry)

        _stage_notes_and_collections(root, stage_dir, repo, has_bib=has_bib, learning_state=learning_state)
        _write_hub_files(stage_dir, repo, listing_entries, project_thumbnails, learning_state)
        site_build.render(_invoke_quarto)

    hub_html = paths.site_dir / "index.html"
    if not hub_html.is_file():
        raise PresentationError(
            f"Quarto finished without producing expected hub page: {paths.rel(hub_html)}"
        )

    for project in repo.projects:
        if project.presentation is not None or not project.featured:
            write_project_source_explorer(
                root,
                project,
                paths.site_dir / "projects" / project.id / "source.html",
            )

    site_build.commit()

    if open_browser:
        webbrowser.open(hub_html.as_uri())

    return RenderResult(
        mode="all",
        output_html=paths.rel(hub_html),
        rendered_projects=rendered_projects,
        placeholder_projects=placeholder_projects,
        warnings=all_warnings,
        rebuilt_pages=site_build.rebuilt,
        reused_pages=site_build.reused,
    )
