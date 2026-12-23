"""Build the derived SQLite + FTS5 + knowledge graph index (build/index.db)."""

from __future__ import annotations

import contextlib
import datetime
import hashlib
import json
import os
import sqlite3
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from kb.loader import RepositoryData, load_repository
from kb.paths import RepoPaths
from kb.schemas import Project, extract_citations, extract_wikilinks

SCHEMA_VERSION = "2"

_SCHEMA_SQL = """
CREATE TABLE meta (
    key   TEXT PRIMARY KEY,
    value TEXT NOT NULL
);

CREATE TABLE entities (
    urn           TEXT PRIMARY KEY,
    id            TEXT NOT NULL,
    kind          TEXT NOT NULL,
    title         TEXT NOT NULL,
    entity_type   TEXT,
    topic         TEXT NOT NULL DEFAULT '',
    status        TEXT,
    summary       TEXT NOT NULL DEFAULT '',
    file_path     TEXT NOT NULL DEFAULT '',
    body          TEXT NOT NULL DEFAULT '',
    metadata_json TEXT NOT NULL,
    content_hash  TEXT NOT NULL,
    updated_at    TEXT
);

CREATE INDEX idx_entities_kind ON entities(kind);
CREATE INDEX idx_entities_id ON entities(id);
CREATE INDEX idx_entities_status ON entities(status);
CREATE INDEX idx_entities_topic ON entities(topic);

CREATE TABLE tags (
    urn TEXT NOT NULL,
    tag TEXT NOT NULL,
    PRIMARY KEY (urn, tag)
);

CREATE INDEX idx_tags_tag ON tags(tag);

CREATE TABLE edges (
    src_urn  TEXT NOT NULL,
    dst_urn  TEXT NOT NULL,
    rel      TEXT NOT NULL,
    position INTEGER,
    note     TEXT NOT NULL DEFAULT '',
    PRIMARY KEY (src_urn, dst_urn, rel)
);

CREATE INDEX idx_edges_src ON edges(src_urn);
CREATE INDEX idx_edges_dst ON edges(dst_urn);
CREATE INDEX idx_edges_rel ON edges(rel);

CREATE TABLE project_runs (
    project_urn   TEXT NOT NULL,
    stage         TEXT NOT NULL,
    status        TEXT NOT NULL,
    ran_at        TEXT NOT NULL DEFAULT '',
    duration_sec  REAL,
    metrics_json  TEXT,
    manifest_json TEXT NOT NULL,
    PRIMARY KEY (project_urn, stage)
);

CREATE VIRTUAL TABLE entities_fts USING fts5(
    urn UNINDEXED,
    title,
    summary,
    tags,
    body,
    tokenize = 'porter unicode61'
);
"""


@dataclass(frozen=True)
class IndexStats:
    """Summary counts from a completed index build."""

    db_path: str
    notes: int
    collections: int
    projects: int
    references: int
    tags: int
    edges: int
    project_runs: int
    built_at: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "db_path": self.db_path,
            "notes": self.notes,
            "collections": self.collections,
            "projects": self.projects,
            "references": self.references,
            "tags": self.tags,
            "edges": self.edges,
            "project_runs": self.project_runs,
            "built_at": self.built_at,
        }


def _sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _json_dumps(obj: Any) -> str:
    return json.dumps(obj, sort_keys=True, default=str)


def _insert_entity(
    conn: sqlite3.Connection,
    *,
    urn: str,
    entity_id: str,
    kind: str,
    title: str,
    entity_type: str | None,
    topic: str = "",
    status: str | None,
    summary: str,
    file_path: str,
    body: str,
    metadata: dict[str, Any],
    tags: tuple[str, ...],
    updated_at: str | None,
    fts_extra_body: str = "",
) -> None:
    meta_json = _json_dumps(metadata)
    content_hash = _sha256_text(f"{urn}\n{topic}\n{meta_json}\n{body}")
    conn.execute(
        """
        INSERT OR REPLACE INTO entities (
            urn, id, kind, title, entity_type, topic, status, summary,
            file_path, body, metadata_json, content_hash, updated_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            urn,
            entity_id,
            kind,
            title,
            entity_type,
            topic,
            status,
            summary,
            file_path,
            body,
            meta_json,
            content_hash,
            updated_at,
        ),
    )

    unique_tags = tuple(dict.fromkeys(tags))
    for tag in unique_tags:
        conn.execute("INSERT OR IGNORE INTO tags (urn, tag) VALUES (?, ?)", (urn, tag))

    # Index tags and derived topic in FTS5 (raw and space-separated) so searches match either form
    fts_terms = list(unique_tags)
    if topic:
        fts_terms.append(topic)
    fts_tags = " ".join(
        f"{t} {t.replace('-', ' ')}" if "-" in t else t for t in dict.fromkeys(fts_terms)
    )
    conn.execute(
        "INSERT INTO entities_fts (urn, title, summary, tags, body) VALUES (?, ?, ?, ?, ?)",
        (urn, title, summary, fts_tags, "\n\n".join(p for p in (body, fts_extra_body) if p)),
    )


def _insert_edge(
    conn: sqlite3.Connection,
    src_urn: str,
    dst_urn: str,
    rel: str,
    *,
    position: int | None = None,
    note: str = "",
) -> None:
    conn.execute(
        """
        INSERT OR REPLACE INTO edges (src_urn, dst_urn, rel, position, note)
        VALUES (?, ?, ?, ?, ?)
        """,
        (src_urn, dst_urn, rel, position, note),
    )


def _ingest_project_runs(conn: sqlite3.Connection, project: Project, paths: RepoPaths) -> int:
    """Ingest cached stage manifests and optional outputs/metrics.json for a project."""
    outputs_dir = paths.root / project.dir_path / "outputs"
    cache_dir = outputs_dir / ".cache"
    if not cache_dir.is_dir():
        return 0

    metrics_text: str | None = None
    metrics_file = outputs_dir / "metrics.json"
    if metrics_file.is_file():
        try:
            raw = metrics_file.read_text(encoding="utf-8")
            json.loads(raw)  # Validate JSON
            metrics_text = raw
        except (OSError, json.JSONDecodeError):
            metrics_text = None

    count = 0
    for manifest_file in sorted(cache_dir.glob("*.json")):
        try:
            manifest = json.loads(manifest_file.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
        if not isinstance(manifest, dict):
            continue
        stage = str(manifest.get("stage") or manifest_file.stem)
        status = str(manifest.get("status") or "unknown")
        ran_at = str(manifest.get("started_at") or manifest.get("ran_at") or "")
        duration = manifest.get("duration_seconds")
        duration_sec = float(duration) if isinstance(duration, (int, float)) else None

        # Attach metrics.json if this stage produced it (or if it's the only stage)
        outputs_map = manifest.get("outputs")
        stage_metrics = None
        if metrics_text is not None:
            if isinstance(outputs_map, dict) and any(
                k.replace("\\", "/").endswith("metrics.json") for k in outputs_map
            ):
                stage_metrics = metrics_text

        conn.execute(
            """
            INSERT OR REPLACE INTO project_runs (
                project_urn, stage, status, ran_at, duration_sec, metrics_json, manifest_json
            ) VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (
                project.urn,
                stage,
                status,
                ran_at,
                duration_sec,
                stage_metrics,
                _json_dumps(manifest),
            ),
        )
        count += 1
    return count


def build_index(root: Path, repo: RepositoryData | None = None) -> IndexStats:
    """Rebuild build/index.db from filesystem source files atomically."""
    paths = RepoPaths(root.resolve())
    data = repo if repo is not None else load_repository(paths.root)

    paths.build_dir.mkdir(parents=True, exist_ok=True)
    tmp_db = paths.build_dir / f".index.{os.getpid()}.tmp.db"
    if tmp_db.exists():
        tmp_db.unlink()

    built_at = datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds")
    run_count = 0

    try:
        with contextlib.closing(sqlite3.connect(tmp_db)) as conn:
            conn.executescript(_SCHEMA_SQL)

            # 1. Notes
            for note in data.notes:
                _insert_entity(
                    conn,
                    urn=note.urn,
                    entity_id=note.id,
                    kind="note",
                    title=note.title,
                    entity_type=None,
                    topic=note.topic,
                    status=note.status,
                    summary=note.summary,
                    file_path=note.file_path,
                    body=note.body,
                    metadata=note.raw_metadata,
                    tags=note.tags,
                    updated_at=note.updated or note.created,
                )
                for prereq in note.prerequisites:
                    _insert_edge(conn, note.urn, f"note:{prereq}", "prerequisite")
                for rel_note in note.related:
                    _insert_edge(conn, note.urn, f"note:{rel_note}", "related")
                for link in extract_wikilinks(note.body):
                    _insert_edge(conn, note.urn, link.urn, "links_to")
                for citekey in dict.fromkeys((*note.references, *extract_citations(note.body))):
                    _insert_edge(conn, note.urn, f"ref:{citekey}", "cites")

            # 2. Collections
            course_metadata: dict[str, dict[str, Any]] = {}
            if data.curriculum is not None:
                for school in data.curriculum.schools:
                    school_metadata = {
                        "id": school.id,
                        "title": school.title,
                        "purpose": school.purpose,
                        "start": school.start,
                    }
                    for path_index, (path, entries) in enumerate(school.paths):
                        authored = [course for course in entries if not course.is_outline]
                        for position, course in enumerate(authored, 1):
                            course_metadata[course.id] = {"code": course.code, "school": school_metadata}
                            if path:
                                course_metadata[course.id]["path"] = {
                                    "title": path.title, "outcome": path.outcome, "main": path_index == 0,
                                    "position": position, "courses": [entry.id for entry in authored],
                                }

            for col in data.collections:
                col_body = "\n\n".join(p for p in (col.description, col.overview) if p)
                curriculum_meta = dict(course_metadata.get(col.id, {}))
                if col.lessons:
                    curriculum_meta["lessons"] = [
                        {
                            "id": lesson.id,
                            "title": lesson.title,
                            "question": lesson.question,
                            **({"abstract": lesson.abstract} if lesson.abstract else {}),
                            **({"body": lesson.body} if lesson.body else {}),
                            **({"answer": lesson.answer} if lesson.answer else {}),
                            "objective": lesson.objective,
                            "minutes": lesson.minutes,
                            "resources": lesson.resources,
                        }
                        for lesson in col.lessons
                    ]
                    # The contains edge still owns membership; only record the lesson for its position.
                    curriculum_meta["lesson_by_position"] = {
                        str(pos): item.lesson
                        for pos, item in enumerate(col.items, start=1)
                        if item.lesson is not None
                    }
                fts_extra_body = "\n".join(
                    [curriculum_meta.get("code", "")]
                    + ["\n".join(filter(None, (lesson.title, lesson.abstract, lesson.question, lesson.body, lesson.objective))) for lesson in col.lessons]
                ).strip()
                metadata = col.raw_metadata
                if curriculum_meta:
                    metadata = metadata | {"_curriculum": curriculum_meta}
                _insert_entity(
                    conn,
                    urn=col.urn,
                    entity_id=col.id,
                    kind="collection",
                    title=col.title,
                    entity_type="collection",
                    status=col.status,
                    summary=col.description,
                    file_path=col.file_path,
                    body=col_body,
                    metadata=metadata,
                    tags=col.tags,
                    updated_at=None,
                    fts_extra_body=fts_extra_body,
                )
                for pos, item in enumerate(col.items, start=1):
                    _insert_edge(
                        conn,
                        col.urn,
                        item.urn,
                        "contains",
                        position=pos,
                        note=item.note,
                    )
                prose = "\n\n".join(filter(None, (col.overview, *(lesson.body for lesson in col.lessons))))
                if prose:
                    for link in extract_wikilinks(prose):
                        _insert_edge(conn, col.urn, link.urn, "links_to")
                    for citekey in extract_citations(prose):
                        _insert_edge(conn, col.urn, f"ref:{citekey}", "cites")

            # 3. Projects
            for proj in data.projects:
                report_body = ""
                if proj.presentation is not None:
                    report_file = paths.root / proj.dir_path / proj.presentation.entry
                    if report_file.is_file():
                        try:
                            report_body = report_file.read_text(encoding="utf-8")
                        except OSError:
                            report_body = ""

                project_body = report_body
                if proj.roadmap is not None:
                    project_body = "\n\n".join([
                        report_body or proj.summary, *(
                            f"{item.title}\n{item.objective}\n\n{item.body}"
                            for item in proj.roadmap.milestones
                        ),
                    ])

                _insert_entity(
                    conn,
                    urn=proj.urn,
                    entity_id=proj.id,
                    kind="project",
                    title=proj.title,
                    entity_type="project",
                    status=proj.status,
                    summary=proj.summary,
                    file_path=proj.file_path,
                    body=project_body or proj.summary,
                    metadata=proj.raw_metadata,
                    tags=proj.tags,
                    updated_at=None,
                )
                for note_id in proj.notes:
                    _insert_edge(conn, proj.urn, f"note:{note_id}", "documents")
                for citekey in dict.fromkeys((*proj.references, *extract_citations(project_body))):
                    _insert_edge(conn, proj.urn, f"ref:{citekey}", "cites")
                for link in extract_wikilinks(project_body):
                    _insert_edge(conn, proj.urn, link.urn, "links_to")
                run_count += _ingest_project_runs(conn, proj, paths)

            # 4. References (BibTeX)
            ref_path = paths.rel(paths.references_file) if paths.references_file.is_file() else ""
            for ref in data.references.values():
                summary_parts = [p for p in (ref.author, ref.year) if p]
                summary = " - ".join(summary_parts)
                _insert_entity(
                    conn,
                    urn=ref.urn,
                    entity_id=ref.citekey,
                    kind="reference",
                    title=ref.title or ref.citekey,
                    entity_type=ref.entry_type,
                    status=None,
                    summary=summary,
                    file_path=ref_path,
                    body=ref.raw,
                    metadata={
                        "citekey": ref.citekey,
                        "entry_type": ref.entry_type,
                        "title": ref.title,
                        "author": ref.author,
                        "year": ref.year,
                    },
                    tags=(),
                    updated_at=ref.year or None,
                )

            tag_count = conn.execute("SELECT COUNT(DISTINCT tag) FROM tags").fetchone()[0]
            edge_count = conn.execute("SELECT COUNT(*) FROM edges").fetchone()[0]

            conn.executemany(
                "INSERT INTO meta (key, value) VALUES (?, ?)",
                [
                    ("schema_version", SCHEMA_VERSION),
                    ("built_at", built_at),
                    ("notes", str(len(data.notes))),
                    ("collections", str(len(data.collections))),
                    ("projects", str(len(data.projects))),
                    ("references", str(len(data.references))),
                ],
            )
            conn.commit()

        os.replace(tmp_db, paths.index_db)
    except Exception:
        if tmp_db.exists():
            tmp_db.unlink()
        raise

    return IndexStats(
        db_path=paths.rel(paths.index_db),
        notes=len(data.notes),
        collections=len(data.collections),
        projects=len(data.projects),
        references=len(data.references),
        tags=tag_count,
        edges=edge_count,
        project_runs=run_count,
        built_at=built_at,
    )
