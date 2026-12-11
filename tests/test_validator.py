from pathlib import Path

from kb.loader import load_repository
from kb.validator import validate_repository


def _write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def _make_valid_repo(tmp_path: Path) -> Path:
    _write(
        tmp_path / "references.bib",
        "@book{strang2016linear,\n  title={Introduction to Linear Algebra},\n  year={2016}\n}\n",
    )
    _write(
        tmp_path / "notes/math/a.qmd",
        "---\nid: alpha\ntitle: Alpha\nreferences: [strang2016linear]\n---\n"
        "Links to [[beta]] and cites [@strang2016linear].\n",
    )
    _write(
        tmp_path / "notes/math/b.qmd",
        "---\nid: beta\ntitle: Beta\nprerequisites: [alpha]\n---\n"
        "See [[project:demo-proj]].\n",
    )
    _write(
        tmp_path / "collections/intro.yaml",
        "id: intro\ntitle: Intro\ndescription: Sequence\nitems:\n"
        "  - ref: note:alpha\n  - ref: note:beta\n  - ref: project:demo-proj\n",
    )
    _write(
        tmp_path / "projects/demo-proj/project.yaml",
        "id: demo-proj\ntitle: Demo\nsummary: Demo project\nnotes: [alpha]\n"
        "stages:\n"
        "  prep:\n"
        "    cmd: ['python', '-c', 'pass']\n"
        "  run:\n"
        "    depends_on: [prep]\n"
        "    cmd: ['python', '-c', 'pass']\n"
        "presentation:\n"
        "  entry: report.qmd\n"
        "  requires_stages: [run]\n",
    )
    _write(tmp_path / "projects/demo-proj/report.qmd", "# Demo\n")
    return tmp_path


def test_valid_repository_passes_with_no_diagnostics(tmp_path: Path) -> None:
    repo = load_repository(_make_valid_repo(tmp_path))
    assert validate_repository(repo) == []


def test_detects_duplicated_collection_ownership_in_note(tmp_path: Path) -> None:
    root = _make_valid_repo(tmp_path)
    _write(
        root / "notes/math/c.qmd",
        "---\nid: gamma\ntitle: Gamma\ncollections: [intro]\ntopic: math\n---\nBody.\n",
    )
    diags = validate_repository(load_repository(root))
    dup_errs = [d for d in diags if d.code == "duplicated-ownership" and d.level == "error"]
    assert len(dup_errs) == 2


def test_enforces_strict_one_level_note_folder_depth(tmp_path: Path) -> None:
    root = _make_valid_repo(tmp_path)
    _write(
        root / "notes/root-level.qmd",
        "---\nid: root-level\ntitle: Root\n---\n",
    )
    _write(
        root / "notes/math/deep/nested.qmd",
        "---\nid: nested\ntitle: Nested\n---\n",
    )
    diags = validate_repository(load_repository(root))
    path_errors = {d.path for d in diags if d.code == "invalid-note-path"}
    assert path_errors == {"notes/root-level.qmd", "notes/math/deep/nested.qmd"}


def test_detects_duplicate_ids_and_broken_links(tmp_path: Path) -> None:
    root = _make_valid_repo(tmp_path)
    _write(
        root / "notes/math/dup.qmd",
        "---\nid: alpha\ntitle: Dup\nrelated: [missing-note]\n---\n"
        "Broken [[nonexistent]] and [@missing2026].\n",
    )
    codes = {d.code for d in validate_repository(load_repository(root))}
    assert {"duplicate-id", "broken-link", "broken-wikilink", "missing-reference"} <= codes


def test_detects_prerequisite_cycle(tmp_path: Path) -> None:
    root = _make_valid_repo(tmp_path)
    _write(
        root / "notes/math/a.qmd",
        "---\nid: alpha\ntitle: Alpha\nprerequisites: [beta]\n---\n",
    )
    diags = validate_repository(load_repository(root))
    assert any(d.code == "prerequisite-cycle" for d in diags)


def test_detects_project_stage_cycle_and_missing_report(tmp_path: Path) -> None:
    root = _make_valid_repo(tmp_path)
    (root / "projects/demo-proj/report.qmd").unlink()
    _write(
        root / "projects/demo-proj/project.yaml",
        "id: wrong-id\ntitle: Demo\nsummary: Demo\n"
        "stages:\n"
        "  a:\n"
        "    depends_on: [b]\n"
        "    cmd: ['python', '-c', 'pass']\n"
        "  b:\n"
        "    depends_on: [a]\n"
        "    cmd: ['python', '-c', 'pass']\n"
        "presentation:\n"
        "  entry: report.qmd\n"
        "  requires_stages: [unknown-stage]\n",
    )
    codes = {d.code for d in validate_repository(load_repository(root))}
    assert {
        "project-folder-mismatch",
        "stage-cycle",
        "unknown-presentation-stage",
        "missing-presentation-entry",
    } <= codes


def test_validates_site_yaml_home_references_and_warnings(tmp_path: Path) -> None:
    root = _make_valid_repo(tmp_path)
    _write(
        root / "site.yaml",
        "home:\n  projects: [demo-proj]\n  collections: [intro]\n",
    )
    assert validate_repository(load_repository(root)) == []

    _write(
        root / "projects/paused-proj/project.yaml",
        "id: paused-proj\ntitle: Paused\nsummary: Paused\nstatus: paused\n",
    )
    _write(
        root / "site.yaml",
        "home:\n"
        "  projects: [demo-proj, demo-proj, paused-proj, ghost-proj]\n"
        "  collections: [intro, intro, ghost-col]\n",
    )
    diags = validate_repository(load_repository(root))
    codes = {(d.level, d.code) for d in diags}
    assert ("error", "broken-site-ref") in codes
    assert ("warning", "duplicate-site-entry") in codes
    assert ("warning", "unpresentable-featured-project") in codes
    assert ("warning", "inactive-featured-project") in codes


def test_validates_collection_overview_wikilinks_and_citations(tmp_path: Path) -> None:
    root = _make_valid_repo(tmp_path)
    _write(
        root / "collections/intro.yaml",
        "id: intro\n"
        "title: Intro\n"
        "description: Short summary.\n"
        "overview: |\n"
        "  Valid link [[alpha]] and broken [[ghost-note]] plus [@missing2026].\n"
        "items:\n"
        "  - ref: note:alpha\n",
    )
    codes = {d.code for d in validate_repository(load_repository(root))}
    assert "broken-wikilink" in codes
    assert "missing-reference" in codes


def test_validates_collection_importance_range_and_type(tmp_path: Path) -> None:
    root = _make_valid_repo(tmp_path)
    for valid in (1, 6):
        _write(
            root / "collections/intro.yaml",
            f"id: intro\ntitle: Intro\ndescription: Seq\nimportance: {valid}\nitems:\n  - ref: note:alpha\n",
        )
        assert validate_repository(load_repository(root)) == []

    for bad_num in (0, 7):
        _write(
            root / "collections/intro.yaml",
            f"id: intro\ntitle: Intro\ndescription: Seq\nimportance: {bad_num}\nitems:\n  - ref: note:alpha\n",
        )
        codes = {d.code for d in validate_repository(load_repository(root))}
        assert "invalid-importance" in codes

    for bad_val in ("high", "true", "3.5"):
        _write(
            root / "collections/intro.yaml",
            f"id: intro\ntitle: Intro\ndescription: Seq\nimportance: {bad_val}\nitems:\n  - ref: note:alpha\n",
        )
        codes = {d.code for d in validate_repository(load_repository(root))}
        assert "invalid-field-type" in codes
