import json
from pathlib import Path

import pytest

from kb.cli import main
from kb.indexer import build_index
from kb.mcp_server import handle_request
from kb.query import (
    AmbiguousEntityError,
    EntityNotFoundError,
    IndexMissingError,
    find_path,
    get_collection,
    get_context,
    get_entity,
    list_tags,
    search,
)


def _write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def _build_fixture_repo(tmp_path: Path) -> Path:
    _write(
        tmp_path / "references.bib",
        "@book{boyd2004convex,\n"
        "  title={Convex Optimization},\n"
        "  author={Boyd, Stephen and Vandenberghe, Lieven},\n"
        "  year={2004}\n"
        "}\n"
        "@book{trefethen1997numerical,\n"
        "  title={Numerical Linear Algebra},\n"
        "  author={Trefethen, Lloyd N. and Bau, David},\n"
        "  year={1997}\n"
        "}\n",
    )
    _write(
        tmp_path / "notes/math/eigenvalues.md",
        "---\n"
        "id: eigenvalues\n"
        "title: Eigenvalues and Eigenvectors\n"
        "status: active\n"
        "summary: Spectral properties of square matrices.\n"
        "tags: [mathematics, linear-algebra]\n"
        "related: [svd]\n"
        "---\n"
        "An orthogonal decomposition diagonalizes symmetric matrices. See [[svd]].\n",
    )
    _write(
        tmp_path / "notes/math/svd.md",
        "---\n"
        "id: svd\n"
        "title: Singular Value Decomposition\n"
        "status: active\n"
        "summary: Optimal low-rank matrix approximation and conditioning.\n"
        "tags: [mathematics, linear-algebra, numerical-stability]\n"
        "prerequisites: [eigenvalues]\n"
        "references: [trefethen1997numerical]\n"
        "---\n"
        "Truncated SVD minimizes Frobenius error and reveals numerical stability [@trefethen1997numerical].\n",
    )
    _write(
        tmp_path / "notes/ml/gradient-descent.md",
        "---\n"
        "id: gradient-descent\n"
        "title: Gradient Descent\n"
        "status: draft\n"
        "summary: First-order iterative optimization algorithm.\n"
        "tags: [optimization, machine-learning, numerical-stability]\n"
        "references: [boyd2004convex]\n"
        "---\n"
        "Step size depends on the Hessian eigenvalues via [[eigenvalues]] [@boyd2004convex].\n",
    )
    _write(
        tmp_path / "collections/la-course.yaml",
        "id: la-course\n"
        "title: Linear Algebra Foundations\n"
        "description: Core spectral methods for scientific computing.\n"
        "status: active\n"
        "tags: [mathematics, linear-algebra]\n"
        "items:\n"
        "  - ref: note:eigenvalues\n"
        "    note: Start here.\n"
        "  - ref: note:svd\n"
        "  - ref: project:svd-lab\n",
    )
    _write(
        tmp_path / "projects/svd-lab/project.yaml",
        "id: svd-lab\n"
        "title: SVD Lab\n"
        "summary: Benchmarks for truncated SVD image compression.\n"
        "status: active\n"
        "tags: [linear-algebra, numerical-stability]\n"
        "notes: [svd]\n"
        "references: [trefethen1997numerical]\n"
        "presentation:\n"
        "  entry: report.qmd\n",
    )
    _write(
        tmp_path / "projects/svd-lab/report.qmd",
        "# SVD Lab\n\nCompression experiments using [[svd]].\n",
    )
    # Fake cached run manifest + metrics to verify run ingestion
    _write(
        tmp_path / "projects/svd-lab/outputs/metrics.json",
        json.dumps({"rmse": 0.012, "rank": 20}),
    )
    _write(
        tmp_path / "projects/svd-lab/outputs/.cache/run.json",
        json.dumps(
            {
                "stage": "run",
                "status": "success",
                "started_at": "2026-12-09T12:00:00Z",
                "duration_seconds": 1.25,
                "outputs": {"outputs/metrics.json": "sha256:abc"},
            }
        ),
    )
    return tmp_path


def test_query_requires_built_index(tmp_path: Path) -> None:
    with pytest.raises(IndexMissingError):
        search(tmp_path, "svd")


def test_build_index_is_idempotent_and_ingests_runs(tmp_path: Path) -> None:
    root = _build_fixture_repo(tmp_path)
    stats1 = build_index(root)
    stats2 = build_index(root)

    assert stats1.notes == stats2.notes == 3
    assert stats1.collections == stats2.collections == 1
    assert stats1.projects == stats2.projects == 1
    assert stats1.references == stats2.references == 2
    assert stats1.project_runs == 1

    proj = get_entity(root, "project:svd-lab")
    assert proj["runs"][0]["stage"] == "run"
    assert proj["runs"][0]["metrics"] == {"rmse": 0.012, "rank": 20}


def test_fts_search_stemming_hyphen_tokens_and_weights(tmp_path: Path) -> None:
    root = _build_fixture_repo(tmp_path)
    build_index(root)

    # Stemming: "approximating" -> "approximation"
    res = search(root, "approximating")
    assert [r["urn"] for r in res] == ["note:svd"]

    # Hyphenated tag/phrase should not fail or negate in FTS5
    res_hyphen = search(root, "numerical-stability")
    urns = {r["urn"] for r in res_hyphen}
    assert {"note:svd", "note:gradient-descent", "project:svd-lab"} <= urns

    # Quoted phrase containing hyphenated word must remain valid FTS5 syntax
    res_quoted = search(root, '"low-rank matrix"')
    assert [r["urn"] for r in res_quoted] == ["note:svd"]

    # Unbalanced quotes should fall back gracefully without crashing
    assert isinstance(search(root, '"unclosed query?'), list)


def test_multi_tag_and_or_queries_without_text(tmp_path: Path) -> None:
    root = _build_fixture_repo(tmp_path)
    build_index(root)

    # AND across multiple tags (no text query)
    both = search(root, tags=["mathematics", "numerical-stability"])
    assert [r["urn"] for r in both] == ["note:svd"]

    # OR across tags
    either = search(root, kind="note", any_tags=["optimization", "linear-algebra"])
    assert {r["urn"] for r in either} == {"note:eigenvalues", "note:svd", "note:gradient-descent"}

    # Combine AND + OR + FTS text
    combined = search(
        root,
        "orthogonal",
        tags=["mathematics"],
        any_tags=["linear-algebra", "optimization"],
    )
    assert [r["urn"] for r in combined] == ["note:eigenvalues"]

    # Derived topic filter from notes/<topic>/
    math_notes = search(root, topic="math")
    assert {r["id"] for r in math_notes} == {"eigenvalues", "svd"}
    ml_notes = search(root, topic="ml")
    assert [r["id"] for r in ml_notes] == ["gradient-descent"]
    assert ml_notes[0]["topic"] == "ml"

    # Tag inventory
    all_tags = {row["tag"]: row["count"] for row in list_tags(root)}
    assert all_tags["linear-algebra"] == 4  # 2 notes + 1 collection + 1 project
    note_tags = {row["tag"]: row["count"] for row in list_tags(root, kind="note")}
    assert note_tags["linear-algebra"] == 2


def test_entity_backlinks_collections_context_and_graph_path(tmp_path: Path) -> None:
    root = _build_fixture_repo(tmp_path)
    build_index(root)

    # Derived collection membership & project backlink on note:svd
    svd = get_entity(root, "svd")
    assert svd["collections"] == [
        {
            "urn": "collection:la-course",
            "title": "Linear Algebra Foundations",
            "position": 2,
            "note": "",
        }
    ]
    incoming_pairs = {(e["rel"], e["urn"]) for e in svd["incoming"]}
    assert ("documents", "project:svd-lab") in incoming_pairs
    assert ("related", "note:eigenvalues") in incoming_pairs

    # Ordered collection retrieval
    col = get_collection(root, "la-course")
    assert [item["urn"] for item in col["items"]] == [
        "note:eigenvalues",
        "note:svd",
        "project:svd-lab",
    ]
    assert col["items"][0]["note"] == "Start here."

    # 1-hop context for gradient-descent reaches eigenvalues and boyd2004convex
    ctx = get_context(root, "gradient-descent", depth=1)
    nb_urns = {n["urn"] for n in ctx["neighbors"]}
    assert {"note:eigenvalues", "ref:boyd2004convex"} <= nb_urns
    assert "body" in ctx["entity"]

    # Shortest path from gradient-descent to svd-lab goes through eigenvalues -> svd -> svd-lab (or via collection)
    path = find_path(root, "gradient-descent", "svd-lab")
    assert path["found"] is True
    assert path["nodes"][0]["urn"] == "note:gradient-descent"
    assert path["nodes"][-1]["urn"] == "project:svd-lab"
    assert len(path["steps"]) <= 3


def test_ambiguous_slug_raises_clear_error(tmp_path: Path) -> None:
    root = _build_fixture_repo(tmp_path)
    _write(
        root / "projects/svd/project.yaml",
        "id: svd\ntitle: SVD Project\nsummary: Same slug as note.\n",
    )
    build_index(root)
    with pytest.raises(AmbiguousEntityError):
        get_entity(root, "svd")
    # Explicit URN still works unambiguously
    assert get_entity(root, "note:svd")["kind"] == "note"
    assert get_entity(root, "project:svd")["kind"] == "project"

    with pytest.raises(EntityNotFoundError):
        get_entity(root, "does-not-exist")


@pytest.fixture
def course_repo(tmp_path: Path) -> Path:
    root = _build_fixture_repo(tmp_path)
    legacy_stats = build_index(root)
    _write(
        root / "curriculum.yaml",
        "schools:\n"
        "  - id: mathematics\n"
        "    title: Mathematics\n"
        "    purpose: Connect algebra and computation.\n"
        "    start: la-course\n"
        "    courses:\n"
        "      - id: la-outline\n"
        "        code: LA101\n"
        "        title: Future Investigations\n"
        "        question: How can we use tensor networks?\n"
        "      - id: la-course\n"
        "        code: LA102\n",
    )
    _write(
        root / "collections/la-course.yaml",
        "id: la-course\n"
        "title: Linear Algebra Foundations\n"
        "description: Core spectral methods for scientific computing.\n"
        "overview: An ordered study path.\n"
        "importance: 4\n"
        "tags: [mathematics, linear-algebra]\n"
        "start: spectrum\n"
        "lessons:\n"
        "  - id: certificates\n"
        "    title: Spectral Gaps\n"
        "    question: Why are spectral gaps useful?\n"
        "    objective: Explain a posteriori bounds.\n"
        "    resources: |\n"
        "      - Read [@trefethen1997numerical].\n"
        "      - Try the [exercise](https://example.com/exercise).\n"
        "  - id: spectrum\n"
        "    title: When can a matrix be diagonalized?\n"
        "    objective: Predict perturbation sensitivity.\n"
        "    minutes: 20\n"
        "items:\n"
        "  - ref: note:eigenvalues\n"
        "    note: Start here.\n"
        "    lesson: spectrum\n"
        "  - note:svd\n"
        "  - ref: project:svd-lab\n"
        "    lesson: spectrum\n",
    )
    _write(root / "learning/profile.md", "Private profile: unicorn preferences.\n")
    _write(root / "learning/sessions/secret.md", "Private session: pterodactyl feedback.\n")
    stats = build_index(root)
    assert (stats.collections, stats.edges) == (legacy_stats.collections, legacy_stats.edges)
    return root


def test_course_index_search_and_membership(course_repo: Path) -> None:
    urn = "collection:la-course"
    for text in ("LA102", "Spectral Gaps", "Why are spectral gaps useful?", "perturbation sensitivity"):
        assert [result["urn"] for result in search(course_repo, text)] == [urn]
    for text in ("LA101", "tensor networks", "unicorn", "pterodactyl"):
        assert search(course_repo, text) == []
    with pytest.raises(EntityNotFoundError):
        get_collection(course_repo, "la-outline")

    course = get_entity(course_repo, urn, include_body=True)
    assert course["body"] == "Core spectral methods for scientific computing.\n\nAn ordered study path."
    assert [edge["urn"] for edge in course["outgoing"]] == ["note:eigenvalues", "note:svd", "project:svd-lab"]
    assert get_entity(course_repo, "note:eigenvalues")["collections"] == [
        {"urn": urn, "title": "Linear Algebra Foundations", "position": 1, "note": "Start here."},
    ]


def test_collection_lessons_in_cli_and_mcp(
    course_repo: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    args = ["--root", str(course_repo), "collection", "la-course"]
    assert main([*args, "--json"]) == 0
    collection = json.loads(capsys.readouterr().out)
    assert collection["urn"] == "collection:la-course"
    assert collection["importance"] == 4
    assert collection["overview"] == "An ordered study path."
    assert collection["code"] == "LA102"
    assert collection["school"] == {
        "id": "mathematics",
        "title": "Mathematics",
        "purpose": "Connect algebra and computation.",
        "start": "la-course",
    }
    assert collection["start"] == "certificates"
    first, second = collection["lessons"]
    assert first == {
        "id": "certificates",
        "title": "Spectral Gaps",
        "question": "Why are spectral gaps useful?",
        "objective": "Explain a posteriori bounds.",
        "minutes": None,
        "resources": "- Read [@trefethen1997numerical].\n- Try the [exercise](https://example.com/exercise).",
        "items": [],
    }
    assert (second["id"], second["minutes"], second["question"]) == ("spectrum", 20, None)
    assert second["resources"] is None
    items = collection["items"]
    assert [item["urn"] for item in items] == ["note:eigenvalues", "note:svd", "project:svd-lab"]
    assert [item.get("lesson") for item in items] == ["spectrum", None, "spectrum"]
    assert second["items"] == [items[0], items[2]]

    response = handle_request(
        course_repo,
        {
            "jsonrpc": "2.0",
            "id": 1,
            "method": "tools/call",
            "params": {"name": "get_collection", "arguments": {"collection_id": collection["urn"]}},
        },
    )
    assert response is not None
    assert response["result"]["isError"] is False
    assert json.loads(response["result"]["content"][0]["text"]) == collection

    assert main(args) == 0
    text = capsys.readouterr().out
    assert "course: LA102 | Mathematics" in text
    assert text.index("1. Spectral Gaps\n       Why are spectral gaps useful?") < text.index(
        "2. When can a matrix be diagonalized? (20 min)"
    )
    assert "suggested start" not in text.lower()
    assert "Predict perturbation sensitivity." in text
    assert text.count("Resources:") == 1
    assert "Resources:\n         - Read [@trefethen1997numerical]." in text
    assert "further material:\n    2. note:svd - Singular Value Decomposition" in text


def test_cli_index_search_info_collection_context_path_json(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    root = _build_fixture_repo(tmp_path)

    assert main(["--root", str(root), "index", "--json"]) == 0
    idx_out = json.loads(capsys.readouterr().out)
    assert idx_out["notes"] == 3

    assert (
        main(
            [
                "--root",
                str(root),
                "search",
                "--tag",
                "mathematics",
                "--tag",
                "numerical-stability",
                "--json",
            ]
        )
        == 0
    )
    search_out = json.loads(capsys.readouterr().out)
    assert [r["id"] for r in search_out] == ["svd"]

    assert main(["--root", str(root), "tags", "--json"]) == 0
    assert any(t["tag"] == "linear-algebra" for t in json.loads(capsys.readouterr().out))

    assert main(["--root", str(root), "info", "svd", "--json"]) == 0
    assert json.loads(capsys.readouterr().out)["urn"] == "note:svd"

    assert main(["--root", str(root), "collection", "la-course", "--json"]) == 0
    collection = json.loads(capsys.readouterr().out)
    assert len(collection["items"]) == 3
    assert {"code", "school", "start", "lessons"}.isdisjoint(collection)
    assert main(["--root", str(root), "collection", "la-course"]) == 0
    assert "  items:\n    1. note:eigenvalues - Eigenvalues and Eigenvectors\n       Start here." in (
        capsys.readouterr().out
    )

    assert main(["--root", str(root), "context", "svd", "--depth", "1", "--json"]) == 0
    assert json.loads(capsys.readouterr().out)["entity"]["urn"] == "note:svd"

    assert main(["--root", str(root), "path", "gradient-descent", "svd", "--json"]) == 0
    assert json.loads(capsys.readouterr().out)["found"] is True
