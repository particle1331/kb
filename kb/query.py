"""Read-only retrieval and graph query layer over build/index.db."""

from __future__ import annotations

import contextlib
import json
import re
import sqlite3
from collections import deque
from pathlib import Path
from typing import Any, Sequence

from kb.paths import RepoPaths

_QUOTED_OR_HYPHEN_RE = re.compile(r'"[^"]*"|(\b[A-Za-z0-9_]+(?:-[A-Za-z0-9_]+)+\b)')


def _sanitize_fts_query(raw_query: str) -> str:
    """Prepare a user query for FTS5 while preserving intentional FTS5 syntax.

    Hyphenated tokens outside quotes (like ``linear-algebra``) are quoted so FTS5
    treats the hyphen as a token separator instead of the column-exclusion NOT operator.
    """
    text = raw_query.strip()
    if not text:
        return ""
    return _QUOTED_OR_HYPHEN_RE.sub(
        lambda m: f'"{m.group(1)}"' if m.group(1) else m.group(0),
        text,
    )


class QueryError(RuntimeError):
    """Raised when the index is missing or an entity identifier cannot be resolved."""


class IndexMissingError(QueryError):
    """Raised when build/index.db does not exist yet."""


class EntityNotFoundError(QueryError):
    """Raised when an entity ID/URN is not found in the index."""


class AmbiguousEntityError(QueryError):
    """Raised when a bare slug matches multiple entity kinds."""


def _connect(root: Path) -> sqlite3.Connection:
    paths = RepoPaths(root.resolve())
    if not paths.index_db.is_file():
        raise IndexMissingError(
            f"Index not found at {paths.rel(paths.index_db)}. Run 'kb index' first."
        )
    conn = sqlite3.connect(f"file:{paths.index_db}?mode=ro", uri=True)
    conn.row_factory = sqlite3.Row
    return conn


def _quote_all_terms(raw_query: str) -> str:
    """Fallback FTS5 query that treats every whitespace-delimited token as a literal."""
    tokens = [tok.replace('"', '""') for tok in raw_query.split() if tok.strip()]
    return " ".join(f'"{tok}"' for tok in tokens)


def _fetch_tags_map(conn: sqlite3.Connection, urns: Sequence[str]) -> dict[str, list[str]]:
    if not urns:
        return {}
    placeholders = ",".join("?" for _ in urns)
    rows = conn.execute(
        f"SELECT urn, tag FROM tags WHERE urn IN ({placeholders}) ORDER BY tag",
        tuple(urns),
    ).fetchall()
    result: dict[str, list[str]] = {u: [] for u in urns}
    for row in rows:
        result[row["urn"]].append(row["tag"])
    return result


def resolve_urn(conn: sqlite3.Connection, identifier: str) -> str:
    """Resolve a full URN or unambiguous bare slug to a canonical URN."""
    ident = identifier.strip()
    if ":" in ident:
        row = conn.execute("SELECT urn FROM entities WHERE urn = ?", (ident,)).fetchone()
        if row is None:
            raise EntityNotFoundError(f"Entity '{ident}' not found in index.")
        return str(row["urn"])

    rows = conn.execute(
        "SELECT urn FROM entities WHERE id = ? ORDER BY kind",
        (ident,),
    ).fetchall()
    if not rows:
        raise EntityNotFoundError(f"Entity '{ident}' not found in index.")
    if len(rows) > 1:
        choices = ", ".join(r["urn"] for r in rows)
        raise AmbiguousEntityError(
            f"Identifier '{ident}' is ambiguous; specify one of: {choices}."
        )
    return str(rows[0]["urn"])


def search(
    root: Path,
    query: str | None = None,
    *,
    kind: str | None = None,
    topic: str | None = None,
    status: str | None = None,
    tags: Sequence[str] = (),
    any_tags: Sequence[str] = (),
    limit: int = 20,
) -> list[dict[str, Any]]:
    """Search the knowledge index using FTS5 and/or multi-tag and metadata filters.

    - ``tags`` requires ALL specified tags (AND semantics).
    - ``any_tags`` requires AT LEAST ONE of the specified tags (OR semantics).
    - ``topic`` filters by derived note topic folder (``notes/<topic>/``).
    - ``query`` may be omitted to browse purely by tags/topic/kind/status.
    """
    required_tags = list(dict.fromkeys(t.strip() for t in tags if t.strip()))
    optional_tags = list(dict.fromkeys(t.strip() for t in any_tags if t.strip()))
    has_query = bool(query and query.strip())

    where_clauses: list[str] = []
    params: list[Any] = []

    if kind:
        where_clauses.append("e.kind = ?")
        params.append(kind)
    if topic:
        where_clauses.append("e.topic = ?")
        params.append(topic.strip())
    if status:
        where_clauses.append("e.status = ?")
        params.append(status)

    # Multi-tag AND filter: every required tag must match
    for tag in required_tags:
        where_clauses.append(
            "EXISTS (SELECT 1 FROM tags t WHERE t.urn = e.urn AND t.tag = ?)"
        )
        params.append(tag)

    # Multi-tag OR filter: at least one tag must match
    if optional_tags:
        placeholders = ",".join("?" for _ in optional_tags)
        where_clauses.append(
            f"EXISTS (SELECT 1 FROM tags t WHERE t.urn = e.urn AND t.tag IN ({placeholders}))"
        )
        params.extend(optional_tags)

    with contextlib.closing(_connect(root)) as conn:
        if has_query:
            assert query is not None
            fts_expr = _sanitize_fts_query(query)
            sql_template = """
                SELECT
                    e.urn, e.id, e.kind, e.title, e.entity_type, e.topic, e.status,
                    e.summary, e.file_path, e.updated_at,
                    bm25(entities_fts, 0.0, 10.0, 5.0, 4.0, 1.0) AS score,
                    snippet(entities_fts, 4, '[', ']', '...', 18) AS snippet
                FROM entities_fts
                JOIN entities e ON e.urn = entities_fts.urn
                WHERE entities_fts MATCH ?
                {extra_where}
                ORDER BY score ASC, e.kind ASC, e.id ASC
                LIMIT ?
            """
            extra_where = (
                "AND " + " AND ".join(where_clauses) if where_clauses else ""
            )
            sql = sql_template.format(extra_where=extra_where)
            try:
                rows = conn.execute(sql, (fts_expr, *params, limit)).fetchall()
            except sqlite3.OperationalError:
                # Fallback for queries containing characters like '?' or unmatched quotes
                fallback = _quote_all_terms(query)
                if not fallback:
                    return []
                rows = conn.execute(sql, (fallback, *params, limit)).fetchall()
        else:
            where_sql = ("WHERE " + " AND ".join(where_clauses)) if where_clauses else ""
            sql = f"""
                SELECT
                    e.urn, e.id, e.kind, e.title, e.entity_type, e.topic, e.status,
                    e.summary, e.file_path, e.updated_at,
                    NULL AS score,
                    '' AS snippet
                FROM entities e
                {where_sql}
                ORDER BY e.kind ASC, e.id ASC
                LIMIT ?
            """
            rows = conn.execute(sql, (*params, limit)).fetchall()

        urns = [r["urn"] for r in rows]
        tags_map = _fetch_tags_map(conn, urns)

        results: list[dict[str, Any]] = []
        for row in rows:
            results.append(
                {
                    "urn": row["urn"],
                    "id": row["id"],
                    "kind": row["kind"],
                    "title": row["title"],
                    "type": row["entity_type"],
                    "topic": row["topic"] or None,
                    "status": row["status"],
                    "summary": row["summary"],
                    "tags": tags_map.get(row["urn"], []),
                    "file_path": row["file_path"],
                    "updated_at": row["updated_at"],
                    "score": round(float(row["score"]), 4) if row["score"] is not None else None,
                    "snippet": row["snippet"] or "",
                }
            )
        return results


def list_tags(root: Path, *, kind: str | None = None) -> list[dict[str, Any]]:
    """Return all tags with entity counts, ordered by frequency then name."""
    with contextlib.closing(_connect(root)) as conn:
        if kind:
            rows = conn.execute(
                """
                SELECT t.tag, COUNT(*) AS count
                FROM tags t
                JOIN entities e ON e.urn = t.urn
                WHERE e.kind = ?
                GROUP BY t.tag
                ORDER BY count DESC, t.tag ASC
                """,
                (kind,),
            ).fetchall()
        else:
            rows = conn.execute(
                """
                SELECT tag, COUNT(*) AS count
                FROM tags
                GROUP BY tag
                ORDER BY count DESC, tag ASC
                """
            ).fetchall()
        return [{"tag": r["tag"], "count": int(r["count"])} for r in rows]


def _get_entity_with_conn(
    conn: sqlite3.Connection,
    urn: str,
    *,
    include_body: bool = False,
) -> dict[str, Any]:
    row = conn.execute("SELECT * FROM entities WHERE urn = ?", (urn,)).fetchone()
    if row is None:
        raise EntityNotFoundError(f"Entity '{urn}' not found in index.")

    tags = [
        r["tag"]
        for r in conn.execute("SELECT tag FROM tags WHERE urn = ? ORDER BY tag", (urn,)).fetchall()
    ]

    out_rows = conn.execute(
        """
        SELECT ed.rel, ed.dst_urn, ed.position, ed.note, e.title, e.kind, e.status, e.summary
        FROM edges ed
        LEFT JOIN entities e ON e.urn = ed.dst_urn
        WHERE ed.src_urn = ?
        ORDER BY ed.rel, COALESCE(ed.position, 0), ed.dst_urn
        """,
        (urn,),
    ).fetchall()

    in_rows = conn.execute(
        """
        SELECT ed.rel, ed.src_urn, ed.position, ed.note, e.title, e.kind, e.status, e.summary
        FROM edges ed
        LEFT JOIN entities e ON e.urn = ed.src_urn
        WHERE ed.dst_urn = ?
        ORDER BY ed.rel, COALESCE(ed.position, 0), ed.src_urn
        """,
        (urn,),
    ).fetchall()

    outgoing = [
        {
            "rel": r["rel"],
            "urn": r["dst_urn"],
            "title": r["title"] or r["dst_urn"],
            "kind": r["kind"],
            "status": r["status"],
            "position": r["position"],
            "note": r["note"],
        }
        for r in out_rows
    ]
    incoming = [
        {
            "rel": r["rel"],
            "urn": r["src_urn"],
            "title": r["title"] or r["src_urn"],
            "kind": r["kind"],
            "status": r["status"],
            "position": r["position"],
            "note": r["note"],
        }
        for r in in_rows
    ]

    collection_memberships = [
        {
            "urn": item["urn"],
            "title": item["title"],
            "position": item["position"],
            "note": item["note"],
        }
        for item in incoming
        if item["rel"] == "contains" and item["kind"] == "collection"
    ]

    runs: list[dict[str, Any]] = []
    if row["kind"] == "project":
        run_rows = conn.execute(
            """
            SELECT stage, status, ran_at, duration_sec, metrics_json
            FROM project_runs
            WHERE project_urn = ?
            ORDER BY stage
            """,
            (urn,),
        ).fetchall()
        for rr in run_rows:
            runs.append(
                {
                    "stage": rr["stage"],
                    "status": rr["status"],
                    "ran_at": rr["ran_at"],
                    "duration_sec": rr["duration_sec"],
                    "metrics": json.loads(rr["metrics_json"]) if rr["metrics_json"] else None,
                }
            )

    entity: dict[str, Any] = {
        "urn": row["urn"],
        "id": row["id"],
        "kind": row["kind"],
        "title": row["title"],
        "type": row["entity_type"],
        "topic": row["topic"] or None,
        "status": row["status"],
        "summary": row["summary"],
        "tags": tags,
        "file_path": row["file_path"],
        "updated_at": row["updated_at"],
        "collections": collection_memberships,
        "outgoing": outgoing,
        "incoming": incoming,
    }
    if row["kind"] == "project":
        entity["runs"] = runs
    if include_body:
        entity["body"] = row["body"]
    return entity


def get_entity(
    root: Path,
    identifier: str,
    *,
    include_body: bool = False,
) -> dict[str, Any]:
    """Fetch full indexed metadata, tags, relationships, and backlinks for an entity."""
    with contextlib.closing(_connect(root)) as conn:
        urn = resolve_urn(conn, identifier)
        return _get_entity_with_conn(conn, urn, include_body=include_body)


def get_collection(root: Path, collection_id: str) -> dict[str, Any]:
    """Return ordered items and any course metadata, with items grouped by lesson."""
    with contextlib.closing(_connect(root)) as conn:
        urn = collection_id if collection_id.startswith("collection:") else f"collection:{collection_id}"
        row = conn.execute(
            "SELECT * FROM entities WHERE urn = ? AND kind = 'collection'", (urn,)
        ).fetchone()
        if row is None:
            raise EntityNotFoundError(f"Collection '{collection_id}' not found in index.")

        tags = [
            r["tag"]
            for r in conn.execute("SELECT tag FROM tags WHERE urn = ? ORDER BY tag", (urn,)).fetchall()
        ]
        item_rows = conn.execute(
            """
            SELECT ed.position, ed.dst_urn, ed.note,
                   e.id, e.kind, e.title, e.entity_type, e.status, e.summary, e.file_path
            FROM edges ed
            LEFT JOIN entities e ON e.urn = ed.dst_urn
            WHERE ed.src_urn = ? AND ed.rel = 'contains'
            ORDER BY ed.position ASC
            """,
            (urn,),
        ).fetchall()

        item_urns = [r["dst_urn"] for r in item_rows]
        tags_map = _fetch_tags_map(conn, item_urns)

        items = [
            {
                "position": r["position"],
                "urn": r["dst_urn"],
                "id": r["id"],
                "kind": r["kind"],
                "title": r["title"] or r["dst_urn"],
                "type": r["entity_type"],
                "status": r["status"],
                "summary": r["summary"] or "",
                "tags": tags_map.get(r["dst_urn"], []),
                "file_path": r["file_path"] or "",
                "note": r["note"],
            }
            for r in item_rows
        ]

        raw_meta = json.loads(row["metadata_json"]) if row["metadata_json"] else {}
        overview = raw_meta.get("overview", "")
        if not isinstance(overview, str):
            overview = ""
        raw_importance = raw_meta.get("importance")
        importance = (
            raw_importance
            if isinstance(raw_importance, int) and not isinstance(raw_importance, bool)
            else None
        )

        collection = {
            "urn": row["urn"],
            "id": row["id"],
            "title": row["title"],
            "status": row["status"],
            "importance": importance,
            "description": row["summary"],
            "overview": overview.strip(),
            "tags": tags,
            "file_path": row["file_path"],
            "items": items,
        }
        curriculum = raw_meta.get("_curriculum")
        if isinstance(curriculum, dict):
            for key in ("code", "school", "path"):
                if key in curriculum:
                    collection[key] = curriculum[key]

            if lessons := curriculum.get("lessons"):
                # Keep the response field for clients, but lesson order owns it.
                collection["start"] = lessons[0]["id"]
                lesson_items: dict[str, list[dict[str, Any]]] = {
                    lesson["id"]: [] for lesson in lessons
                }
                assignments = curriculum.get("lesson_by_position", {})
                for item in items:
                    lesson_id = assignments.get(str(item["position"]))
                    if lesson_id in lesson_items:
                        item["lesson"] = lesson_id
                        lesson_items[lesson_id].append(item)
                collection["lessons"] = [
                    {**lesson, "items": lesson_items[lesson["id"]]} for lesson in lessons
                ]
        return collection


def get_context(
    root: Path,
    identifier: str,
    *,
    depth: int = 1,
    include_body: bool = True,
) -> dict[str, Any]:
    """Assemble an entity and its N-hop connected neighborhood for reading or AI agents."""
    depth = max(0, depth)
    with contextlib.closing(_connect(root)) as conn:
        root_urn = resolve_urn(conn, identifier)
        root_entity = _get_entity_with_conn(conn, root_urn, include_body=include_body)

        visited: set[str] = {root_urn}
        frontier: deque[tuple[str, int]] = deque([(root_urn, 0)])
        neighbor_entries: list[dict[str, Any]] = []

        while frontier:
            current_urn, current_depth = frontier.popleft()
            if current_depth >= depth:
                continue

            edge_rows = conn.execute(
                """
                SELECT src_urn, dst_urn, rel
                FROM edges
                WHERE src_urn = ? OR dst_urn = ?
                """,
                (current_urn, current_urn),
            ).fetchall()

            for er in edge_rows:
                next_urn = er["dst_urn"] if er["src_urn"] == current_urn else er["src_urn"]
                direction = "outgoing" if er["src_urn"] == current_urn else "incoming"
                if next_urn in visited:
                    continue
                ent_row = conn.execute(
                    """
                    SELECT urn, id, kind, title, entity_type, status, summary, file_path
                    FROM entities WHERE urn = ?
                    """,
                    (next_urn,),
                ).fetchone()
                if ent_row is None:
                    continue
                visited.add(next_urn)
                frontier.append((next_urn, current_depth + 1))
                neighbor_entries.append(
                    {
                        "distance": current_depth + 1,
                        "via": current_urn,
                        "direction": direction,
                        "rel": er["rel"],
                        "urn": ent_row["urn"],
                        "id": ent_row["id"],
                        "kind": ent_row["kind"],
                        "title": ent_row["title"],
                        "type": ent_row["entity_type"],
                        "status": ent_row["status"],
                        "summary": ent_row["summary"],
                        "file_path": ent_row["file_path"],
                    }
                )

        tags_map = _fetch_tags_map(conn, [n["urn"] for n in neighbor_entries])
        for entry in neighbor_entries:
            entry["tags"] = tags_map.get(entry["urn"], [])

        neighbor_entries.sort(key=lambda x: (x["distance"], x["kind"], x["id"]))
        return {
            "entity": root_entity,
            "depth": depth,
            "neighbors": neighbor_entries,
        }


def find_path(
    root: Path,
    src_identifier: str,
    dst_identifier: str,
    *,
    max_depth: int = 5,
) -> dict[str, Any]:
    """Find the shortest undirected path between two entities in the knowledge graph."""
    with contextlib.closing(_connect(root)) as conn:
        src_urn = resolve_urn(conn, src_identifier)
        dst_urn = resolve_urn(conn, dst_identifier)

        if src_urn == dst_urn:
            row = conn.execute("SELECT urn, title, kind FROM entities WHERE urn = ?", (src_urn,)).fetchone()
            return {
                "found": True,
                "from": src_urn,
                "to": dst_urn,
                "steps": [],
                "nodes": [{"urn": row["urn"], "title": row["title"], "kind": row["kind"]}],
            }

        # BFS tracking (urn, step_list)
        visited: set[str] = {src_urn}
        queue: deque[tuple[str, list[dict[str, str]]]] = deque([(src_urn, [])])

        found_steps: list[dict[str, str]] | None = None
        while queue:
            curr, steps = queue.popleft()
            if len(steps) >= max_depth:
                continue

            edge_rows = conn.execute(
                "SELECT src_urn, dst_urn, rel FROM edges WHERE src_urn = ? OR dst_urn = ?",
                (curr, curr),
            ).fetchall()

            for er in edge_rows:
                if er["src_urn"] == curr:
                    nxt = er["dst_urn"]
                    direction = "outgoing"
                else:
                    nxt = er["src_urn"]
                    direction = "incoming"
                if nxt in visited:
                    continue
                new_steps = steps + [
                    {
                        "from": curr,
                        "to": nxt,
                        "rel": er["rel"],
                        "direction": direction,
                    }
                ]
                if nxt == dst_urn:
                    found_steps = new_steps
                    break
                visited.add(nxt)
                queue.append((nxt, new_steps))
            if found_steps is not None:
                break

        if found_steps is None:
            return {
                "found": False,
                "from": src_urn,
                "to": dst_urn,
                "steps": [],
                "nodes": [],
            }

        node_urns = [src_urn] + [step["to"] for step in found_steps]
        placeholders = ",".join("?" for _ in node_urns)
        rows = conn.execute(
            f"SELECT urn, title, kind, summary FROM entities WHERE urn IN ({placeholders})",
            tuple(node_urns),
        ).fetchall()
        by_urn = {r["urn"]: dict(r) for r in rows}

        return {
            "found": True,
            "from": src_urn,
            "to": dst_urn,
            "steps": found_steps,
            "nodes": [by_urn.get(u, {"urn": u, "title": u, "kind": None, "summary": ""}) for u in node_urns],
        }
