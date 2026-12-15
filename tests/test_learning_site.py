from html.parser import HTMLParser

from kb.learning_site import (
    render_course_learning,
    render_learning_board,
    render_learning_home,
    render_lesson_learning,
)


class _Tags(HTMLParser):
    def __init__(self, html):
        super().__init__()
        self.tags = []
        self.feed(html)

    def handle_starttag(self, tag, attrs):
        self.tags.append((tag, dict(attrs)))

    def of(self, name):
        return [attrs for tag, attrs in self.tags if tag == name]


def _row(lesson_id, *, course_id="transformers", **changes):
    return {
        "school_id": "machine-intelligence",
        "school_title": "Machine Intelligence",
        "course_id": course_id,
        "course_title": "Transformer Architecture",
        "lesson_id": lesson_id,
        "title": lesson_id.replace("-", " ").capitalize(),
        "phase": "up-next",
        "mastery": "Unassessed",
        "mastery_date": None,
        "evidence_type": None,
        "needs_review": False,
        **changes,
    }


def _state(*rows, schools=(), activity=None):
    return {
        "schools": list(schools),
        "lessons": {f'{row["course_id"]}/{row["lesson_id"]}': row for row in rows},
        "activity": activity or {},
        "today": "2026-01-01",  # Thursday, with the rest of the week still future.
    }


def test_home_clean_start_and_independent_school_routes():
    schools = [
        {
            "id": "machine-intelligence",
            "title": "Machine Intelligence",
            "next": {
                "course_id": "transformers",
                "lesson_id": "scaling",
                "title": "Scaling",
                "next_action": "Why divide by the square root of the key dimension?",
            },
        },
        {
            "id": "systems",
            "title": "Computer Systems",
            "next": None,
        },
    ]
    result = render_learning_home(_state(_row("scaling"), schools=schools))

    assert [a["href"] for a in _Tags(result).of("a")] == [
        "curriculum/board.html",
        "collections/transformers/index.html#lesson-scaling",
        "curriculum/index.html#school-systems",
    ]
    assert "Why divide by the square root" in result
    assert '>learning board</a>' in result
    assert "Browse courses" in result
    assert "kb-learning-review-title" not in result
    assert not render_learning_home(_state())


def test_activity_frames_52_weeks_and_current_week_across_new_year():
    result = render_learning_home(
        _state(
            schools=[{"id": "systems", "title": "Computer Systems", "next": None}],
            activity={
                "2024-12-29": 99,  # Outside the window.
                "2024-12-30": 1,  # Monday 52 weeks ago.
                "2025-12-09": 7,  # No recent activity until today.
                "2026-01-01": 2,
                "2026-01-02": 99,  # Future: intentionally blank.
            },
        )
    )
    tags = _Tags(result)
    cells = {attrs["data-date"]: attrs for attrs in tags.of("span") if "data-date" in attrs}
    assert sum(attrs.get("class") == "kb-learning-week" for attrs in tags.of("div")) == 53
    assert len(cells) == 52 * 7 + 4
    assert sum("kb-learning-day-future" in attrs.get("class", "") for attrs in tags.of("span")) == 3
    assert min(cells) == "2024-12-30"
    assert max(cells) == "2026-01-01"
    assert cells["2025-12-31"]["data-level"] == "0"
    assert cells["2024-12-30"]["data-level"] == "1"
    assert cells["2026-01-01"]["data-level"] == "2"
    assert cells["2025-12-09"]["data-level"] == "3"
    assert cells["2026-01-01"]["title"] == "Today, Jan 1, 2026: 2 sessions"
    assert "kb-learning-day-today" in cells["2026-01-01"]["class"]
    assert not tags.of("details")
    assert cells["2026-01-01"]["aria-label"] == "Today, Jan 1, 2026: 2 sessions"
    assert cells["2025-12-09"]["aria-label"] == "Dec 9, 2025: 7 sessions"
    assert cells["2025-12-31"]["aria-hidden"] == "true"
    assert "99 sessions" not in result


def test_board_preserves_single_course_order_and_only_up_next_is_sortable():
    result = render_learning_board(
        _state(
            _row("zebra"),
            _row("beta"),
            _row("alpha"),
            _row("delta"),
            _row("current", phase="working"),
            _row("concept", phase="review"),
            _row("timing", course_id="performance", phase="done", school_id="systems",
                 course_title="Performance Engineering"),
            schools=[
                {"id": "machine-intelligence", "title": "Machine Intelligence", "next": None},
                {"id": "systems", "title": "Computer Systems", "next": None},
            ],
        )
    )
    tags = _Tags(result)
    assert [section["data-phase"] for section in tags.of("section")] == [
        "up-next", "working", "review", "done",
    ]
    assert [attr["name"] for attr in tags.of("select")] == ["school", "course"]
    assert '>← Curriculum</a>' in result
    assert "All topics" in result
    assert ("performance", "systems") in [
        (option["value"], option.get("data-school")) for option in tags.of("option")
    ]
    assert [a["href"] for a in tags.of("a")] == [
        "./index.html",
        "../collections/transformers/index.html#lesson-zebra",
        "../collections/transformers/index.html#lesson-beta",
        "../collections/transformers/index.html#lesson-alpha",
        "../collections/transformers/index.html#lesson-delta",
        "../collections/transformers/index.html#lesson-current",
        "../collections/transformers/index.html#lesson-concept",
        "../collections/performance/index.html#lesson-timing",
    ]
    assert sum(attrs.get("draggable") == "true" for attrs in tags.of("span")) == 4
    controls = [attrs for attrs in tags.of("span") if "data-order-controls" in attrs]
    assert len(controls) == 4 and all("hidden" in attrs for attrs in controls)
    assert [attrs["aria-label"] for attrs in tags.of("button") if "data-move" in attrs][:2] == [
        "Move Zebra up", "Move Zebra down",
    ]
    reset = [attrs for attrs in tags.of("button") if "data-reset-order" in attrs]
    assert len(reset) == 1 and reset[0]["aria-label"] == "Reset queue order"
    assert tags.of("svg")[0]["aria-hidden"] == "true"
    assert "Use ↑ and ↓" not in result
    assert all(attrs["class"] == "kb-learning-card" for attrs in tags.of("li"))
    assert tags.of("details") == [{"data-more": None}]
    assert result.index("#lesson-alpha") < result.index("More upcoming lessons") < result.index("#lesson-delta")


def test_board_interleaves_courses_before_tucking_lessons_into_overflow():
    result = render_learning_board(
        _state(
            _row("intro", course_id="performance"),
            _row("measure", course_id="performance"),
            _row("profile", course_id="performance"),
            _row("intro"),
            _row("scaling"),
            _row("intro", course_id="game-ai"),
        )
    )
    preview, overflow = result.split("More upcoming lessons", 1)

    def lesson_keys(html):
        return [attrs["data-lesson"] for attrs in _Tags(html).of("li")]

    assert lesson_keys(preview) == ["performance/intro", "transformers/intro", "game-ai/intro"]
    assert lesson_keys(overflow) == ["performance/measure", "transformers/scaling", "performance/profile"]


def test_board_omits_reorder_controls_for_a_single_upcoming_lesson():
    tags = _Tags(render_learning_board(_state(_row("intro"), _row("review", phase="review"))))
    assert not tags.of("button")
    assert tags.of("details") == [{"data-more": None, "hidden": None}]


def test_course_coverage_and_lesson_review_do_not_conflate_completion_and_mastery():
    state = _state(
        _row("intro"),
        _row("scaling", phase="working", mastery="Applied", mastery_date="2025-12-09",
             evidence_type="project", needs_review=True),
        _row("multi-head", phase="done"),
        _row("causality", phase="review"),
        _row("intro", course_id="performance", phase="done"),
    )
    assert "Coverage: <strong>1 of 4</strong> lessons done" in render_course_learning(state, "transformers")
    assert not render_course_learning(state, "missing")
    assert not render_lesson_learning(state, "performance", "scaling")
    assert not render_lesson_learning(state, "transformers", "multi-head")
    assert not render_lesson_learning(state, "transformers", "intro")
    review_only = render_lesson_learning(state, "transformers", "causality")
    assert "Review suggested" in review_only and "Unassessed" not in review_only
    progress = render_lesson_learning(state, "transformers", "scaling")
    assert "Mastery: <strong>Applied</strong>" in progress
    assert 'Project · <time datetime="2025-12-09">Dec 9, 2025</time>' in progress
    assert "Review suggested" in progress


def test_user_text_is_escaped_and_assessment_records_are_never_rendered():
    payload = '<img src=x onerror="alert(1)">'
    rows = [
        _row(f"lesson-{index}", title=payload, phase="review", mastery="Understood",
             evidence_type=payload, mastery_date="2025-12-09",
             latest_assessment={"task": "PRIVATE_TASK", "answer": "PRIVATE_ANSWER"},
             outcome="PRIVATE_OUTCOME")
        for index in range(4)
    ]
    state = _state(
        *rows,
        schools=[{
            "id": "machine-intelligence",
            "title": payload,
            "next": {**rows[0], "next_action": f"Check it:\n```\n{payload}"},
        }],
    )
    home = render_learning_home(state)
    board = render_learning_board(state)
    lesson = render_lesson_learning(state, "transformers", "lesson-0")
    assert [a["href"] for a in _Tags(home).of("a") if a["href"].endswith("lesson-3")] == []
    assert "Review" in home
    for result in (home, board, lesson):
        assert not _Tags(result).of("img")
        assert "&lt;img" in result
        assert payload not in result
        assert "PRIVATE_" not in result
    assert "\n```\n" not in home
