from __future__ import annotations

import json
import subprocess
from pathlib import Path

import pytest

from kb.cli import main
from kb.dump import DUMP_DIR


def _seed(root: Path, number: int, source: str | list[str]) -> Path:
    directory = root / DUMP_DIR
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / f"20260101T0000{number:02d}000000Z-{number:08x}.ipynb"
    path.write_text(json.dumps({"cells": [{"cell_type": "markdown", "source": source}]}))
    return path


def _kb(root: Path, *args: str) -> int:
    return main(["--root", str(root), "dump", *args])


def _reply(text: str, *, reason: str = "stop") -> str:
    events = [
        {"type": "step_start"},
        {"type": "text", "part": {"text": "I'll look for related notes first."}},
        {"type": "step_finish", "part": {"reason": "tool-calls"}},
        {"type": "step_start"},
        {"type": "text", "part": {"text": text}},
        {"type": "step_finish", "part": {"reason": reason}},
    ]
    return "\n".join(map(json.dumps, events))


def test_dump_captures_one_blank_cell_and_opens_vscode(tmp_path, monkeypatch, capsys):
    calls = []

    def run(argv, **kwargs):
        calls.append((argv, kwargs))
        return subprocess.CompletedProcess(argv, 0)

    monkeypatch.setattr("kb.dump.subprocess.run", run)
    assert _kb(tmp_path) == 0
    assert _kb(tmp_path) == 0
    notebooks = list((tmp_path / DUMP_DIR).glob("*.ipynb"))
    assert len(notebooks) == 2
    assert not (tmp_path / "notes").exists()
    output = capsys.readouterr().out
    for notebook in notebooks:
        data = json.loads(notebook.read_text())
        assert data["nbformat"] == 4
        assert data["cells"] == [
            {"cell_type": "markdown", "id": "dump", "metadata": {}, "source": []}
        ]
        assert (["code", "--reuse-window", str(notebook)], {"check": True}) in calls
        assert notebook.name in output


def test_missing_vscode_leaves_capture_on_disk(tmp_path, monkeypatch, capsys):
    def run(argv, **kwargs):
        raise FileNotFoundError(argv[0])

    monkeypatch.setattr("kb.dump.subprocess.run", run)
    assert _kb(tmp_path) == 0
    [path] = (tmp_path / DUMP_DIR).glob("*.ipynb")
    assert str(path) in capsys.readouterr().err


def test_dump_ls_shows_recent_ids_and_previews(tmp_path, capsys):
    assert _kb(tmp_path, "ls") == 0
    assert "No dumps yet" in capsys.readouterr().out
    _seed(tmp_path, 1, ["\n", "First thought\n", "Second line"])
    _seed(tmp_path, 2, "")
    _seed(tmp_path, 3, "placeholder").write_text("not json")
    assert _kb(tmp_path, "ls") == 0
    lines = capsys.readouterr().out.splitlines()
    assert lines == [
        "00000003  2026-01-01 00:00 UTC  (unreadable notebook)",
        "00000002  2026-01-01 00:00 UTC  (empty)",
        "00000001  2026-01-01 00:00 UTC  First thought",
    ]


@pytest.mark.parametrize("dump_id, expected", [(None, 2), ("00000001", 1)])
def test_dump_develop_selects_saved_dump_and_opens_proposal(
    tmp_path, monkeypatch, capsys, dump_id, expected
):
    notebooks = [_seed(tmp_path, n, source) for n, source in enumerate(["Old", "Latest", "  "], 1)]
    before = [path.read_bytes() for path in notebooks]
    note = tmp_path / "notes/math/svd.qmd"
    note.parent.mkdir(parents=True)
    note.write_text("Existing note")
    collection = tmp_path / "collections/math.yaml"
    collection.parent.mkdir()
    collection.write_text("Existing collection")
    proposal_text = "# Dump proposal\n\nAdd an example."
    calls = []

    def run(argv, **kwargs):
        calls.append(argv)
        if argv == ["opencode", "--version"]:
            return subprocess.CompletedProcess(argv, 0, stdout="opencode v2.4.3\n")
        if argv[0] == "opencode":
            selected = notebooks[expected - 1].relative_to(tmp_path).as_posix()
            assert argv[:-1] == [
                "opencode", "run", "--agent", "atlas-dump", "--model", "openai/gpt-6-luna#medium",
                "--format", "json", "--file", selected,
            ]
            assert selected in argv[-1]
            assert kwargs["cwd"] == tmp_path
            assert kwargs["stdin"] == subprocess.DEVNULL
            return subprocess.CompletedProcess(argv, 0, stdout=_reply(proposal_text))
        return subprocess.CompletedProcess(argv, 0)

    monkeypatch.setattr("kb.dump.subprocess.run", run)
    assert _kb(tmp_path, "develop", *([dump_id] if dump_id else [])) == 0
    [proposal] = (tmp_path / DUMP_DIR).glob("*-proposal-*.md")
    assert proposal.read_text() == proposal_text + "\n"
    assert calls[-1] == ["code", "--reuse-window", str(proposal)]
    assert [path.read_bytes() for path in notebooks] == before
    assert note.read_text() == "Existing note"
    assert collection.read_text() == "Existing collection"
    assert f"Developing {expected:08x}" in capsys.readouterr().out


def test_dump_develop_does_not_launch_agent_for_empty_or_missing_dump(tmp_path, monkeypatch, capsys):
    def run(*args, **kwargs):
        pytest.fail("should not launch OpenCode")

    monkeypatch.setattr("kb.dump.subprocess.run", run)
    _seed(tmp_path, 1, ["\n", " \t"])
    assert _kb(tmp_path, "develop") == 1
    assert "No non-empty saved dumps" in capsys.readouterr().err
    assert _kb(tmp_path, "develop", "00000001") == 1
    assert "is empty" in capsys.readouterr().err
    assert _kb(tmp_path, "develop", "deadbeef") == 1
    assert "kb dump ls" in capsys.readouterr().err


def test_dump_develop_does_not_send_an_older_dump_if_latest_is_unreadable(tmp_path, monkeypatch, capsys):
    _seed(tmp_path, 1, "Older thought")
    _seed(tmp_path, 2, "placeholder").write_text("not json")

    def run(*args, **kwargs):
        pytest.fail("should not launch OpenCode")

    monkeypatch.setattr("kb.dump.subprocess.run", run)
    assert _kb(tmp_path, "develop") == 1
    assert "Could not open dump 00000002" in capsys.readouterr().err


@pytest.mark.parametrize(
    "status, output",
    [
        (1, _reply("# Dump proposal\n\nAdd an example.")),
        (0, _reply("not a proposal")),
        (0, _reply("# Dump proposal\n\nAdd an example.", reason="length")),
    ],
)
def test_failed_development_does_not_save_partial_proposal(tmp_path, monkeypatch, capsys, status, output):
    notebook = _seed(tmp_path, 1, "A thought")

    def run(argv, **kwargs):
        assert argv[0] == "opencode"
        if argv == ["opencode", "--version"]:
            return subprocess.CompletedProcess(argv, 0, stdout="2.4.3\n")
        return subprocess.CompletedProcess(argv, status, stdout=output)

    monkeypatch.setattr("kb.dump.subprocess.run", run)
    assert _kb(tmp_path, "develop") == 1
    assert list((tmp_path / DUMP_DIR).iterdir()) == [notebook]
    assert "original notebook is unchanged" in capsys.readouterr().err


def test_dump_develop_refuses_opencode_without_v2_permissions(tmp_path, monkeypatch, capsys):
    _seed(tmp_path, 1, "A thought")

    def run(argv, **kwargs):
        assert argv == ["opencode", "--version"]
        return subprocess.CompletedProcess(argv, 0, stdout="1.4.3\n")

    monkeypatch.setattr("kb.dump.subprocess.run", run)
    assert _kb(tmp_path, "develop") == 1
    assert "requires OpenCode V2" in capsys.readouterr().err
