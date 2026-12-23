import json
from pathlib import Path

from kb import presenter
from kb.cli import main


def _write(root: Path, path: str, text: str) -> None:
    target = root / path
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(text, encoding="utf-8")


def test_guided_scaffold_resumes_without_curriculum_or_index(tmp_path, capsys):
    root_args = ["--root", str(tmp_path)]
    assert main([*root_args, "new", "project", "ts-lab", "--roadmap", "--language", "TypeScript"]) == 0
    assert not (tmp_path / "projects/ts-lab/src").exists()
    assert main([*root_args, "check", "--strict"]) == 0
    assert main([*root_args, "test", "--all"]) == 0
    capsys.readouterr()

    next_cmd = [*root_args, "learn", "next", "--project", "ts-lab", "--json"]
    assert main(next_cmd) == 0
    result = json.loads(capsys.readouterr().out)
    assert result["target"] == "project:ts-lab/architecture"
    assert result["done"] == 0
    assert main([
        *root_args, "learn", "log", result["target"], "--outcome", "PRIVATE_ANSWER",
        "--next", "Trace a second request.",
    ]) == 0
    capsys.readouterr()
    assert main(next_cmd) == 0
    output = capsys.readouterr().out
    assert json.loads(output)["next_action"] == "Trace a second request."
    assert "PRIVATE_ANSWER" not in output
    assert not (tmp_path / "build").exists()

    assert main([*root_args, "index"]) == 0
    capsys.readouterr()
    assert main([*root_args, "search", "boundaries", "--kind", "project", "--json"]) == 0
    assert "ts-lab" in capsys.readouterr().out


def test_guided_project_stages_one_way_lesson_link_and_public_progress(tmp_path, monkeypatch):
    root_args = ["--root", str(tmp_path)]
    assert main([*root_args, "new", "project", "ts-lab", "--roadmap"]) == 0
    _write(tmp_path, "curriculum.yaml", """
schools:
  - id: systems
    title: Computer Systems
    purpose: Trace operations.
    courses: [{id: architecture, code: SYS101}]
""")
    _write(tmp_path, "collections/architecture.yaml", """
id: architecture
title: Architecture
description: Learn to read systems.
items: []
lessons:
  - id: tracing
    title: Trace one request
    objective: Sketch the components.
""")
    roadmap = tmp_path / "projects/ts-lab/roadmap.yaml"
    roadmap.write_text(
        roadmap.read_text(encoding="utf-8") + "    lesson: architecture/tracing\n"
        "  - id: baseline\n"
        "    title: Review the baseline\n"
        "    mode: study\n"
        "    objective: Verify the starting configuration.\n"
        "repositories:\n"
        "  - title: Reference implementation\n"
        "    url: https://github.com/example/repo\n"
        f"    commit: {'a' * 40}\n"
        "videos:\n"
        "  - title: Reference video\n"
        "    url: https://www.youtube.com/watch?v=example\n",
        encoding="utf-8",
    )
    _write(tmp_path, "projects/ts-lab/milestones/baseline.md", "Inspect the configuration.\n")
    assert main([
        *root_args, "learn", "log", "project:ts-lab/architecture",
        "--outcome", "PRIVATE_OUTCOME_MARKER", "--next", "<img src=x onerror=alert(1)>",
    ]) == 0
    assert main([
        *root_args, "learn", "log", "project:ts-lab/baseline",
        "--outcome", "The starting configuration matches.", "--next", "Use the baseline.", "--phase", "done",
    ]) == 0

    def fake_quarto(stage_dir, target=None, **_kwargs):
        output = "site/index.html" if target is None else f"site/{Path(target).with_suffix('.html')}"
        _write(stage_dir.parent, output, "<html></html>")

    monkeypatch.setattr(presenter, "_invoke_quarto", fake_quarto)
    _write(tmp_path, ".atlas/youtube-transcripts/private.txt", "PRIVATE_TRANSCRIPT_MARKER")
    _write(tmp_path, ".gitignore", "/projects/ts-lab/assets/private.txt\n")
    assets = tmp_path / "projects/ts-lab/assets"
    assets.mkdir()
    (assets / "caption.txt").symlink_to(tmp_path / ".atlas/youtube-transcripts/private.txt")
    _write(tmp_path, "projects/ts-lab/assets/diagram.txt", "Public asset.")
    _write(tmp_path, "projects/ts-lab/assets/private.txt", "PRIVATE_ASSET_MARKER")
    _write(tmp_path, "projects/ts-lab/milestones/.gitignore", "/draft.md\n")
    _write(tmp_path, "projects/ts-lab/milestones/draft.md", "PRIVATE_HANDOUT_MARKER")
    result = presenter.render_project_showcase(tmp_path, "ts-lab", quiet=True)
    assert result.rendered_projects == ["ts-lab"]
    assert (tmp_path / "build/site/curriculum/architecture/index.html").is_file()
    assert (tmp_path / "build/site/curriculum/architecture/lesson-tracing.html").is_file()

    result = presenter.render_all_showcases(tmp_path, quiet=True)
    assert result.rendered_projects == ["ts-lab"]
    staged = tmp_path / "build/quarto-stage"
    project = (staged / "projects/ts-lab/index.qmd").read_text(encoding="utf-8")
    course = (staged / "curriculum/architecture/index.qmd").read_text(encoding="utf-8")
    assert "(#milestone-architecture)" in project
    assert 'id="milestone-architecture"' in project and 'id="milestone-baseline"' in project
    assert "page-layout: full" in project
    assert all(f'scope="col">{label}</th>' in project for label in ("Milestone", "Task", "Resources", "Status"))
    assert '<td class="kb-roadmap-status">Underway</td>' in project
    assert "1 of 2 milestones complete" in project
    assert 'src="../../assets/eo-circle-green-checkmark.svg"' in project and 'alt="Complete"' in project
    assert "Inspect the configuration." in project
    assert "The starting configuration matches." not in project
    assert "../../curriculum/architecture/lesson-tracing.html" in project
    assert "ts-lab" not in course
    assert "https://github.com/example/repo" in project and "a" * 40 in project
    assert "&lt;img src=x onerror=alert(1)&gt;" in project
    assert "<img src=x onerror=alert(1)>" not in project
    assert "PRIVATE_OUTCOME_MARKER" not in project
    assert not (staged / "projects/ts-lab/assets/caption.txt").exists()
    assert not (staged / "projects/ts-lab/assets/private.txt").exists()
    assert (staged / "projects/ts-lab/assets/diagram.txt").is_file()
    source = (tmp_path / "build/site/projects/ts-lab/source.html").read_text(encoding="utf-8")
    assert "PRIVATE_TRANSCRIPT_MARKER" not in source
    assert "PRIVATE_ASSET_MARKER" not in source
    assert "PRIVATE_HANDOUT_MARKER" not in source

    manifest = tmp_path / "projects/ts-lab/project.yaml"
    manifest.write_text(
        manifest.read_text(encoding="utf-8").replace(
            "  entry: report.qmd", "  entry: report.qmd\n  requires_stages: [run]",
        ) + "stages:\n  run:\n    cmd: [false-command]\n    outputs: [outputs/results.json]\n",
        encoding="utf-8",
    )
    result = presenter.render_project_showcase(tmp_path, "ts-lab", quiet=True)
    assert result.placeholder_projects == ["ts-lab"]
    placeholder = (staged / "projects/ts-lab/index.qmd").read_text(encoding="utf-8")
    assert "Computation Outputs Not Yet Generated" in placeholder
    assert 'id="milestone-architecture"' in placeholder
    assert "page-layout: full" in placeholder
    assert "Saved next action" in placeholder
    assert not (staged / "projects/ts-lab/assets/caption.txt").exists()
