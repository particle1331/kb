from pathlib import Path

import yaml

from kb.loader import load_repository
from kb.validator import validate_repository


def _write(path: Path, payload: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(yaml.safe_dump(payload), encoding="utf-8")


def _course() -> dict:
    return {
        "id": "first-course", "title": "First course", "description": "A proper study path.",
        "start": "exercise", "importance": 4,
        "lessons": [
            {"id": "intro", "title": "What are the assumptions?", "objective": "State them."},
            {"id": "exercise", "title": "Can you apply them?", "objective": "Check.",
             "minutes": 20},
        ],
        "items": [{"ref": "note:reading", "lesson": "exercise"}, "note:further-reading"],
    }


def _school(courses: list[dict], **extra: object) -> dict:
    return {
        "id": "machine-intelligence", "title": "Machine Intelligence", "purpose": "Study models.",
        "courses": courses, **extra,
    }


def _content(root: Path) -> None:
    notes = root / "notes" / "ml"
    notes.mkdir(parents=True)
    for id_ in ("reading", "further-reading"):
        (notes / f"{id_}.qmd").write_text(f"---\nid: {id_}\ntitle: Reading\n---\n", encoding="utf-8")
    _write(root / "collections" / "first-course.yaml", _course())


def test_curriculum_preserves_order_and_optional_material(tmp_path: Path) -> None:
    _content(tmp_path)
    _write(tmp_path / "curriculum.yaml", {"schools": [
        _school([
            {"id": "planned", "code": "ML101", "title": "Planned", "question": "What next?"},
            {"id": "first-course", "code": "ML102"},
        ], start="first-course"),
        _school([], id="systems", title="Systems"),
    ]})
    repo = load_repository(tmp_path)
    assert validate_repository(repo) == []
    assert repo.curriculum is not None
    school, empty = repo.curriculum.schools
    assert empty.courses == ()
    assert school.start == "first-course"
    assert [(c.code, c.is_outline) for c in school.courses] == [("ML101", True), ("ML102", False)]
    [course] = repo.collections
    assert course.urn == "collection:first-course"
    assert course.importance == 4
    assert [(lesson.id, lesson.minutes) for lesson in course.lessons] == [
        ("intro", None), ("exercise", 20),
    ]
    assert [item.lesson for item in course.items] == ["exercise", None]


def test_curriculum_validation_reports_dangling_and_conflicting_sources(tmp_path: Path) -> None:
    _content(tmp_path)
    _write(tmp_path / "collections" / "first-course.yaml", {
        **_course(), "start": "missing-lesson", "lessons": [
            {"id": "exercise", "title": "Exercise", "objective": "Check.", "minutes": True},
            {"id": "exercise", "title": "Duplicate", "objective": "Check.", "minutes": 0},
        ],
        "items": [{"ref": "note:reading", "lesson": "unknown"}, "note:reading"],
    })
    _write(tmp_path / "curriculum.yaml", {"schools": [
        _school([
            {"id": "first-course", "code": "ML102", "title": "Duplicate", "question": "Why?"},
            {"id": "missing-course", "code": "ml102"},
            {"id": "only-title", "code": "ML103", "title": "Incomplete outline"},
        ], start="first-course"),
        _school([{"id": "missing-course", "code": "SYS101"}]),
    ]})
    diags = validate_repository(load_repository(tmp_path))
    assert {
        "broken-course-ref", "broken-lesson-ref", "conflicting-course-outline",
        "conflicting-material-placement",
        "duplicate-course", "duplicate-course-code", "duplicate-lesson", "duplicate-school",
        "invalid-course-start", "invalid-learning-field", "invalid-lesson-start",
    } <= {diag.code for diag in diags}
    assert {diag.level for diag in diags if diag.code != "duplicate-collection-item"} == {"error"}
    assert sum("positive integer" in d.message for d in diags) == 2


def test_no_curriculum_preserves_legacy_collection(tmp_path: Path) -> None:
    _write(tmp_path / "collections" / "legacy.yaml", {
        "id": "legacy", "title": "Legacy", "description": "An optional reading list.",
        "items": [], "importance": 5,
    })
    repo = load_repository(tmp_path)
    assert repo.curriculum is None
    assert validate_repository(repo) == []
    [collection] = repo.collections
    assert collection.lessons == ()
    assert collection.importance == 5
