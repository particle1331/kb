"""Zero-dependency read-only MCP (Model Context Protocol) server over stdio.

Wraps ``kb.query`` so AI agents can search notes/projects/collections via FTS5 and
multi-tag filters, traverse graph neighborhoods, and inspect cached results.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any, TextIO

from kb import __version__
from kb.indexer import build_index
from kb.loader import load_repository
from kb.paths import RepoPaths
from kb.query import (
    QueryError,
    find_path,
    get_collection,
    get_context,
    get_entity,
    list_tags,
    search,
)
from kb.validator import validate_repository

PROTOCOL_VERSION = "2024-11-05"

TOOLS: list[dict[str, Any]] = [
    {
        "name": "search",
        "description": (
            "Search notes, collections, projects, and references using SQLite FTS5 full-text "
            "search and/or multi-tag filters (tags = AND, any_tags = OR)."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "query": {
                    "type": "string",
                    "description": "Optional FTS5 search query. Omit to browse purely by tags/metadata.",
                },
                "kind": {
                    "type": "string",
                    "enum": ["note", "collection", "project", "reference"],
                    "description": "Filter by entity kind.",
                },
                "topic": {
                    "type": "string",
                    "description": "Filter by derived note topic folder (notes/<topic>/).",
                },
                "status": {
                    "type": "string",
                    "description": "Filter by entity status (e.g. active, draft, evergreen).",
                },
                "tags": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "Require ALL of these tags (AND semantics).",
                },
                "any_tags": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "Require AT LEAST ONE of these tags (OR semantics).",
                },
                "limit": {
                    "type": "integer",
                    "minimum": 1,
                    "maximum": 100,
                    "default": 20,
                    "description": "Maximum number of matches to return.",
                },
            },
        },
    },
    {
        "name": "list_tags",
        "description": "List all indexed tags and their usage counts across the knowledge base.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "kind": {
                    "type": "string",
                    "enum": ["note", "collection", "project"],
                    "description": "Optional entity kind filter.",
                },
            },
        },
    },
    {
        "name": "get_entity",
        "description": (
            "Retrieve metadata, tags, collection memberships, outgoing links, incoming backlinks, "
            "latest cached project runs/metrics, and optionally full Markdown body for any entity."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "identifier": {
                    "type": "string",
                    "description": "Entity slug (e.g. 'attention-scaling') or canonical URN (e.g. 'note:attention-scaling').",
                },
                "include_body": {
                    "type": "boolean",
                    "default": False,
                    "description": "Whether to include the full Markdown body.",
                },
            },
            "required": ["identifier"],
        },
    },
    {
        "name": "get_collection",
        "description": (
            "Retrieve an ordered collection manifest with resolved titles, summaries, and item annotations. "
            "Includes any school and course code, and ordered lessons with guiding questions, objectives and materials. "
            "Start with lesson 1."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "collection_id": {
                    "type": "string",
                    "description": "Collection ID or URN (e.g. 'transformer-architecture').",
                },
            },
            "required": ["collection_id"],
        },
    },
    {
        "name": "get_context",
        "description": (
            "Retrieve an entity together with its N-hop connected neighborhood "
            "(prerequisites, related notes, backlinks, containing collections, linked projects, citations)."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "identifier": {
                    "type": "string",
                    "description": "Entity slug or canonical URN.",
                },
                "depth": {
                    "type": "integer",
                    "minimum": 0,
                    "maximum": 3,
                    "default": 1,
                    "description": "Graph traversal depth (default: 1).",
                },
                "include_body": {
                    "type": "boolean",
                    "default": True,
                    "description": "Whether to include the root entity's Markdown body.",
                },
            },
            "required": ["identifier"],
        },
    },
    {
        "name": "find_path",
        "description": "Find the shortest undirected connection path between two entities in the knowledge graph.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "src": {"type": "string", "description": "Starting entity ID or URN."},
                "dst": {"type": "string", "description": "Destination entity ID or URN."},
                "max_depth": {
                    "type": "integer",
                    "minimum": 1,
                    "maximum": 8,
                    "default": 5,
                    "description": "Maximum number of hops.",
                },
            },
            "required": ["src", "dst"],
        },
    },
    {
        "name": "check_health",
        "description": "Validate repository schemas, IDs, wikilinks, and citations without modifying files.",
        "inputSchema": {
            "type": "object",
            "properties": {},
        },
    },
]


def _ensure_index_if_enabled(root: Path, auto_index: bool) -> None:
    if auto_index and not RepoPaths(root).index_db.is_file():
        build_index(root)


def call_tool(
    root: Path,
    name: str,
    arguments: dict[str, Any] | None = None,
    *,
    auto_index: bool = False,
) -> tuple[Any, bool]:
    """Dispatch an MCP tool call. Returns (payload, is_error)."""
    args = arguments or {}
    try:
        if name == "check_health":
            repo = load_repository(root)
            diags = validate_repository(repo)
            errors = [d.to_dict() for d in diags if d.level == "error"]
            warnings = [d.to_dict() for d in diags if d.level == "warning"]
            return (
                {
                    "ok": len(errors) == 0,
                    "counts": {
                        "notes": len(repo.notes),
                        "collections": len(repo.collections),
                        "projects": len(repo.projects),
                        "references": len(repo.references),
                        "errors": len(errors),
                        "warnings": len(warnings),
                    },
                    "diagnostics": [d.to_dict() for d in diags],
                },
                False,
            )

        _ensure_index_if_enabled(root, auto_index)

        if name == "search":
            result = search(
                root,
                query=args.get("query"),
                kind=args.get("kind"),
                topic=args.get("topic"),
                status=args.get("status"),
                tags=args.get("tags") or (),
                any_tags=args.get("any_tags") or (),
                limit=int(args.get("limit", 20)),
            )
            return result, False

        if name == "list_tags":
            return list_tags(root, kind=args.get("kind")), False

        if name == "get_entity":
            ident = args.get("identifier")
            if not isinstance(ident, str) or not ident.strip():
                return {"error": "Missing required string argument 'identifier'."}, True
            return (
                get_entity(root, ident, include_body=bool(args.get("include_body", False))),
                False,
            )

        if name == "get_collection":
            collection_id = args.get("collection_id")
            if not isinstance(collection_id, str) or not collection_id.strip():
                return {"error": "Missing required string argument 'collection_id'."}, True
            return get_collection(root, collection_id), False

        if name == "get_context":
            ident = args.get("identifier")
            if not isinstance(ident, str) or not ident.strip():
                return {"error": "Missing required string argument 'identifier'."}, True
            return (
                get_context(
                    root,
                    ident,
                    depth=int(args.get("depth", 1)),
                    include_body=bool(args.get("include_body", True)),
                ),
                False,
            )

        if name == "find_path":
            src = args.get("src")
            dst = args.get("dst")
            if not isinstance(src, str) or not isinstance(dst, str):
                return {"error": "Missing required string arguments 'src' and 'dst'."}, True
            return find_path(root, src, dst, max_depth=int(args.get("max_depth", 5))), False

        return {"error": f"Unknown tool '{name}'."}, True
    except (QueryError, ValueError, TypeError) as exc:
        return {"error": str(exc)}, True


def handle_request(
    root: Path,
    request: dict[str, Any],
    *,
    auto_index: bool = False,
) -> dict[str, Any] | None:
    """Process one JSON-RPC 2.0 MCP message and return a response dict (or None for notifications)."""
    method = request.get("method")
    req_id = request.get("id")
    params = request.get("params") if isinstance(request.get("params"), dict) else {}

    # Notifications have no 'id' and expect no response
    if req_id is None:
        return None

    if method == "initialize":
        client_version = params.get("protocolVersion")
        negotiated = client_version if isinstance(client_version, str) else PROTOCOL_VERSION
        return {
            "jsonrpc": "2.0",
            "id": req_id,
            "result": {
                "protocolVersion": negotiated,
                "capabilities": {"tools": {}},
                "serverInfo": {
                    "name": "kb-knowledge-server",
                    "version": __version__,
                },
            },
        }

    if method == "ping":
        return {"jsonrpc": "2.0", "id": req_id, "result": {}}

    if method == "tools/list":
        return {"jsonrpc": "2.0", "id": req_id, "result": {"tools": TOOLS}}

    if method == "tools/call":
        tool_name = params.get("name")
        tool_args = params.get("arguments")
        if not isinstance(tool_name, str):
            return {
                "jsonrpc": "2.0",
                "id": req_id,
                "error": {"code": -32602, "message": "Invalid params: missing tool name."},
            }
        payload, is_error = call_tool(
            root,
            tool_name,
            tool_args if isinstance(tool_args, dict) else {},
            auto_index=auto_index,
        )
        return {
            "jsonrpc": "2.0",
            "id": req_id,
            "result": {
                "content": [
                    {
                        "type": "text",
                        "text": json.dumps(payload, indent=2),
                    }
                ],
                "isError": is_error,
            },
        }

    return {
        "jsonrpc": "2.0",
        "id": req_id,
        "error": {"code": -32601, "message": f"Method not found: {method}"},
    }


def serve_stdio(
    root: Path,
    *,
    auto_index: bool = False,
    stdin: TextIO | None = None,
    stdout: TextIO | None = None,
) -> int:
    """Run the line-delimited JSON-RPC stdio loop until EOF."""
    in_stream = stdin if stdin is not None else sys.stdin
    out_stream = stdout if stdout is not None else sys.stdout

    for raw_line in in_stream:
        line = raw_line.strip()
        if not line:
            continue
        try:
            message = json.loads(line)
        except json.JSONDecodeError as exc:
            err_resp = {
                "jsonrpc": "2.0",
                "id": None,
                "error": {"code": -32700, "message": f"Parse error: {exc}"},
            }
            out_stream.write(json.dumps(err_resp) + "\n")
            out_stream.flush()
            continue

        if not isinstance(message, dict):
            err_resp = {
                "jsonrpc": "2.0",
                "id": None,
                "error": {"code": -32600, "message": "Invalid Request: expected JSON object."},
            }
            out_stream.write(json.dumps(err_resp) + "\n")
            out_stream.flush()
            continue

        response = handle_request(root, message, auto_index=auto_index)
        if response is not None:
            out_stream.write(json.dumps(response) + "\n")
            out_stream.flush()

    return 0
