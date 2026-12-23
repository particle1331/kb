import json
from pathlib import Path

import pytest

from kb.cli import main


def test_scaffold_workflow_passes_check_and_lists_entities(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    # Default note format is .ipynb using topic/id shorthand; --qmd creates .qmd
    assert main(["--root", str(tmp_path), "new", "note", "ml/gradient-descent"]) == 0
    assert main(["--root", str(tmp_path), "new", "note", "convexity", "--topic", "math", "--qmd"]) == 0
    assert main(["--root", str(tmp_path), "new", "collection", "optimization-basics"]) == 0
    assert main(["--root", str(tmp_path), "new", "project", "gd-lab"]) == 0
    capsys.readouterr()

    assert (tmp_path / "notes/ml/gradient-descent.ipynb").is_file()
    assert (tmp_path / "notes/math/convexity.qmd").is_file()

    nb = json.loads((tmp_path / "notes/ml/gradient-descent.ipynb").read_text(encoding="utf-8"))
    assert nb["cells"][0]["cell_type"] == "raw"
    assert "type:" not in "".join(nb["cells"][0]["source"])
    assert nb["cells"][1]["cell_type"] == "code"
    assert nb["cells"][1]["source"] == [
        "#| echo: false\n",
        "%config InlineBackend.figure_format = 'svg'",
    ]
    assert "type:" not in (tmp_path / "notes/math/convexity.qmd").read_text(encoding="utf-8")

    # Validate freshly scaffolded repository (strict: zero warnings too)
    assert main(["--root", str(tmp_path), "check", "--strict", "--json"]) == 0
    check_payload = json.loads(capsys.readouterr().out)
    assert check_payload["ok"] is True
    assert check_payload["counts"]["notes"] == 2
    assert check_payload["counts"]["collections"] == 1
    assert check_payload["counts"]["projects"] == 1
    assert check_payload["counts"]["errors"] == 0

    # List entities as JSON
    assert main(["--root", str(tmp_path), "list", "all", "--json"]) == 0
    list_payload = json.loads(capsys.readouterr().out)
    assert {n["id"]: (n["topic"], n["format"]) for n in list_payload["notes"]} == {
        "gradient-descent": ("ml", "ipynb"),
        "convexity": ("math", "qmd"),
    }
    assert [c["id"] for c in list_payload["collections"]] == ["optimization-basics"]
    assert [p["id"] for p in list_payload["projects"]] == ["gd-lab"]


def test_scaffold_requires_one_level_topic_and_rejects_duplicates(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    # Missing topic folder is rejected
    assert main(["--root", str(tmp_path), "new", "note", "orphan"]) == 1
    assert "topic" in capsys.readouterr().err.lower()

    # Nested topic folder is rejected
    assert main(["--root", str(tmp_path), "new", "note", "too-deep", "--topic", "math/la"]) == 1
    assert "single folder" in capsys.readouterr().err.lower()

    assert main(["--root", str(tmp_path), "new", "note", "bayes-rule", "--dir", "prob"]) == 0
    capsys.readouterr()
    assert main(["--root", str(tmp_path), "new", "note", "bayes-rule", "--dir", "stats"]) == 1
    err = capsys.readouterr().err
    assert "already exists" in err


def test_check_returns_nonzero_on_errors(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    note_path = tmp_path / "notes/math/bad.qmd"
    note_path.parent.mkdir(parents=True)
    note_path.write_text("---\nid: Bad_ID\ntitle: Bad\n---\n", encoding="utf-8")

    assert main(["--root", str(tmp_path), "check"]) == 1
    out = capsys.readouterr().out
    assert "invalid-id" in out


def test_learn_records_once_and_resumes_without_index(
    tmp_path: Path, capsys: pytest.CaptureFixture[str],
) -> None:
    (tmp_path / "curriculum.yaml").write_text(
        "schools:\n  - id: ml\n    title: ML\n    purpose: Understand models.\n"
        "    start: attention\n    courses: [{id: attention, code: ML102}]\n",
        encoding="utf-8",
    )
    (tmp_path / "collections").mkdir()
    (tmp_path / "collections" / "attention.yaml").write_text(
        "id: attention\ntitle: Attention\ndescription: Study model internals.\n"
        "items: []\nlessons:\n  - id: scaling\n    title: Attention Scaling\n"
        "    question: Why scale?\n    objective: Predict the variance.\n",
        encoding="utf-8",
    )
    args = ["--root", str(tmp_path), "learn"]
    assert main([*args, "next", "ml", "--json"]) == 0
    [school] = json.loads(capsys.readouterr().out)
    assert school["next"]["next_action"] == "Predict the variance."
    assert school["next"]["question"] == "Why scale?"
    assert main([*args, "next", "ml"]) == 0
    assert "ML: ML102 · Attention Scaling\n  Why scale?\n" in capsys.readouterr().out

    manifest = tmp_path / "collections" / "attention.yaml"
    valid = manifest.read_text(encoding="utf-8")
    manifest.write_text(valid.replace("id: scaling", "id: Bad-Lesson"), encoding="utf-8")
    assert main([
        *args, "log", "attention/Bad-Lesson", "--outcome", "Test.", "--next", "Next.",
    ]) == 1
    assert "lowercase kebab-case" in capsys.readouterr().err
    assert not (tmp_path / "learning").exists()
    manifest.write_text(valid, encoding="utf-8")

    command = [
        *args, "log", "attention/scaling", "--outcome", "Private exercise response.",
        "--next", "Measure the variance.", "--minutes", "20", "--id", "first",
    ]
    assert main(command) == 0
    assert "Next: Measure the variance." in capsys.readouterr().out
    assert main(command) == 0  # identical retries are not duplicate sessions
    capsys.readouterr()
    assert main([*args, "next", "ml", "--json"]) == 0
    result = capsys.readouterr().out
    assert "Private exercise response" not in result
    assert json.loads(result)[0]["next"]["next_action"] == "Measure the variance."
    assert not (tmp_path / "build").exists()

    [log] = (tmp_path / "learning" / "sessions").glob("*.jsonl")
    assert len(log.read_text(encoding="utf-8").splitlines()) == 1
    assert main([*command, "--assessment", "null"]) == 1
    assert "JSON object" in capsys.readouterr().err
    with log.open("a", encoding="utf-8") as handle:
        handle.write("not JSON\n")
    assert main(["--root", str(tmp_path), "check"]) == 1
    assert f"{log.name}:2" in capsys.readouterr().out
