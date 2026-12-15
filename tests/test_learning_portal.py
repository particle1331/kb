from pathlib import Path

from kb import presenter
from kb.guide import GUIDE_MARKUP
from kb.learning import record_session
from kb.loader import load_repository


def _write(root: Path, path: str, text: str) -> None:
    target = root / path
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(text, encoding="utf-8")


def test_build_stages_progress_and_help_from_one_private_log(tmp_path, monkeypatch):
    _write(tmp_path, "curriculum.yaml", """
schools:
  - id: ml
    title: Machine Intelligence
    purpose: Understand models.
    courses: [{id: architecture, code: ML102}]
""")
    _write(tmp_path, "collections/architecture.yaml", """
id: architecture
title: Transformer Architecture
description: Learn attention.
items: []
lessons:
  - id: scaling
    title: Why divide by √d?
    objective: Predict logit variance.
""")
    record_session(
        load_repository(tmp_path), "architecture/scaling", phase="review",
        outcome="PRIVATE_OUTCOME_MARKER", next_action="<img src=x onerror=alert(1)>",
        assessment={
            "result": "met", "assistance": "independent",
            "level": "understood", "evidence": "PRIVATE_ASSESSMENT_MARKER",
        },
    )

    def fake_quarto(stage_dir, **_kwargs):
        _write(stage_dir.parent, "site/index.html", "<html></html>")

    monkeypatch.setattr(presenter, "_invoke_quarto", fake_quarto)
    presenter.render_all_showcases(tmp_path, quiet=True)
    staged = tmp_path / "build/quarto-stage"
    home = (staged / "index.qmd").read_text(encoding="utf-8")
    listing = (staged / "curriculum/index.qmd").read_text(encoding="utf-8")
    board = (staged / "curriculum/board.qmd").read_text(encoding="utf-8")
    course = (staged / "collections/architecture/index.qmd").read_text(encoding="utf-8")
    footer_files = (staged / "assets").glob("*.html")
    assert any(GUIDE_MARKUP in p.read_text(encoding="utf-8") for p in footer_files)
    assert "Continue learning" in home and "Why divide by √d?" in home
    assert "&lt;img src=x onerror=alert(1)&gt;" in home
    assert "<img src=x onerror=alert(1)>" not in home
    assert "board.html" in listing and "../collections/architecture/index.html#lesson-scaling" in board
    assert "curriculum/board.html" in home
    assert "Coverage" in course and "Understood" in course
    for output in (home, listing, board, course):
        assert "PRIVATE_OUTCOME_MARKER" not in output
        assert "PRIVATE_ASSESSMENT_MARKER" not in output
