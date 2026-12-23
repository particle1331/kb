"""Public routes for authored courses and standalone reading paths."""

from collections.abc import Container
from urllib.parse import quote

from kb.schemas import Curriculum


def authored_course_codes(curriculum: Curriculum | None) -> dict[str, str]:
    if curriculum is None:
        return {}
    return {
        entry.id: entry.code
        for school in curriculum.schools
        for entry in school.courses
        if not entry.is_outline
    }


def collection_page_path(collection_id: str, courses: Container[str]) -> str:
    folder = "curriculum" if collection_id in courses else "collections"
    return f"{folder}/{collection_id}/index.html"


def lesson_anchor(lesson_id: str) -> str:
    """Stable fragment used by older links into the course overview."""
    return f"lesson-{quote(lesson_id, safe='')}"


def lesson_filename(lesson_id: str) -> str:
    """Keep lesson pages alongside (and distinct from) the course index."""
    return f"{lesson_anchor(lesson_id)}.html"


def lesson_page_path(collection_id: str, lesson_id: str, courses: Container[str]) -> str:
    directory, _ = collection_page_path(collection_id, courses).rsplit("/", 1)
    return f"{directory}/{lesson_filename(lesson_id)}"
