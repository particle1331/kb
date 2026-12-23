"""Core domain entities, schema constants, and inline reference parsers."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from itertools import groupby
from typing import Any, Literal

SLUG_RE = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")

NOTE_STATUSES = frozenset({"seed", "draft", "active", "evergreen"})
COLLECTION_STATUSES = frozenset({"draft", "active", "paused", "complete"})
COLLECTION_IMPORTANCE_MIN = 1
COLLECTION_IMPORTANCE_MAX = 6
PROJECT_STATUSES = frozenset({"idea", "active", "paused", "archived"})
PROJECT_MILESTONE_MODES = frozenset({"study", "reconstruct", "extend"})
ENTITY_KINDS = frozenset({"note", "collection", "project"})

# Prefixes used by Quarto cross-references (not BibTeX citations)
_QUARTO_XREF_PREFIXES = (
    "fig-",
    "tbl-",
    "eq-",
    "sec-",
    "lst-",
    "thm-",
    "lem-",
    "cor-",
    "prp-",
    "cnj-",
    "def-",
    "exm-",
    "exr-",
)

_FENCED_CODE_RE = re.compile(r"(^|\n)(`{3,}|~{3,})[^\n]*\n.*?\n\2[ \t]*(?=\n|$)", re.DOTALL)
_DISPLAY_MATH_RE = re.compile(r"\$\$.*?\$\$", re.DOTALL)
_INLINE_CODE_RE = re.compile(r"`[^`\n]+`")
_INLINE_MATH_RE = re.compile(r"(?<!\\)\$(?!\$)([^\$\n]+?)(?<!\\)\$")

_WIKILINK_RE = re.compile(r"\[\[([^\]|\r\n]+?)(?:\|([^\]\r\n]+?))?\]\]")
_BRACKET_CITATION_RE = re.compile(r"\[([^\[\]\r\n]*@[A-Za-z0-9_][A-Za-z0-9_:.-]*[^\[\]\r\n]*)\]")
_CITEKEY_RE = re.compile(r"(?<![A-Za-z0-9_])@([A-Za-z0-9_][A-Za-z0-9_:.-]*)")


@dataclass(frozen=True)
class Diagnostic:
    """A validation or loading diagnostic message."""

    level: Literal["error", "warning"]
    code: str
    path: str
    message: str

    def to_dict(self) -> dict[str, str]:
        return {
            "level": self.level,
            "code": self.code,
            "path": self.path,
            "message": self.message,
        }


@dataclass(frozen=True)
class WikiLink:
    """An inline [[target]] or [[target|alias]] link parsed from Markdown."""

    raw: str
    kind: str
    target_id: str
    alias: str | None = None

    @property
    def urn(self) -> str:
        return f"{self.kind}:{self.target_id}"


@dataclass(frozen=True)
class Note:
    id: str
    title: str
    file_path: str
    body: str
    topic: str = ""
    source_format: str = "qmd"
    status: str = "draft"
    summary: str = ""
    tags: tuple[str, ...] = ()
    prerequisites: tuple[str, ...] = ()
    related: tuple[str, ...] = ()
    references: tuple[str, ...] = ()
    created: str | None = None
    updated: str | None = None
    raw_metadata: dict[str, Any] = field(default_factory=dict)

    @property
    def urn(self) -> str:
        return f"note:{self.id}"


@dataclass(frozen=True)
class CollectionItem:
    ref: str
    kind: str
    target_id: str
    note: str = ""
    lesson: str | None = None

    @property
    def urn(self) -> str:
        return f"{self.kind}:{self.target_id}"


@dataclass(frozen=True)
class Lesson:
    id: str
    title: str
    objective: str
    minutes: int | None = None
    question: str | None = None
    resources: str | None = None
    body: str | None = None
    answer: str | None = None
    abstract: str | None = None


@dataclass(frozen=True)
class Collection:
    id: str
    title: str
    description: str
    file_path: str
    overview: str = ""
    items: tuple[CollectionItem, ...] = ()
    status: str = "active"
    importance: int | None = None
    tags: tuple[str, ...] = ()
    raw_metadata: dict[str, Any] = field(default_factory=dict)
    lessons: tuple[Lesson, ...] = ()

    @property
    def urn(self) -> str:
        return f"collection:{self.id}"


@dataclass(frozen=True)
class StudyPath:
    title: str
    outcome: str


@dataclass(frozen=True)
class CourseEntry:
    id: str
    code: str
    title: str = ""
    question: str = ""
    path: StudyPath | None = None

    @property
    def is_outline(self) -> bool:
        return bool(self.title or self.question)


@dataclass(frozen=True)
class StudyTrack:
    id: str
    title: str
    description: str
    lessons: tuple[str, ...]


@dataclass(frozen=True)
class School:
    id: str
    title: str
    purpose: str
    start: str | None = None
    courses: tuple[CourseEntry, ...] = ()
    tracks: tuple[StudyTrack, ...] = ()

    @property
    def paths(self) -> tuple[tuple[StudyPath | None, tuple[CourseEntry, ...]], ...]:
        """The first path is the main sequence. Flat catalogs form one unnamed path."""
        return tuple((path, tuple(entries)) for path, entries in groupby(self.courses, key=lambda c: c.path))


@dataclass(frozen=True)
class Curriculum:
    file_path: str
    schools: tuple[School, ...] = ()


@dataclass(frozen=True)
class StageSpec:
    name: str
    cmd: tuple[str, ...]
    description: str = ""
    depends_on: tuple[str, ...] = ()
    inputs: tuple[str, ...] = ()
    outputs: tuple[str, ...] = ()


@dataclass(frozen=True)
class PresentationSpec:
    entry: str = "report.qmd"
    requires_stages: tuple[str, ...] = ()
    format: str = "html"
    thumbnail: str | None = None


@dataclass(frozen=True)
class ProjectMilestone:
    id: str
    title: str
    mode: str
    objective: str
    body: str
    file_path: str
    depends_on: tuple[str, ...] = ()
    lesson: str | None = None


@dataclass(frozen=True)
class ProjectRepository:
    title: str
    url: str
    commit: str


@dataclass(frozen=True)
class ProjectVideo:
    title: str
    url: str


@dataclass(frozen=True)
class ProjectRoadmap:
    milestones: tuple[ProjectMilestone, ...] = ()
    repositories: tuple[ProjectRepository, ...] = ()
    videos: tuple[ProjectVideo, ...] = ()


@dataclass(frozen=True)
class Project:
    id: str
    title: str
    summary: str
    dir_path: str
    file_path: str
    status: str = "active"
    tags: tuple[str, ...] = ()
    notes: tuple[str, ...] = ()
    references: tuple[str, ...] = ()
    stages: dict[str, StageSpec] = field(default_factory=dict)
    presentation: PresentationSpec | None = None
    test_cmd: tuple[str, ...] | None = ("pytest",)
    raw_metadata: dict[str, Any] = field(default_factory=dict)
    language: str | None = None
    roadmap: ProjectRoadmap | None = None
    featured: bool = True

    @property
    def urn(self) -> str:
        return f"project:{self.id}"


@dataclass(frozen=True)
class Reference:
    citekey: str
    entry_type: str
    title: str = ""
    author: str = ""
    year: str = ""
    raw: str = ""

    @property
    def urn(self) -> str:
        return f"ref:{self.citekey}"


@dataclass(frozen=True)
class HomeConfig:
    title: str = ""
    description: str = ""
    projects: tuple[str, ...] = ()
    collections: tuple[str, ...] = ()


@dataclass(frozen=True)
class SiteConfig:
    file_path: str = "site.yaml"
    title: str = "atlas"
    home: HomeConfig = field(default_factory=HomeConfig)
    raw_metadata: dict[str, Any] = field(default_factory=dict)


def is_valid_slug(value: str) -> bool:
    return bool(SLUG_RE.match(value))


def parse_ref(ref: str, default_kind: str = "note") -> tuple[str, str]:
    """Parse 'kind:id' or bare 'id' into (kind, target_id)."""
    text = ref.strip()
    if ":" in text:
        kind, target_id = text.split(":", 1)
        return kind.strip(), target_id.strip()
    return default_kind, text


def strip_non_prose(markdown_text: str) -> str:
    """Remove fenced code blocks, inline code, and math spans before inline parsing."""
    text = _FENCED_CODE_RE.sub("\n", markdown_text)
    text = _DISPLAY_MATH_RE.sub("", text)
    text = _INLINE_CODE_RE.sub("", text)
    text = _INLINE_MATH_RE.sub("", text)
    return text


def extract_wikilinks(markdown_text: str) -> list[WikiLink]:
    """Extract [[target]] and [[target|alias]] wikilinks from Markdown prose."""
    cleaned = strip_non_prose(markdown_text)
    links: list[WikiLink] = []
    for match in _WIKILINK_RE.finditer(cleaned):
        target_raw = match.group(1).strip()
        alias = match.group(2).strip() if match.group(2) else None
        kind, target_id = parse_ref(target_raw, default_kind="note")
        links.append(
            WikiLink(
                raw=match.group(0),
                kind=kind,
                target_id=target_id,
                alias=alias,
            )
        )
    return links


def extract_citations(markdown_text: str) -> list[str]:
    """Extract unique BibTeX citekeys from Quarto/Pandoc [@key] citations."""
    cleaned = strip_non_prose(markdown_text)
    seen: set[str] = set()
    citekeys: list[str] = []
    for bracket in _BRACKET_CITATION_RE.finditer(cleaned):
        for match in _CITEKEY_RE.finditer(bracket.group(1)):
            key = match.group(1).rstrip(".,;:")
            if key.startswith(_QUARTO_XREF_PREFIXES):
                continue
            if key not in seen:
                seen.add(key)
                citekeys.append(key)
    return citekeys
