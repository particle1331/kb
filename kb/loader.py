"""Filesystem scanner and parser for notes, collections, projects, and BibTeX references."""

from __future__ import annotations

import datetime
import json
import re
from collections.abc import Iterator
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

import yaml

from kb.paths import RepoPaths
from kb.schemas import (
    Collection,
    CollectionItem,
    CourseEntry,
    Curriculum,
    Diagnostic,
    HomeConfig,
    Lesson,
    Note,
    PROJECT_MILESTONE_MODES,
    PresentationSpec,
    Project,
    ProjectMilestone,
    ProjectRepository,
    ProjectRoadmap,
    ProjectVideo,
    Reference,
    School,
    SiteConfig,
    StageSpec,
    StudyPath,
    StudyTrack,
    is_valid_slug,
    parse_ref,
)
from kb.source_explorer import GitIgnoreMatcher

NOTE_EXTENSIONS = frozenset({".ipynb", ".qmd", ".md"})
_FRONTMATTER_RE = re.compile(r"\A---[ \t]*\r?\n(.*?)\r?\n---[ \t]*(?:\r?\n|\Z)", re.DOTALL)
_BIB_HEADER_RE = re.compile(r"@([A-Za-z]+)\s*\{\s*([^,\s}]+)\s*,")
_BIB_FIELD_RE = re.compile(r"([A-Za-z][A-Za-z0-9_-]*)\s*=\s*")


@dataclass
class RepositoryData:
    """All source entities loaded from a repository, plus any load/parse diagnostics."""

    paths: RepoPaths
    notes: list[Note] = field(default_factory=list)
    collections: list[Collection] = field(default_factory=list)
    projects: list[Project] = field(default_factory=list)
    references: dict[str, Reference] = field(default_factory=dict)
    site: SiteConfig | None = None
    diagnostics: list[Diagnostic] = field(default_factory=list)
    curriculum: Curriculum | None = None


def _learning_field(
    data: dict, key: str, expected: type, location: str, path: str, diagnostics: list[Diagnostic],
    *, optional: bool = False,
) -> Any:
    """Read one field from the curriculum or the learning extension of a collection."""
    if optional and key not in data:
        return None
    value = data.get(key)
    description = {str: "a non-empty string", list: "a list", int: "a positive integer"}
    if (
        not isinstance(value, expected)
        or (expected is str and not value.strip())
        or (expected is int and (isinstance(value, bool) or value <= 0))
    ):
        diagnostics.append(Diagnostic(
            level="error", code="invalid-learning-field", path=path,
            message=f"'{location}.{key}' must be {description[expected]}.",
        ))
        return None
    return value.strip() if expected is str else value


def _learning_mappings(
    entries: list[Any], location: str, path: str, diagnostics: list[Diagnostic],
) -> Iterator[tuple[str, dict[str, Any]]]:
    for idx, entry in enumerate(entries, start=1):
        where = f"{location}[{idx}]"
        if not isinstance(entry, dict):
            diagnostics.append(Diagnostic(
                level="error", code="invalid-learning-field", path=path,
                message=f"'{where}' must be a mapping.",
            ))
            continue
        yield where, entry


def _load_lessons(meta: dict, path: str, diagnostics: list[Diagnostic]) -> tuple[Lesson, ...]:
    raw = _learning_field(meta, "lessons", list, "collection", path, diagnostics, optional=True)
    lessons = []
    for where, entry in _learning_mappings(raw or [], "lessons", path, diagnostics):
        values = [
            _learning_field(entry, key, str, where, path, diagnostics)
            for key in ("id", "title", "objective")
        ]
        minutes = _learning_field(entry, "minutes", int, where, path, diagnostics, optional=True)
        question = _learning_field(entry, "question", str, where, path, diagnostics, optional=True)
        resources = _learning_field(entry, "resources", str, where, path, diagnostics, optional=True)
        body = _learning_field(entry, "body", str, where, path, diagnostics, optional=True)
        answer = _learning_field(entry, "answer", str, where, path, diagnostics, optional=True)
        abstract = _learning_field(entry, "abstract", str, where, path, diagnostics, optional=True)
        if all(values):
            lessons.append(Lesson(*values, minutes=minutes, question=question,
                                  resources=resources, body=body, answer=answer, abstract=abstract))
    return tuple(lessons)


def _normalize_scalar_date(value: Any) -> str | None:
    if value is None:
        return None
    if isinstance(value, (datetime.date, datetime.datetime)):
        return value.isoformat()
    if isinstance(value, str):
        return value.strip() or None
    return str(value)


def _as_str_tuple(
    data: dict[str, Any],
    key: str,
    rel_path: str,
    diagnostics: list[Diagnostic],
) -> tuple[str, ...]:
    raw = data.get(key)
    if raw is None:
        return ()
    if not isinstance(raw, list) or not all(isinstance(item, str) for item in raw):
        diagnostics.append(
            Diagnostic(
                level="error",
                code="invalid-field-type",
                path=rel_path,
                message=f"Field '{key}' must be a list of strings.",
            )
        )
        return ()
    return tuple(item.strip() for item in raw if item.strip())


def parse_frontmatter(text: str) -> tuple[dict[str, Any] | None, str, str | None]:
    """Split YAML frontmatter from Markdown body.

    Returns (metadata_dict, body, error_message).
    """
    match = _FRONTMATTER_RE.match(text)
    if not match:
        return None, text, "Missing YAML frontmatter delimited by '---'."
    yaml_text = match.group(1)
    body = text[match.end() :]
    try:
        loaded = yaml.safe_load(yaml_text)
    except yaml.YAMLError as exc:
        return None, body, f"Invalid YAML frontmatter: {exc}"
    if loaded is None:
        loaded = {}
    if not isinstance(loaded, dict):
        return None, body, "YAML frontmatter must be a mapping."
    return loaded, body, None


def _extract_braced_value(text: str, start: int) -> tuple[str, int]:
    """Extract a {...}, "...", or bare BibTeX field value starting at *start*."""
    n = len(text)
    while start < n and text[start].isspace():
        start += 1
    if start >= n:
        return "", start

    ch = text[start]
    if ch == "{":
        depth = 0
        idx = start
        while idx < n:
            if text[idx] == "{":
                depth += 1
            elif text[idx] == "}":
                depth -= 1
                if depth == 0:
                    return text[start + 1 : idx].strip(), idx + 1
            idx += 1
        return text[start + 1 :].strip(), n
    if ch == '"':
        idx = start + 1
        while idx < n:
            if text[idx] == '"' and text[idx - 1] != "\\":
                return text[start + 1 : idx].strip(), idx + 1
            idx += 1
        return text[start + 1 :].strip(), n

    idx = start
    while idx < n and text[idx] not in ",}\r\n":
        idx += 1
    return text[start:idx].strip(), idx


def parse_bibtex(text: str, rel_path: str = "references.bib") -> tuple[dict[str, Reference], list[Diagnostic]]:
    """Parse BibTeX entries into Reference objects without external dependencies."""
    refs: dict[str, Reference] = {}
    diagnostics: list[Diagnostic] = []

    pos = 0
    n = len(text)
    while pos < n:
        match = _BIB_HEADER_RE.search(text, pos)
        if not match:
            break
        entry_type = match.group(1).lower()
        citekey = match.group(2).strip()
        if entry_type in {"comment", "preamble", "string"}:
            pos = match.end()
            continue

        # Find matching closing brace for the entry starting at the opening '{'
        brace_open = text.find("{", match.start())
        depth = 0
        idx = brace_open
        while idx < n:
            if text[idx] == "{":
                depth += 1
            elif text[idx] == "}":
                depth -= 1
                if depth == 0:
                    break
            idx += 1

        if depth != 0:
            diagnostics.append(
                Diagnostic(
                    level="error",
                    code="invalid-bibtex",
                    path=rel_path,
                    message=f"Unterminated BibTeX entry '{citekey}'.",
                )
            )
            break

        raw_entry = text[match.start() : idx + 1]
        fields_body = text[match.end() : idx]
        fields: dict[str, str] = {}

        fpos = 0
        flen = len(fields_body)
        while fpos < flen:
            fmatch = _BIB_FIELD_RE.search(fields_body, fpos)
            if not fmatch:
                break
            fname = fmatch.group(1).lower()
            fval, next_pos = _extract_braced_value(fields_body, fmatch.end())
            fields[fname] = " ".join(fval.split())
            fpos = next_pos

        if citekey in refs:
            diagnostics.append(
                Diagnostic(
                    level="error",
                    code="duplicate-reference",
                    path=rel_path,
                    message=f"Duplicate BibTeX citekey '{citekey}'.",
                )
            )
        else:
            refs[citekey] = Reference(
                citekey=citekey,
                entry_type=entry_type,
                title=fields.get("title", ""),
                author=fields.get("author", ""),
                year=fields.get("year", ""),
                raw=raw_entry,
            )

        pos = idx + 1

    return refs, diagnostics


def _join_cell_source(source: Any) -> str:
    if isinstance(source, list):
        return "".join(str(part) for part in source)
    if isinstance(source, str):
        return source
    return ""


def parse_notebook_note(text: str) -> tuple[dict[str, Any] | None, str, str | None]:
    """Parse a Jupyter notebook note whose cell 0 is a raw YAML frontmatter cell.

    Returns (metadata_dict, markdown_and_code_body, error_message).
    """
    try:
        nb = json.loads(text)
    except json.JSONDecodeError as exc:
        return None, "", f"Invalid notebook JSON: {exc}"

    if not isinstance(nb, dict) or not isinstance(nb.get("cells"), list):
        return None, "", "Notebook must be a JSON object with a 'cells' list."

    cells = nb["cells"]
    if not cells:
        return None, "", "Notebook note must start with a raw cell containing YAML frontmatter."

    first = cells[0]
    if not isinstance(first, dict) or first.get("cell_type") != "raw":
        return (
            None,
            "",
            "Notebook note cell 0 must be a 'raw' cell containing YAML frontmatter delimited by '---'.",
        )

    first_src = _join_cell_source(first.get("source"))
    meta, _, err = parse_frontmatter(first_src)
    if err or meta is None:
        return None, "", err or "Invalid YAML frontmatter in notebook cell 0."

    kernel_lang = "python"
    nb_meta = nb.get("metadata")
    if isinstance(nb_meta, dict):
        ks = nb_meta.get("kernelspec")
        if isinstance(ks, dict) and isinstance(ks.get("language"), str) and ks["language"].strip():
            kernel_lang = ks["language"].strip().lower()

    body_parts: list[str] = []
    for cell in cells[1:]:
        if not isinstance(cell, dict):
            continue
        ctype = cell.get("cell_type")
        src = _join_cell_source(cell.get("source")).strip()
        if not src:
            continue
        if ctype == "markdown":
            body_parts.append(src)
        elif ctype == "code":
            # Wrap code cells in fenced blocks so FTS5 indexes snippets while wikilink/citation extractors ignore code
            body_parts.append(f"```{kernel_lang}\n{src}\n```")

    return meta, "\n\n".join(body_parts) + ("\n" if body_parts else ""), None


def _derive_note_topic(file_path: Path, paths: RepoPaths) -> str:
    """Derive topic from notes/<topic>/<file>. Returns '' if not at exact depth 1."""
    rel_parts = file_path.resolve().relative_to(paths.notes_dir.resolve()).parts
    if len(rel_parts) == 2:
        return rel_parts[0]
    return ""


def _load_note(file_path: Path, paths: RepoPaths, diagnostics: list[Diagnostic]) -> Note | None:
    rel_path = paths.rel(file_path)
    text = file_path.read_text(encoding="utf-8")
    suffix = file_path.suffix.lower()
    source_format = suffix.lstrip(".")

    if suffix == ".ipynb":
        meta, body, err = parse_notebook_note(text)
    else:
        meta, body, err = parse_frontmatter(text)

    if err or meta is None:
        diagnostics.append(
            Diagnostic(level="error", code="invalid-frontmatter", path=rel_path, message=err or "Invalid frontmatter.")
        )
        return None

    missing = [k for k in ("id", "title") if not isinstance(meta.get(k), str) or not meta[k].strip()]
    if missing:
        diagnostics.append(
            Diagnostic(
                level="error",
                code="missing-required-field",
                path=rel_path,
                message=f"Note frontmatter missing required string field(s): {', '.join(missing)}.",
            )
        )
        return None

    status = meta.get("status", "draft")
    if not isinstance(status, str):
        diagnostics.append(
            Diagnostic(level="error", code="invalid-field-type", path=rel_path, message="Field 'status' must be a string.")
        )
        status = "draft"

    summary = meta.get("summary", "")
    if summary is None:
        summary = ""
    elif not isinstance(summary, str):
        diagnostics.append(
            Diagnostic(level="error", code="invalid-field-type", path=rel_path, message="Field 'summary' must be a string.")
        )
        summary = ""

    return Note(
        id=meta["id"].strip(),
        title=meta["title"].strip(),
        topic=_derive_note_topic(file_path, paths),
        source_format=source_format,
        status=status.strip(),
        summary=summary.strip(),
        tags=_as_str_tuple(meta, "tags", rel_path, diagnostics),
        prerequisites=_as_str_tuple(meta, "prerequisites", rel_path, diagnostics),
        related=_as_str_tuple(meta, "related", rel_path, diagnostics),
        references=_as_str_tuple(meta, "references", rel_path, diagnostics),
        created=_normalize_scalar_date(meta.get("created")),
        updated=_normalize_scalar_date(meta.get("updated")),
        file_path=rel_path,
        body=body,
        raw_metadata=meta,
    )


def _load_collection(file_path: Path, paths: RepoPaths, diagnostics: list[Diagnostic]) -> Collection | None:
    rel_path = paths.rel(file_path)
    try:
        meta = yaml.safe_load(file_path.read_text(encoding="utf-8"))
    except yaml.YAMLError as exc:
        diagnostics.append(
            Diagnostic(level="error", code="invalid-yaml", path=rel_path, message=f"Invalid YAML: {exc}")
        )
        return None

    if not isinstance(meta, dict):
        diagnostics.append(
            Diagnostic(
                level="error",
                code="invalid-yaml",
                path=rel_path,
                message="Collection manifest must be a YAML mapping.",
            )
        )
        return None

    missing = [k for k in ("id", "title", "description") if not isinstance(meta.get(k), str) or not meta[k].strip()]
    if missing:
        diagnostics.append(
            Diagnostic(
                level="error",
                code="missing-required-field",
                path=rel_path,
                message=f"Collection manifest missing required string field(s): {', '.join(missing)}.",
            )
        )
        return None

    raw_items = meta.get("items")
    items: list[CollectionItem] = []
    if not isinstance(raw_items, list):
        diagnostics.append(
            Diagnostic(
                level="error",
                code="invalid-field-type",
                path=rel_path,
                message="Collection manifest field 'items' must be a list.",
            )
        )
    else:
        for idx, raw_item in enumerate(raw_items):
            lesson = None
            if isinstance(raw_item, str):
                ref_str = raw_item.strip()
                note_text = ""
            elif isinstance(raw_item, dict) and isinstance(raw_item.get("ref"), str):
                ref_str = raw_item["ref"].strip()
                raw_note = raw_item.get("note", "")
                note_text = raw_note.strip() if isinstance(raw_note, str) else ""
                lesson = _learning_field(
                    raw_item, "lesson", str, f"items[{idx + 1}]", rel_path, diagnostics, optional=True,
                )
            else:
                diagnostics.append(
                    Diagnostic(
                        level="error",
                        code="invalid-collection-item",
                        path=rel_path,
                        message=f"Collection item at index {idx} must be a string ref or mapping with a string 'ref'.",
                    )
                )
                continue

            kind, target_id = parse_ref(ref_str, default_kind="note")
            items.append(CollectionItem(
                ref=ref_str, kind=kind, target_id=target_id, note=note_text, lesson=lesson,
            ))

    status = meta.get("status", "active")
    if not isinstance(status, str):
        diagnostics.append(
            Diagnostic(level="error", code="invalid-field-type", path=rel_path, message="Field 'status' must be a string.")
        )
        status = "active"

    overview = meta.get("overview", "")
    if overview is None:
        overview = ""
    elif not isinstance(overview, str):
        diagnostics.append(
            Diagnostic(level="error", code="invalid-field-type", path=rel_path, message="Field 'overview' must be a string.")
        )
        overview = ""

    raw_importance = meta.get("importance")
    importance: int | None = None
    if raw_importance is not None:
        if isinstance(raw_importance, bool) or not isinstance(raw_importance, int):
            diagnostics.append(
                Diagnostic(
                    level="error",
                    code="invalid-field-type",
                    path=rel_path,
                    message="Field 'importance' must be an integer from 1 to 6.",
                )
            )
        else:
            importance = raw_importance

    return Collection(
        id=meta["id"].strip(),
        title=meta["title"].strip(),
        description=meta["description"].strip(),
        overview=overview.strip(),
        status=status.strip(),
        importance=importance,
        tags=_as_str_tuple(meta, "tags", rel_path, diagnostics),
        items=tuple(items),
        file_path=rel_path,
        raw_metadata=meta,
        lessons=_load_lessons(meta, rel_path, diagnostics),
    )


class _ProjectYamlLoader(yaml.SafeLoader):
    def construct_scalar(self, node: yaml.ScalarNode) -> str:
        value = super().construct_scalar(node)
        # YAML escapes can produce surrogates even when the source file is valid UTF-8.
        value.encode("utf-8")
        return value


def _reject_symlinks(path: Path, root: Path) -> None:
    current = root
    for part in path.relative_to(root).parts:
        current /= part
        if current.is_symlink():
            raise OSError(f"Path must not use symlinks (found {current.relative_to(root).as_posix()}).")


def _read_project_source(path: Path, project_dir: Path, paths: RepoPaths) -> str:
    _reject_symlinks(path, paths.root)
    resolved = path.resolve()
    if not resolved.is_relative_to(project_dir.resolve()):
        raise OSError("Path must stay within the project directory.")
    ignore_dirs = tuple(parent for parent in reversed(path.parents) if parent.is_relative_to(paths.root))
    if GitIgnoreMatcher(paths.root, extra_gitignore_dirs=ignore_dirs).is_ignored(resolved, is_dir=False):
        raise OSError("Path is ignored by the project's public source policy.")
    if not resolved.is_file():
        raise OSError("Expected a regular file.")
    return resolved.read_text(encoding="utf-8")


def _is_https_url(value: str) -> bool:
    if re.search(r'[\s\x00-\x1f\x7f\\<>"]', value):
        return False
    try:
        url = urlsplit(value)
        return (
            url.scheme == "https"
            and bool(url.hostname)
            and url.username is None
            and (url.port is None or url.port > 0)
        )
    except ValueError:
        return False


def _load_project_roadmap(
    project_dir: Path, paths: RepoPaths, diagnostics: list[Diagnostic],
) -> ProjectRoadmap | None:
    roadmap_file = project_dir / "roadmap.yaml"
    rel_path = roadmap_file.relative_to(paths.root).as_posix()

    def error(message: str, path: str = rel_path) -> None:
        diagnostics.append(Diagnostic(level="error", code="invalid-project-roadmap", path=path, message=message))

    try:
        if not roadmap_file.is_symlink() and not roadmap_file.exists():
            return None
        meta = yaml.load(_read_project_source(roadmap_file, project_dir, paths), Loader=_ProjectYamlLoader)
    except (OSError, RuntimeError, ValueError, yaml.YAMLError) as exc:
        error(f"Cannot read roadmap.yaml: {exc}")
        return None
    if not isinstance(meta, dict):
        error("roadmap.yaml must be a YAML mapping.")
        return None

    def entries(key: str, *, required: bool = False) -> Iterator[tuple[str, dict]]:
        raw = meta.get(key, [])
        if not isinstance(raw, list) or (required and not raw):
            error(f"'{key}' must be {'a non-empty list' if required else 'a list'}.")
            return
        for idx, entry in enumerate(raw, start=1):
            where = f"{key}[{idx}]"
            if not isinstance(entry, dict):
                error(f"'{where}' must be a mapping.")
            else:
                yield where, entry

    def text(entry: dict, where: str, key: str) -> str | None:
        value = entry.get(key)
        if isinstance(value, str) and value.strip():
            return value.strip()
        error(f"'{where}.{key}' must be a non-empty string.")
        return None

    def resource(entry: dict, where: str) -> tuple[str, str] | None:
        title = text(entry, where, "title")
        url = text(entry, where, "url")
        if url is not None and not _is_https_url(url):
            error(f"'{where}.url' must be an absolute HTTPS URL without credentials.")
            return None
        return (title, url) if title is not None and url is not None else None

    repositories = []
    for where, entry in entries("repositories"):
        link = resource(entry, where)
        commit = text(entry, where, "commit")
        if commit is not None and not re.fullmatch(r"[0-9a-f]{40}", commit):
            error(f"'{where}.commit' must be a 40-character lowercase Git SHA.")
        elif link is not None and commit is not None:
            repositories.append(ProjectRepository(*link, commit))

    videos = []
    for where, entry in entries("videos"):
        link = resource(entry, where)
        if link is not None:
            videos.append(ProjectVideo(*link))

    milestones = []
    for where, entry in entries("milestones", required=True):
        milestone_id = text(entry, where, "id")
        title = text(entry, where, "title")
        mode = text(entry, where, "mode")
        objective = text(entry, where, "objective")
        lesson = text(entry, where, "lesson") if "lesson" in entry else None
        deps = entry.get("depends_on", [])
        if not isinstance(deps, list) or not all(
            isinstance(dep, str) and is_valid_slug(dep.strip()) for dep in deps
        ):
            error(f"'{where}.depends_on' must be a list of milestone IDs.")
            deps = []

        if mode is not None and mode not in PROJECT_MILESTONE_MODES:
            allowed = ", ".join(sorted(PROJECT_MILESTONE_MODES))
            error(f"'{where}.mode' must be one of: {allowed}.")
        if milestone_id is None:
            continue
        if not is_valid_slug(milestone_id):
            error(f"'{where}.id' must be lowercase kebab-case.")
            continue

        body_file = project_dir / "milestones" / f"{milestone_id}.md"
        body_path = body_file.relative_to(paths.root).as_posix()
        try:
            body = _read_project_source(body_file, project_dir, paths)
        except (OSError, RuntimeError, UnicodeError) as exc:
            error(f"Cannot read milestone '{milestone_id}': {exc}", body_path)
            continue
        if not body.strip():
            error("Milestone body must not be empty.", body_path)
            continue
        if title is not None and mode is not None and mode in PROJECT_MILESTONE_MODES and objective is not None:
            milestones.append(ProjectMilestone(
                id=milestone_id, title=title, mode=mode, objective=objective,
                depends_on=tuple(dep.strip() for dep in deps), lesson=lesson,
                body=body, file_path=body_path,
            ))

    return ProjectRoadmap(tuple(milestones), tuple(repositories), tuple(videos))


def _load_project(file_path: Path, paths: RepoPaths, diagnostics: list[Diagnostic]) -> Project | None:
    rel_path = file_path.relative_to(paths.root).as_posix()
    dir_rel = file_path.parent.relative_to(paths.root).as_posix()
    try:
        _reject_symlinks(file_path, paths.root)
    except OSError as exc:
        diagnostics.append(Diagnostic(level="error", code="invalid-project-path", path=rel_path, message=str(exc)))
        return None
    try:
        meta = yaml.load(file_path.read_text(encoding="utf-8"), Loader=_ProjectYamlLoader)
    except (OSError, ValueError, yaml.YAMLError) as exc:
        diagnostics.append(
            Diagnostic(level="error", code="invalid-yaml", path=rel_path, message=f"Invalid YAML: {exc}")
        )
        return None

    if not isinstance(meta, dict):
        diagnostics.append(
            Diagnostic(level="error", code="invalid-yaml", path=rel_path, message="project.yaml must be a YAML mapping.")
        )
        return None

    missing = [k for k in ("id", "title", "summary") if not isinstance(meta.get(k), str) or not meta[k].strip()]
    if missing:
        diagnostics.append(
            Diagnostic(
                level="error",
                code="missing-required-field",
                path=rel_path,
                message=f"Project manifest missing required string field(s): {', '.join(missing)}.",
            )
        )
        return None

    status = meta.get("status", "active")
    if not isinstance(status, str):
        diagnostics.append(
            Diagnostic(level="error", code="invalid-field-type", path=rel_path, message="Field 'status' must be a string.")
        )
        status = "active"

    featured = meta.get("featured", True)
    if not isinstance(featured, bool):
        diagnostics.append(Diagnostic(
            level="error", code="invalid-field-type", path=rel_path,
            message="Field 'featured' must be a boolean.",
        ))
        featured = False

    stages: dict[str, StageSpec] = {}
    raw_stages = meta.get("stages")
    if raw_stages is not None:
        if not isinstance(raw_stages, dict):
            diagnostics.append(
                Diagnostic(level="error", code="invalid-field-type", path=rel_path, message="Field 'stages' must be a mapping.")
            )
        else:
            for stage_name, stage_cfg in raw_stages.items():
                if not isinstance(stage_name, str) or not isinstance(stage_cfg, dict):
                    diagnostics.append(
                        Diagnostic(
                            level="error",
                            code="invalid-stage",
                            path=rel_path,
                            message=f"Stage '{stage_name}' must map to a YAML object.",
                        )
                    )
                    continue
                cmd = stage_cfg.get("cmd")
                if not isinstance(cmd, list) or not cmd or not all(isinstance(part, str) for part in cmd):
                    diagnostics.append(
                        Diagnostic(
                            level="error",
                            code="invalid-stage",
                            path=rel_path,
                            message=f"Stage '{stage_name}' must define a non-empty list of strings for 'cmd'.",
                        )
                    )
                    continue
                desc = stage_cfg.get("description", "")
                stages[stage_name] = StageSpec(
                    name=stage_name,
                    cmd=tuple(cmd),
                    description=desc.strip() if isinstance(desc, str) else "",
                    depends_on=_as_str_tuple(stage_cfg, "depends_on", rel_path, diagnostics),
                    inputs=_as_str_tuple(stage_cfg, "inputs", rel_path, diagnostics),
                    outputs=_as_str_tuple(stage_cfg, "outputs", rel_path, diagnostics),
                )

    presentation: PresentationSpec | None = None
    raw_pres = meta.get("presentation")
    if raw_pres is not None:
        if not isinstance(raw_pres, dict):
            diagnostics.append(
                Diagnostic(
                    level="error",
                    code="invalid-field-type",
                    path=rel_path,
                    message="Field 'presentation' must be a mapping.",
                )
            )
        else:
            entry = raw_pres.get("entry", "report.qmd")
            fmt = raw_pres.get("format", "html")
            thumb = raw_pres.get("thumbnail")
            presentation = PresentationSpec(
                entry=entry.strip() if isinstance(entry, str) else "report.qmd",
                requires_stages=_as_str_tuple(raw_pres, "requires_stages", rel_path, diagnostics),
                format=fmt.strip() if isinstance(fmt, str) else "html",
                thumbnail=thumb.strip() if isinstance(thumb, str) and thumb.strip() else None,
            )

    language = meta.get("language")
    if language is not None:
        if isinstance(language, str) and language.strip():
            language = language.strip()
        else:
            diagnostics.append(Diagnostic(
                level="error", code="invalid-field-type", path=rel_path,
                message="Field 'language' must be a non-empty string.",
            ))
            language = None

    test_cmd: tuple[str, ...] | None = ("pytest",)
    raw_test = meta.get("test")
    if raw_test is False:
        test_cmd = None
    elif raw_test is not None:
        cmd = raw_test.get("cmd") if isinstance(raw_test, dict) else None
        if isinstance(cmd, list) and cmd and all(isinstance(part, str) for part in cmd) and cmd[0].strip():
            test_cmd = tuple(cmd)
        else:
            diagnostics.append(
                Diagnostic(
                    level="error",
                    code="invalid-field-type",
                    path=rel_path,
                    message="Field 'test' must be false or a mapping with a non-empty list of strings 'cmd'.",
                )
            )

    return Project(
        id=meta["id"].strip(),
        title=meta["title"].strip(),
        summary=meta["summary"].strip(),
        status=status.strip(),
        tags=_as_str_tuple(meta, "tags", rel_path, diagnostics),
        notes=_as_str_tuple(meta, "notes", rel_path, diagnostics),
        references=_as_str_tuple(meta, "references", rel_path, diagnostics),
        stages=stages,
        presentation=presentation,
        test_cmd=test_cmd,
        dir_path=dir_rel,
        file_path=rel_path,
        raw_metadata=meta,
        language=language,
        roadmap=_load_project_roadmap(file_path.parent, paths, diagnostics),
        featured=featured,
    )


def _load_site_config(
    file_path: Path, paths: RepoPaths, diagnostics: list[Diagnostic]
) -> SiteConfig | None:
    rel_path = paths.rel(file_path)
    try:
        meta = yaml.safe_load(file_path.read_text(encoding="utf-8"))
    except yaml.YAMLError as exc:
        diagnostics.append(
            Diagnostic(
                level="error",
                code="invalid-yaml",
                path=rel_path,
                message=f"Invalid site config YAML: {exc}",
            )
        )
        return None

    if meta is None:
        return SiteConfig(file_path=rel_path)

    if not isinstance(meta, dict):
        diagnostics.append(
            Diagnostic(
                level="error",
                code="invalid-yaml",
                path=rel_path,
                message="site.yaml must be a YAML mapping.",
            )
        )
        return None

    site_title = "atlas"
    raw_title = meta.get("title")
    if raw_title is not None:
        if isinstance(raw_title, str) and raw_title.strip():
            site_title = raw_title.strip()
        else:
            diagnostics.append(
                Diagnostic(
                    level="error",
                    code="invalid-field-type",
                    path=rel_path,
                    message="Field 'title' must be a non-empty string.",
                )
            )

    home_cfg = HomeConfig()
    raw_home = meta.get("home")
    if raw_home is not None:
        if not isinstance(raw_home, dict):
            diagnostics.append(
                Diagnostic(
                    level="error",
                    code="invalid-field-type",
                    path=rel_path,
                    message="Field 'home' must be a mapping.",
                )
            )
        else:
            home_title = ""
            raw_home_title = raw_home.get("title")
            if raw_home_title is not None:
                if isinstance(raw_home_title, str):
                    home_title = raw_home_title.strip()
                else:
                    diagnostics.append(
                        Diagnostic(
                            level="error",
                            code="invalid-field-type",
                            path=rel_path,
                            message="Field 'home.title' must be a string.",
                        )
                    )

            home_desc = ""
            raw_home_desc = raw_home.get("description")
            if raw_home_desc is not None:
                if isinstance(raw_home_desc, str):
                    home_desc = raw_home_desc.strip()
                else:
                    diagnostics.append(
                        Diagnostic(
                            level="error",
                            code="invalid-field-type",
                            path=rel_path,
                            message="Field 'home.description' must be a string.",
                        )
                    )

            home_cfg = HomeConfig(
                title=home_title,
                description=home_desc,
                projects=_as_str_tuple(raw_home, "projects", rel_path, diagnostics),
                collections=_as_str_tuple(raw_home, "collections", rel_path, diagnostics),
            )

    return SiteConfig(
        file_path=rel_path,
        title=site_title,
        home=home_cfg,
        raw_metadata=meta,
    )


def _course_groups(
    school: dict, where: str, path: str, diagnostics: list[Diagnostic],
) -> Iterator[tuple[str, dict, StudyPath | None]]:
    if "paths" not in school:
        yield where, school, None
        return
    if "courses" in school:
        diagnostics.append(Diagnostic(
            level="error", code="invalid-learning-field", path=path,
            message=f"Use either '{where}.paths' or '{where}.courses', not both.",
        ))
    paths = _learning_field(school, "paths", list, where, path, diagnostics)
    if paths == []:
        diagnostics.append(Diagnostic(level="error", code="invalid-learning-field", path=path,
                                      message=f"'{where}.paths' must contain a main path."))
    seen = set()
    for loc, group in _learning_mappings(paths or [], f"{where}.paths", path, diagnostics):
        title = _learning_field(group, "title", str, loc, path, diagnostics)
        outcome = _learning_field(group, "outcome", str, loc, path, diagnostics)
        if not title or not outcome:
            continue
        if title.casefold() in seen or group.get("courses") == []:
            diagnostics.append(Diagnostic(
                level="error", code="invalid-learning-field", path=path,
                message=f"'{loc}' needs a unique path title and at least one course.",
            ))
        seen.add(title.casefold())
        yield loc, group, StudyPath(title, outcome)


def _load_curriculum(
    file_path: Path, paths: RepoPaths, diagnostics: list[Diagnostic],
) -> Curriculum | None:
    path = paths.rel(file_path)
    try:
        meta = yaml.safe_load(file_path.read_text(encoding="utf-8"))
    except yaml.YAMLError as exc:
        diagnostics.append(Diagnostic(
            level="error", code="invalid-yaml", path=path, message=f"Invalid curriculum YAML: {exc}",
        ))
        return None
    if not isinstance(meta, dict):
        diagnostics.append(Diagnostic(
            level="error", code="invalid-yaml", path=path, message="Curriculum must be a YAML mapping.",
        ))
        return None
    raw_schools = _learning_field(meta, "schools", list, "curriculum", path, diagnostics)
    schools = []
    for where, entry in _learning_mappings(raw_schools or [], "schools", path, diagnostics):
        values = [
            _learning_field(entry, key, str, where, path, diagnostics)
            for key in ("id", "title", "purpose")
        ]
        start = _learning_field(entry, "start", str, where, path, diagnostics, optional=True)
        courses = []
        for group_loc, group, study_path in _course_groups(entry, where, path, diagnostics):
            raw_courses = _learning_field(group, "courses", list, group_loc, path, diagnostics)
            for loc, raw in _learning_mappings(raw_courses or [], f"{group_loc}.courses", path, diagnostics):
                course_id = _learning_field(raw, "id", str, loc, path, diagnostics)
                code = _learning_field(raw, "code", str, loc, path, diagnostics)
                title = question = ""
                if "title" in raw or "question" in raw:
                    title = _learning_field(raw, "title", str, loc, path, diagnostics)
                    question = _learning_field(raw, "question", str, loc, path, diagnostics)
                    if not title or not question:
                        continue
                if course_id and code:
                    courses.append(CourseEntry(course_id, code, title, question, path=study_path))
        tracks = []
        raw_tracks = _learning_field(entry, "tracks", list, where, path, diagnostics, optional=True)
        for loc, raw in _learning_mappings(raw_tracks or [], f"{where}.tracks", path, diagnostics):
            labels = [_learning_field(raw, key, str, loc, path, diagnostics)
                      for key in ("id", "title", "description")]
            targets = _learning_field(raw, "lessons", list, loc, path, diagnostics)
            if not targets or any(not isinstance(key, str) or not key.strip() for key in targets):
                diagnostics.append(Diagnostic(
                    level="error", code="invalid-learning-field", path=path,
                    message=f"'{loc}.lessons' must contain course-id/lesson-id strings.",
                ))
                continue
            if all(labels):
                tracks.append(StudyTrack(*labels, lessons=tuple(targets)))
        if all(values):
            schools.append(School(*values, start=start, courses=tuple(courses), tracks=tuple(tracks)))
    return Curriculum(path, tuple(schools))


def load_repository(root: Path) -> RepositoryData:
    """Scan and parse all source artifacts in a knowledge repository."""
    paths = RepoPaths(root.resolve())
    repo = RepositoryData(paths=paths)

    if paths.references_file.is_file():
        refs, ref_diags = parse_bibtex(
            paths.references_file.read_text(encoding="utf-8"),
            rel_path=paths.rel(paths.references_file),
        )
        repo.references = refs
        repo.diagnostics.extend(ref_diags)

    if paths.notes_dir.is_dir():
        note_files = sorted(
            p
            for p in paths.notes_dir.rglob("*")
            if p.is_file()
            and p.suffix.lower() in NOTE_EXTENSIONS
            and "assets" not in p.relative_to(paths.notes_dir).parts
            and ".ipynb_checkpoints" not in p.relative_to(paths.notes_dir).parts
        )
        for note_file in note_files:
            note = _load_note(note_file, paths, repo.diagnostics)
            if note is not None:
                repo.notes.append(note)

    if paths.collections_dir.is_dir():
        collection_files = sorted(
            p
            for p in paths.collections_dir.iterdir()
            if p.is_file() and p.suffix.lower() in {".yaml", ".yml"}
        )
        for collection_file in collection_files:
            collection = _load_collection(collection_file, paths, repo.diagnostics)
            if collection is not None:
                repo.collections.append(collection)

    if paths.projects_dir.is_dir():
        for entry in sorted(paths.projects_dir.iterdir()):
            manifest = entry / "project.yaml"
            if entry.is_dir() and manifest.is_file():
                project = _load_project(manifest, paths, repo.diagnostics)
                if project is not None:
                    repo.projects.append(project)

    if paths.site_config_file.is_file():
        repo.site = _load_site_config(paths.site_config_file, paths, repo.diagnostics)

    if paths.curriculum_file.is_file():
        repo.curriculum = _load_curriculum(paths.curriculum_file, paths, repo.diagnostics)

    return repo
