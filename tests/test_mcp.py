import io
import json
from pathlib import Path

from kb.indexer import build_index
from kb.mcp_server import handle_request, serve_stdio


def _write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def _make_mcp_repo(tmp_path: Path) -> Path:
    _write(
        tmp_path / "references.bib",
        "@book{strang2016linear,\n  title={Introduction to Linear Algebra},\n  year={2016}\n}\n",
    )
    _write(
        tmp_path / "notes/math/eigenvalues.qmd",
        "---\n"
        "id: eigenvalues\n"
        "title: Eigenvalues\n"
        "tags: [mathematics, linear-algebra]\n"
        "related: [svd]\n"
        "---\n"
        "Invariant directions of square matrices.\n",
    )
    _write(
        tmp_path / "notes/math/svd.qmd",
        "---\n"
        "id: svd\n"
        "title: SVD\n"
        "tags: [mathematics, linear-algebra, numerical-methods]\n"
        "prerequisites: [eigenvalues]\n"
        "references: [strang2016linear]\n"
        "---\n"
        "Low-rank approximation via [[eigenvalues]] [@strang2016linear].\n",
    )
    _write(
        tmp_path / "collections/la.yaml",
        "id: la\n"
        "title: Linear Algebra\n"
        "description: Core sequence.\n"
        "tags: [mathematics]\n"
        "items:\n"
        "  - ref: note:eigenvalues\n"
        "  - ref: note:svd\n",
    )
    return tmp_path


def _decode_tool_response(resp: dict) -> tuple[object, bool]:
    result = resp["result"]
    payload = json.loads(result["content"][0]["text"])
    return payload, bool(result["isError"])


def test_mcp_lifecycle_and_all_tools(tmp_path: Path) -> None:
    root = _make_mcp_repo(tmp_path)
    build_index(root)

    # initialize + notification + ping + tools/list
    init_resp = handle_request(
        root,
        {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": "2024-11-05"}},
    )
    assert init_resp is not None
    assert init_resp["result"]["serverInfo"]["name"] == "kb-knowledge-server"

    assert handle_request(root, {"jsonrpc": "2.0", "method": "notifications/initialized"}) is None

    ping_resp = handle_request(root, {"jsonrpc": "2.0", "id": 2, "method": "ping"})
    assert ping_resp == {"jsonrpc": "2.0", "id": 2, "result": {}}

    list_resp = handle_request(root, {"jsonrpc": "2.0", "id": 3, "method": "tools/list"})
    assert list_resp is not None
    tool_names = {t["name"] for t in list_resp["result"]["tools"]}
    assert {
        "search",
        "list_tags",
        "get_entity",
        "get_collection",
        "get_context",
        "find_path",
        "check_health",
    } <= tool_names

    # search with multi-tag AND
    search_resp = handle_request(
        root,
        {
            "jsonrpc": "2.0",
            "id": 4,
            "method": "tools/call",
            "params": {
                "name": "search",
                "arguments": {"tags": ["mathematics", "numerical-methods"]},
            },
        },
    )
    payload, is_err = _decode_tool_response(search_resp)  # type: ignore[arg-type]
    assert is_err is False
    assert [r["id"] for r in payload] == ["svd"]  # type: ignore[union-attr]

    # list_tags
    tags_resp = handle_request(
        root,
        {"jsonrpc": "2.0", "id": 5, "method": "tools/call", "params": {"name": "list_tags", "arguments": {}}},
    )
    tags_payload, is_err = _decode_tool_response(tags_resp)  # type: ignore[arg-type]
    assert is_err is False
    assert any(t["tag"] == "linear-algebra" for t in tags_payload)  # type: ignore[union-attr]

    # get_entity with body
    ent_resp = handle_request(
        root,
        {
            "jsonrpc": "2.0",
            "id": 6,
            "method": "tools/call",
            "params": {"name": "get_entity", "arguments": {"identifier": "svd", "include_body": True}},
        },
    )
    ent_payload, is_err = _decode_tool_response(ent_resp)  # type: ignore[arg-type]
    assert is_err is False
    assert ent_payload["urn"] == "note:svd"  # type: ignore[index]
    assert "Low-rank" in ent_payload["body"]  # type: ignore[index]

    # get_collection
    col_resp = handle_request(
        root,
        {
            "jsonrpc": "2.0",
            "id": 7,
            "method": "tools/call",
            "params": {"name": "get_collection", "arguments": {"collection_id": "la"}},
        },
    )
    col_payload, is_err = _decode_tool_response(col_resp)  # type: ignore[arg-type]
    assert is_err is False
    assert [item["id"] for item in col_payload["items"]] == ["eigenvalues", "svd"]  # type: ignore[index]

    # get_context + find_path + check_health
    ctx_resp = handle_request(
        root,
        {"jsonrpc": "2.0", "id": 8, "method": "tools/call", "params": {"name": "get_context", "arguments": {"identifier": "svd", "depth": 1}}},
    )
    ctx_payload, is_err = _decode_tool_response(ctx_resp)  # type: ignore[arg-type]
    assert is_err is False
    assert any(n["urn"] == "note:eigenvalues" for n in ctx_payload["neighbors"])  # type: ignore[index]

    path_resp = handle_request(
        root,
        {"jsonrpc": "2.0", "id": 9, "method": "tools/call", "params": {"name": "find_path", "arguments": {"src": "eigenvalues", "dst": "svd"}}},
    )
    path_payload, is_err = _decode_tool_response(path_resp)  # type: ignore[arg-type]
    assert is_err is False
    assert path_payload["found"] is True  # type: ignore[index]

    health_resp = handle_request(
        root,
        {"jsonrpc": "2.0", "id": 10, "method": "tools/call", "params": {"name": "check_health", "arguments": {}}},
    )
    health_payload, is_err = _decode_tool_response(health_resp)  # type: ignore[arg-type]
    assert is_err is False
    assert health_payload["ok"] is True  # type: ignore[index]


def test_mcp_stdio_loop_handles_missing_index_auto_index_and_errors(tmp_path: Path) -> None:
    root = _make_mcp_repo(tmp_path)

    # Without --auto-index and no index.db, search returns isError=True cleanly
    missing_resp = handle_request(
        root,
        {"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": "search", "arguments": {"query": "svd"}}},
        auto_index=False,
    )
    payload, is_err = _decode_tool_response(missing_resp)  # type: ignore[arg-type]
    assert is_err is True
    assert "kb index" in payload["error"]  # type: ignore[index]

    # With auto_index=True over stdio loop + malformed JSON + unknown tool
    messages = "\n".join(
        [
            "{not valid json",
            json.dumps({"jsonrpc": "2.0", "method": "notifications/initialized"}),
            json.dumps(
                {
                    "jsonrpc": "2.0",
                    "id": 11,
                    "method": "tools/call",
                    "params": {"name": "search", "arguments": {"query": "svd"}},
                }
            ),
            json.dumps(
                {
                    "jsonrpc": "2.0",
                    "id": 12,
                    "method": "tools/call",
                    "params": {"name": "unknown_tool", "arguments": {}},
                }
            ),
        ]
    ) + "\n"

    out_buf = io.StringIO()
    exit_code = serve_stdio(root, auto_index=True, stdin=io.StringIO(messages), stdout=out_buf)
    assert exit_code == 0

    responses = [json.loads(line) for line in out_buf.getvalue().splitlines() if line.strip()]
    assert len(responses) == 3  # notification produces no response
    assert responses[0]["error"]["code"] == -32700
    assert responses[1]["id"] == 11
    search_payload, search_err = _decode_tool_response(responses[1])
    assert search_err is False
    assert [r["id"] for r in search_payload] == ["svd"]  # type: ignore[union-attr]
    assert responses[2]["id"] == 12
    _, unk_err = _decode_tool_response(responses[2])
    assert unk_err is True
