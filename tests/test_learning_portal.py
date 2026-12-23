from pathlib import Path

from kb import presenter
from kb.guide import GUIDE_MARKUP
from kb.indexer import build_index
from kb.learning import load_sessions, project_learning, record_session
from kb.learning_site import render_learning_board
from kb.loader import load_repository
from kb.query import get_collection, search


def _write(root: Path, path: str, text: str) -> None:
    target = root / path
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(text, encoding="utf-8")


def test_named_paths_share_order_and_resume_across_portal_and_index(tmp_path):
    _write(tmp_path, "curriculum.yaml", """
schools:
  - id: ml
    title: Machine Intelligence
    purpose: Build a decoder.
    paths:
      - title: Train & serve
        outcome: Test generation.
        courses: [{id: train, code: ML101}, {id: serve, code: ML103}]
      - title: Adapt
        outcome: Compare policies.
        courses: [{id: tune, code: ML202}, {id: compare, code: ML204}]
      - title: Diagnose
        outcome: Check labels.
        courses: [{id: labels, code: ML100}]
""")
    for name in ("train", "serve", "tune", "compare", "labels"):
        _write(tmp_path, f"collections/{name}.yaml", f"""
id: {name}
title: Study {name}
description: Test {name}.
lessons:
  - id: example
    title: Example for {name}
    body: A {name} walkthrough.
    objective: Test the result.
items: []
""")
    repo = load_repository(tmp_path)

    def progress():
        sessions, diagnostics = load_sessions(repo)
        assert not diagnostics
        return project_learning(repo, sessions)

    def log(name, phase="done"):
        record_session(repo, f"{name}/example", phase=phase, outcome="Checked.", next_action=f"Continue {name}.")

    state = progress()
    assert state["schools"][0]["next"]["course_id"] == "train"
    assert state["queue"] == [f"{name}/example" for name in ("train", "serve", "tune", "compare", "labels")]
    listing = presenter._curriculum_index_qmd(repo, {}, {}, state)
    assert "Train &amp; serve" in listing and "Start: Example for train" in listing
    assert 'href="train/lesson-example.html"' in listing
    assert '<details class="kb-path-option" open>' not in listing
    navigation = presenter._path_navigation(repo)
    assert "1 of 2" in navigation["train"][0] and "Next: Study serve" in navigation["train"][1]
    assert "End of path" in navigation["serve"][1] and "tune" not in navigation["serve"][1]

    log("serve", "working")  # Enter mid-path; an elective should not reset this bookmark.
    log("tune")
    state = progress()
    assert state["schools"][0]["next"]["course_id"] == "compare"
    board = render_learning_board(state)
    assert board.index('data-lesson="compare/example"') < board.index('data-lesson="train/example"')
    listing = presenter._curriculum_index_qmd(repo, {}, {}, state)
    assert '<details class="kb-path-option" open>' in listing and "Resume: Example for compare" in listing
    log("compare")
    assert progress()["schools"][0]["next"]["next_action"] == "Continue serve."
    log("serve")
    assert progress()["schools"][0]["next"]["course_id"] == "train"
    log("train")
    assert progress()["schools"][0]["next"] is None  # No automatic diagnostic.

    build_index(tmp_path)
    course = get_collection(tmp_path, "compare")
    assert course["path"] == {
        "title": "Adapt", "outcome": "Compare policies.", "main": False,
        "position": 2, "courses": ["tune", "compare"],
    }
    assert course["lessons"][0]["body"] == "A compare walkthrough."
    assert len(search(tmp_path, "walkthrough")) == 5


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
    course = (staged / "curriculum/architecture/index.qmd").read_text(encoding="utf-8")
    lesson = (staged / "curriculum/architecture/lesson-scaling.qmd").read_text(encoding="utf-8")
    footer_files = (staged / "assets").glob("*.html")
    assert any(GUIDE_MARKUP in p.read_text(encoding="utf-8") for p in footer_files)
    assert "Continue learning" in home and "Why divide by √d?" in home
    assert "&lt;img src=x onerror=alert(1)&gt;" in home
    assert "<img src=x onerror=alert(1)>" not in home
    assert "board.html" in listing and 'href="architecture/lesson-scaling.html"' in board
    assert "curriculum/board.html" in home
    assert "Coverage" in course and "Understood" in lesson and "Understood" not in course
    for output in (home, listing, board, course, lesson):
        assert "PRIVATE_OUTCOME_MARKER" not in output
        assert "PRIVATE_ASSESSMENT_MARKER" not in output
