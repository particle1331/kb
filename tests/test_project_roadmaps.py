import subprocess
import sys
from pathlib import Path

import pytest
import yaml

from kb.loader import load_repository
from kb.runner import RunnerError, run_project_tests
from kb.schemas import ProjectRepository, ProjectVideo
from kb.validator import validate_repository


def _write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def _yaml(path: Path, data: dict) -> None:
    _write(path, yaml.safe_dump(data))


def _project(root: Path, project_id: str = "demo", **extra: object) -> Path:
    project_dir = root / "projects" / project_id
    _yaml(project_dir / "project.yaml", {
        "id": project_id, "title": "Demo project", "summary": "Study an implementation.", **extra,
    })
    return project_dir


def _milestone(id_: str, **extra: object) -> dict:
    return {"id": id_, "title": "Check the design", "mode": "study", "objective": "Explain it.", **extra}


def _course(root: Path, *, outline: bool = False) -> None:
    _yaml(root / "collections" / "systems.yaml", {
        "id": "systems", "title": "Systems", "description": "Study computing systems.",
        "items": [], "lessons": [{"id": "intro", "title": "Introduction", "objective": "Discover."}],
    })
    entry = {"id": "systems", "code": "SYS101"}
    if outline:
        entry.update(title="Future course", question="What can we learn?")
    _yaml(root / "curriculum.yaml", {"schools": [{
        "id": "computing", "title": "Computing", "purpose": "Understand systems.", "courses": [entry],
    }]})


def test_loads_ordered_roadmap_and_resolves_authored_lesson(tmp_path: Path) -> None:
    project_dir = _project(tmp_path, language=" C++ ", test=False)
    _course(tmp_path)
    commit = "0123456789abcdef0123456789abcdef01234567"
    _yaml(project_dir / "roadmap.yaml", {
        "repositories": [{"title": "Upstream", "url": "https://example.org/upstream", "commit": commit}],
        "videos": [{"title": "Tour", "url": "https://example.org/watch?v=123&t=5s"}],
        "milestones": [
            _milestone("read", lesson="systems/intro"),
            _milestone("build", mode="reconstruct", depends_on=["read"]),
            _milestone("analyze", mode="extend", depends_on=["read", "build"]),
        ],
    })
    for milestone in ("read", "build", "analyze"):
        _write(project_dir / f"milestones/{milestone}.md", f"# {milestone}\n\nStudy [[collection:systems]].\n")

    repo = load_repository(tmp_path)
    assert validate_repository(repo) == []
    [project] = repo.projects
    assert project.language == "C++"
    assert project.test_cmd is None
    assert project.roadmap is not None
    assert project.roadmap.repositories == (ProjectRepository("Upstream", "https://example.org/upstream", commit),)
    assert project.roadmap.videos == (ProjectVideo("Tour", "https://example.org/watch?v=123&t=5s"),)
    read, build, analyze = project.roadmap.milestones
    assert (read.id, build.id, analyze.id) == ("read", "build", "analyze")
    assert read.lesson == "systems/intro"
    assert analyze.depends_on == ("read", "build")
    assert build.file_path == "projects/demo/milestones/build.md"
    assert build.body == "# build\n\nStudy [[collection:systems]].\n"


def test_rejects_invalid_roadmap_shapes_values_and_escaping_id(tmp_path: Path) -> None:
    project_dir = _project(tmp_path, language=" ")
    _yaml(project_dir / "roadmap.yaml", {
        "repositories": [
            {"title": "Upstream", "url": "https://example.org/upstream", "commit": "ABCDEF" * 7},
            "not a mapping",
        ],
        "videos": "not a list",
        "milestones": [
            _milestone("../secret"),
            _milestone("read", mode="invalid", objective="  ", depends_on=[" "], lesson=None),
        ],
    })
    _write(project_dir / "secret.md", "Not a milestone body.\n")
    _write(project_dir / "milestones/read.md", "Study.\n")
    repo = load_repository(tmp_path)
    diagnostics = validate_repository(repo)
    for fragment in (
        "40-character lowercase", "repositories[2]", "'videos' must be a list", "lowercase kebab-case",
        ".mode", ".objective", ".depends_on", ".lesson",
    ):
        assert any(d.code == "invalid-project-roadmap" and fragment in d.message for d in diagnostics)
    assert any(d.path == "projects/demo/project.yaml" and "language" in d.message for d in diagnostics)
    assert repo.projects[0].roadmap is not None and repo.projects[0].roadmap.milestones == ()


@pytest.mark.parametrize("url", [
    "javascript:alert(1)", "file:///private/handout", "http://example.org", "//example.org",
    "https:///watch", "https://user@example.org/watch", "https://example.org:word/watch",
    "https://example.org\\watch", "https://exam\tple.org/watch",
])
def test_disallows_unsafe_or_malformed_resource_urls(tmp_path: Path, url: str) -> None:
    project_dir = _project(tmp_path)
    _yaml(project_dir / "roadmap.yaml", {
        "videos": [{"title": "Tour", "url": url}], "milestones": [_milestone("read")],
    })
    _write(project_dir / "milestones/read.md", "Study.\n")
    repo = load_repository(tmp_path)
    [diag] = validate_repository(repo)
    assert diag.code == "invalid-project-roadmap" and "HTTPS" in diag.message
    assert repo.projects[0].roadmap is not None and repo.projects[0].roadmap.videos == ()


@pytest.mark.parametrize("roadmap", [{}, {"milestones": []}, {"milestones": None}])
def test_roadmap_requires_at_least_one_milestone(tmp_path: Path, roadmap: dict) -> None:
    project_dir = _project(tmp_path)
    _yaml(project_dir / "roadmap.yaml", roadmap)
    [diag] = validate_repository(load_repository(tmp_path))
    assert (diag.path, diag.code) == ("projects/demo/roadmap.yaml", "invalid-project-roadmap")
    assert "'milestones' must be a non-empty list" in diag.message


@pytest.mark.parametrize("file_name, code", [
    ("project.yaml", "invalid-yaml"), ("roadmap.yaml", "invalid-project-roadmap"),
])
@pytest.mark.parametrize("bad_text", [b"\xff", b'"\\uD800"', b'"\\U00110000"'])
def test_invalid_unicode_in_project_yaml_is_diagnosed(
    tmp_path: Path, file_name: str, code: str, bad_text: bytes,
) -> None:
    project_dir = _project(tmp_path)
    (project_dir / file_name).write_bytes(b"language: " + bad_text + b"\n")
    [diag] = validate_repository(load_repository(tmp_path))
    assert (diag.path, diag.code) == (f"projects/demo/{file_name}", code)


def test_requires_earlier_unique_milestones_and_full_authored_lesson_keys(tmp_path: Path) -> None:
    project_dir = _project(tmp_path)
    _course(tmp_path, outline=True)
    _yaml(project_dir / "roadmap.yaml", {"milestones": [
        _milestone("first", depends_on=["later", "first", "missing"], lesson="systems/intro"),
        _milestone("later", lesson="intro"),
        _milestone("first"),
    ]})
    for milestone in ("first", "later"):
        _write(project_dir / f"milestones/{milestone}.md", "Study.\n")

    errors = [
        d for d in validate_repository(load_repository(tmp_path))
        if d.code == "invalid-project-roadmap"
    ]
    assert all(d.path == "projects/demo/roadmap.yaml" for d in errors)
    assert len(errors) == 6
    assert sum("earlier milestones" in d.message for d in errors) == 3
    assert sum("authored curriculum lesson" in d.message for d in errors) == 2
    assert sum("Duplicate milestone" in d.message for d in errors) == 1


def test_requires_milestone_bodies_inside_project(tmp_path: Path) -> None:
    project_dir = _project(tmp_path)
    _yaml(project_dir / "roadmap.yaml", {"milestones": [
        _milestone(id_) for id_ in ("missing", "blank", "escape", "invalid-utf8", "alias", "valid")
    ]})
    _write(tmp_path / "outside-project.md", "Should not be read.\n")
    _write(project_dir / "milestones/blank.md", "\n   \n")
    _write(project_dir / "milestones/valid.md", "A source inside the project.\n")
    (project_dir / "milestones/escape.md").symlink_to(tmp_path / "outside-project.md")
    (project_dir / "milestones/invalid-utf8.md").write_bytes(b"\xff")
    (project_dir / "milestones/alias.md").symlink_to("valid.md")

    repo = load_repository(tmp_path)
    diagnostics = validate_repository(repo)
    assert {d.path for d in diagnostics} == {
        f"projects/demo/milestones/{id_}.md" for id_ in ("missing", "blank", "escape", "invalid-utf8", "alias")
    }
    assert all(d.code == "invalid-project-roadmap" for d in diagnostics)
    assert sum("must not use symlinks" in d.message for d in diagnostics) == 2
    assert repo.projects[0].roadmap is not None
    [milestone] = repo.projects[0].roadmap.milestones
    assert milestone.file_path == "projects/demo/milestones/valid.md"
    assert milestone.body == "A source inside the project.\n"


def test_rejects_escaping_milestone_directory_and_roadmap_symlinks(tmp_path: Path) -> None:
    project_dir = _project(tmp_path)
    _yaml(project_dir / "roadmap.yaml", {"milestones": [_milestone("read")]})
    _write(tmp_path / "handouts/read.md", "Should not be read.\n")
    (project_dir / "milestones").symlink_to(tmp_path / "handouts", target_is_directory=True)
    [diag] = validate_repository(load_repository(tmp_path))
    assert diag.path == "projects/demo/milestones/read.md" and "symlinks" in diag.message

    roadmap_file = project_dir / "roadmap.yaml"
    roadmap_file.rename(tmp_path / "outside-project.yaml")
    roadmap_file.symlink_to(tmp_path / "outside-project.yaml")
    [diag] = validate_repository(load_repository(tmp_path))
    assert diag.path == "projects/demo/roadmap.yaml" and "symlinks" in diag.message


def test_rejects_symlinked_project_directory(tmp_path: Path) -> None:
    project_dir = _project(tmp_path, "linked")
    target = tmp_path / "linked"
    project_dir.rename(target)
    project_dir.symlink_to(target, target_is_directory=True)
    repo = load_repository(tmp_path)
    [diag] = validate_repository(repo)
    assert not repo.projects
    assert (diag.path, diag.code) == ("projects/linked/project.yaml", "invalid-project-path")


def test_ignored_sources_are_rejected_before_loading_private_bytes(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    subprocess.run(["git", "init", "-q", str(tmp_path)], check=True)
    project_dir = _project(tmp_path)
    _write(tmp_path / ".gitignore", "projects/*/data/raw/\n")
    _write(project_dir / "milestones/.gitignore", "/hidden.md\n")
    _yaml(project_dir / "roadmap.yaml", {"milestones": [
        _milestone("trace"), _milestone("hidden"), _milestone("public"),
    ]})
    private_file = project_dir / "data/raw/private.md"
    hidden_handout = project_dir / "milestones/hidden.md"
    _write(private_file, "Private source.\n")
    _write(hidden_handout, "Private handout.\n")
    _write(project_dir / "milestones/public.md", "Public handout.\n")
    (project_dir / "milestones/trace.md").symlink_to("../data/raw/private.md")
    subprocess.run(["git", "check-ignore", "-q", str(hidden_handout)], cwd=tmp_path, check=True)

    read_text = Path.read_text

    def guard(path: Path, *args: object, **kwargs: object) -> str:
        assert path.resolve() not in {private_file, hidden_handout}, f"Unexpected private read: {path}"
        return read_text(path, *args, **kwargs)

    monkeypatch.setattr(Path, "read_text", guard)
    repo = load_repository(tmp_path)
    assert {(d.path, d.code) for d in validate_repository(repo)} == {
        (f"projects/demo/milestones/{id_}.md", "invalid-project-roadmap") for id_ in ("trace", "hidden")
    }
    assert repo.projects[0].roadmap is not None
    [milestone] = repo.projects[0].roadmap.milestones
    assert milestone.id == "public"


def test_validates_milestone_and_report_prose_with_source_paths(tmp_path: Path) -> None:
    project_dir = _project(tmp_path, presentation={"entry": "report.qmd"})
    _yaml(project_dir / "roadmap.yaml", {
        "milestones": [_milestone("read", objective="Compare [[ghost-objective]] and [@missing-objective].")],
    })
    _write(tmp_path / "references.bib", "@misc{known, title={A reference}}\n")
    _write(
        project_dir / "milestones/read.md",
        "See [[project:demo]] and [@known]. Broken [[ghost]] and [@missing].\n"
        "Ignore `[[quoted]]` and `[@quoted]`.\n",
    )
    _write(
        project_dir / "report.qmd",
        '---\ntitle: "[[ignored-frontmatter]]"\n---\n\nSee [[ghost]] and [@missing].\n',
    )

    diagnostics = validate_repository(load_repository(tmp_path))
    assert {(d.path, d.code) for d in diagnostics} == {
        ("projects/demo/roadmap.yaml", "invalid-project-roadmap"),
        ("projects/demo/milestones/read.md", "invalid-project-roadmap"),
        ("projects/demo/report.qmd", "broken-wikilink"),
        ("projects/demo/report.qmd", "missing-reference"),
    }
    assert len(diagnostics) == 6
    assert sum("Milestone 'read' objective:" in d.message for d in diagnostics) == 2


def test_test_opt_out_preserves_default_and_passes_through_other_argv(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str],
) -> None:
    _project(tmp_path, "docs", test=False)
    _project(tmp_path, "legacy")
    _project(tmp_path, "npm-demo", language="TypeScript", test={"cmd": ["npm", "test", "--", "--run"]})
    _project(tmp_path, "cmake-demo", language="C++", test={"cmd": ["cmake", "--build", "build"]})
    calls = {}

    def capture(argv: list[str], **kwargs: object) -> subprocess.CompletedProcess:
        calls[kwargs["cwd"]] = argv
        return subprocess.CompletedProcess(argv, 0, stdout="", stderr="")

    monkeypatch.setattr("kb.runner.subprocess.run", capture)
    projects = {p.id: p for p in load_repository(tmp_path).projects}
    assert projects["legacy"].test_cmd == ("pytest",)
    assert projects["legacy"].roadmap is projects["legacy"].language is None
    assert projects["docs"].test_cmd is None
    with pytest.raises(RunnerError, match="tests disabled \\(test: false"):
        run_project_tests(tmp_path, "docs")
    results = run_project_tests(tmp_path, run_all=True)
    assert "docs" in capsys.readouterr().out
    assert [r.project_id for r in results if r.passed] == ["cmake-demo", "legacy", "npm-demo"]
    assert calls == {
        tmp_path / "projects/cmake-demo": ["cmake", "--build", "build"],
        tmp_path / "projects/legacy": [sys.executable, "-m", "pytest"],
        tmp_path / "projects/npm-demo": ["npm", "test", "--", "--run"],
    }
