from pathlib import Path

import yaml

from kb.loader import load_repository
from kb.presenter import render_all_showcases, render_project_showcase, resolve_imported_note_links
from kb.site_home import build_home_qmd


def write(path, body):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(body, encoding="utf-8")


def project(root, pid, featured, *, presentation=False):
    data = {"id": pid, "title": pid, "summary": "Summary", "featured": featured, "test": False}
    if presentation:
        data["presentation"] = {"entry": "report.qmd"}
        write(root / "projects" / pid / "report.qmd", "---\ntitle: Report\n---\nReport.")
    write(root / "projects" / pid / "project.yaml", yaml.safe_dump(data))
    write(root / "projects" / pid / "README.md", "# Source")


def test_featured_filters_portfolio_but_hidden_source_is_generated(tmp_path, monkeypatch):
    project(tmp_path, "portfolio", True, presentation=True)
    project(tmp_path, "hidden-demo", False, presentation=True)
    project(tmp_path, "source-only", False)
    repo = load_repository(tmp_path)
    home = build_home_qmd(repo, {})
    assert "projects/portfolio/index.html" in home
    assert "projects/hidden-demo/index.html" not in home
    assert "projects/source-only/index.html" not in home

    def fake_render(stage, **kwargs):
        write(stage.parent / "site" / "index.html", "Home")

    monkeypatch.setattr("kb.presenter._invoke_quarto", fake_render)
    render_all_showcases(tmp_path)
    entries = yaml.safe_load((tmp_path / "build/quarto-stage/projects/projects.yaml").read_text())
    assert [entry["path"] for entry in entries] == ["portfolio/index.html"]
    for pid in ("portfolio", "hidden-demo", "source-only"):
        assert (tmp_path / "build/site/projects" / pid / "source.html").is_file()
    result = render_project_showcase(tmp_path, "source-only")
    assert result.output_html == "build/site/projects/source-only/source.html"


def test_imported_links_relocated_without_mutating_notes(tmp_path):
    source = "---\nid: first\ntitle: First\nsource_path: folder/week01.md\n---\n[Guide](../README.md)\n"
    write(tmp_path / "notes/folder/first.qmd", source)
    write(tmp_path / "notes/program/guide.qmd", "---\nid: guide\ntitle: Guide\nsource_path: README.md\n---\nOriginal.")
    repo = load_repository(tmp_path)
    note = next(n for n in repo.notes if n.id == "first")
    assert "[Guide](../guide/index.html)" in resolve_imported_note_links(note.body, note, repo, tmp_path)
    assert (tmp_path / "notes/folder/first.qmd").read_text() == source


def test_featured_requires_boolean(tmp_path):
    project(tmp_path, "bad", "false")
    assert any(d.code == "invalid-field-type" and "featured" in d.message for d in load_repository(tmp_path).diagnostics)
