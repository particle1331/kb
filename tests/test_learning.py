import json
import os
import stat
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime
from threading import Barrier

import pytest

from kb import learning
from kb.learning import load_sessions, project_learning, record_session
from kb.loader import RepositoryData
from kb.paths import RepoPaths
from kb.schemas import Collection, CourseEntry, Curriculum, Lesson, Note, Project, School


@pytest.fixture
def repo(tmp_path):
    return RepositoryData(
        paths=RepoPaths(tmp_path),
        curriculum=Curriculum("curriculum.yaml", (
            School("ml", "Machine Intelligence", "Build models.", "layers", (
                CourseEntry("outline", "ML100", "Outline", "What comes next?"),
                CourseEntry("math", "ML101"),
                CourseEntry("layers", "ML102"),
            )),
            School("games", "Game AI", "Build players.", courses=(CourseEntry("games", "AI101"),)),
            School("future", "Future", "Pick a question.", courses=(
                CourseEntry("planned", "FU101", "Planned", "What can we learn?"),
            )),
        )),
        collections=[
            Collection("math", "Math", "", "collections/math.yaml", lessons=(
                Lesson("variance", "Variance", "Predict a variance."),
            )),
            Collection("layers", "Layers", "", "collections/layers.yaml", raw_metadata={"start": "scale"}, lessons=(
                Lesson("inputs", "Inputs", "Trace an input.", question="Where does the input go?"),
                Lesson("scale", "Scaling", "Predict a logit.", 20),
                Lesson("mask", "Masking", "Trace a mask."),
            )),
            Collection("games", "Games", "", "collections/games.yaml", lessons=(
                Lesson("search", "Search", "Compare search trees."),
            )),
            Collection("other", "Other reading", "", "collections/other.yaml", lessons=(
                Lesson("misc", "Misc", "Read something."),
            )),
        ],
        notes=[Note("logits", "Logits", "notes/ml/logits.qmd", "")],
        projects=[Project("simulation", "Simulation", "", "projects/simulation", "projects/simulation/project.yaml")],
    )


def _entry(id, timestamp="2025-01-01T12:00:00-05:00", lesson="layers/scale", **fields):
    return {
        "id": id, "timestamp": timestamp, "lesson": lesson,
        "outcome": "private outcome", "next_action": f"Continue from {id}.", **fields,
    }


def _write(repo, month, *entries):
    path = repo.paths.root / "learning" / "sessions" / f"{month}.jsonl"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("".join(
        (entry if isinstance(entry, str) else json.dumps(entry)) + "\n" for entry in entries
    ), encoding="utf-8")
    return path


def _project(repo, *, today=date(2025, 1, 4)):
    sessions, diagnostics = load_sessions(repo)
    assert diagnostics == []
    return project_learning(repo, sessions, today=today)


def test_simultaneous_retry_does_not_duplicate_session(repo):
    barrier = Barrier(8)

    def save(_):
        barrier.wait(timeout=5)
        return record_session(
            repo, "layers/scale", outcome="Derived.", next_action="Check.",
            session_id="retry-1",
        )

    with ThreadPoolExecutor(max_workers=8) as workers:
        saved = list(workers.map(save, range(8)))
    assert all(entry == saved[0] for entry in saved)
    sessions, diagnostics = load_sessions(repo)
    assert diagnostics == [] and sessions == saved[:1]


@pytest.mark.skipif(os.name == "nt", reason="checks POSIX permissions")
def test_new_session_file_is_private_with_permissive_umask(repo):
    previous = os.umask(0)
    try:
        record_session(repo, "layers/scale", outcome="Derived.", next_action="Check.")
    finally:
        os.umask(previous)
    directory = repo.paths.root / "learning/sessions"
    [log] = directory.glob("*.jsonl")
    assert stat.S_IMODE(directory.stat().st_mode) == 0o700
    assert stat.S_IMODE(log.stat().st_mode) == 0o600


def test_clean_start_uses_first_lesson_of_configured_course_and_excludes_outlines(repo):
    p = _project(repo)
    assert [s["id"] for s in p["schools"]] == ["ml", "games", "future"]
    assert p["schools"][0]["next"] == {
        "course_id": "layers", "course_code": "ML102", "course_title": "Layers",
        "lesson_id": "inputs", "title": "Inputs", "question": "Where does the input go?",
        "objective": "Trace an input.",
        "minutes": None, "next_action": "Trace an input.",
    }
    assert p["schools"][1]["next"]["lesson_id"] == "search"
    assert p["schools"][2]["next"] is None
    assert list(p["lessons"]) == ["math/variance", "layers/inputs", "layers/scale", "layers/mask", "games/search"]
    assert list(p["courses"]) == ["math", "layers", "games"]
    assert p["courses"]["layers"]["done"] == 0
    assert p["courses"]["layers"]["total"] == 3
    assert p["lessons"]["layers/scale"]["school_title"] == "Machine Intelligence"
    assert all(card["phase"] == "up-next" and not card["encountered"] for card in p["lessons"].values())
    assert set(p["activity"].values()) == {0}
    repo.curriculum = None
    p = _project(repo)
    assert p["schools"] == [] and p["lessons"] == {} and p["courses"] == {}


def test_independent_cursors_order_ties_and_count_recorded_local_dates(repo):
    _write(repo, "2024-01", _entry("outside", "2024-01-04T12:00:00-05:00"))
    _write(
        repo, "2024-12",
        _entry("z-tie", "2024-12-31T23:30:00-05:00", next_action="<img onerror=alert(1)>"),
        _entry("older-instant", "2024-12-31T23:55:00-04:00", lesson="layers/mask"),
    )
    _write(
        repo, "2025-01",
        _entry("game", "2025-01-01T00:30:00-05:00", lesson="games/search"),
        _entry("a-tie", "2025-01-01T04:30:00+00:00", lesson="math/variance"),
        _entry("future", "2025-01-25T10:00:00+00:00", lesson="games/search"),
    )
    # A three-week gap does not move either cursor. In this simulated build,
    # the Jan 25 record is hidden from activity until its recorded local day.
    today = date(2025, 1, 24)
    sessions, diagnostics = load_sessions(repo)
    assert diagnostics == []
    assert [s.id for s in sessions] == ["outside", "older-instant", "a-tie", "z-tie", "game", "future"]
    p = project_learning(repo, [*reversed(sessions), sessions[3]], today=today)
    assert p["schools"][0]["next"]["lesson_id"] == "scale"
    assert p["schools"][0]["last_session_date"] == "2024-12-31"
    assert p["schools"][0]["next"]["next_action"] == "<img onerror=alert(1)>"
    assert p["schools"][1]["next"]["lesson_id"] == "search"
    assert p["today"] == "2025-01-24"
    activity = p["activity"]
    assert len(activity) == 52 * 7 + 5
    assert list(activity)[0] == "2024-01-22"
    assert activity["2024-12-31"] == activity["2025-01-01"] == 2
    assert activity["2025-01-24"] == 0 and "2025-01-25" not in activity
    assert "private outcome" not in json.dumps(p)
    build = repo.paths.build_dir
    build.mkdir()
    (build / "index.db").write_text("stale", encoding="utf-8")
    assert _project(repo, today=today) == p
    (build / "index.db").unlink()
    build.rmdir()
    assert _project(repo, today=today) == p


def test_done_prefers_same_course_and_reopening_changes_distinct_coverage(repo):
    scale = _entry("one", phase="done")
    mask = _entry("two", "2025-01-02T12:00:00Z", "layers/mask", phase="done")
    inputs = _entry("three", "2025-01-03T12:00:00Z", "layers/inputs", phase="done")
    math = _entry("four", "2025-01-04T12:00:00Z", "math/variance", phase="done")
    _write(repo, "2025-01", scale)
    p = _project(repo)
    assert p["schools"][0]["next"]["lesson_id"] == "mask"
    assert p["schools"][0]["next"]["next_action"] == "Trace a mask."
    _write(repo, "2025-01", scale, mask)
    assert _project(repo)["schools"][0]["next"]["lesson_id"] == "inputs"
    _write(repo, "2025-01", scale, mask, inputs)
    assert _project(repo)["schools"][0]["next"]["course_id"] == "math"
    _write(repo, "2025-01", scale, mask, inputs, math)
    assert _project(repo)["schools"][0]["next"] is None
    reopen = _entry("five", "2025-01-04T13:00:00Z", phase="review", next_action="Recheck assumptions.")
    _write(repo, "2025-01", scale, mask, inputs, math, reopen)
    p = _project(repo)
    assert p["courses"]["layers"]["done"] == 2
    assert p["lessons"]["layers/scale"]["phase"] == "review"
    assert p["lessons"]["layers/scale"]["needs_review"]
    assert p["schools"][0]["next"]["next_action"] == "Recheck assumptions."


def _assessment(level=None, *, result="met", assistance="independent", **fields):
    assessment = {
        "result": result, "assistance": assistance, "task": "private task",
        "criterion": "private criterion", "evidence": "private observed answer", **fields,
    }
    if level is not None:
        assessment["level"] = level
    return assessment


def test_mastery_retains_prior_independent_work_and_does_not_publish_raw_assessment(repo):
    attached = _entry("attachment", evidence="note:logits")
    explained = _entry("explained", "2025-01-02T09:00:00Z", assessment=_assessment("understood"))
    applied = _entry(
        "applied", "2025-01-03T09:00:00Z", evidence="project:simulation", assessment=_assessment("applied"),
    )
    transfer = _entry("transfer", "2025-01-04T09:00:00Z", assessment=_assessment("internalized"))
    hinted = _entry("hinted", "2025-01-05T09:00:00Z", assessment=_assessment(assistance="hinted"))
    missed = _entry("missed", "2025-01-06T09:00:00Z", assessment=_assessment(result="missed"))
    revisit = _entry("revisit", "2025-01-07T09:00:00Z")
    _write(repo, "2025-01", attached)
    card = _project(repo)["lessons"]["layers/scale"]
    assert card["encountered"] and card["mastery"] == "Unassessed"
    assert card["mastery_date"] is None and card["evidence_type"] is None
    assert card["evidence"] == {"urn": "note:logits", "title": "Logits", "type": "note"}
    _write(repo, "2025-01", attached, explained, applied)
    card = _project(repo)["lessons"]["layers/scale"]
    assert card["mastery"] == "Applied" and card["evidence_type"] == "project"
    assert card["mastery_evidence"]["title"] == "Simulation"
    _write(repo, "2025-01", transfer, hinted, applied, explained, attached)
    card = _project(repo)["lessons"]["layers/scale"]
    assert card["needs_review"]
    assert card["latest_assessment"] == {"date": "2025-01-05", "result": "met", "assistance": "hinted"}
    _write(repo, "2025-01", transfer, hinted, applied, explained, attached, missed, revisit)
    p = _project(repo)
    card = p["lessons"]["layers/scale"]
    assert card["needs_review"] and card["phase"] == "working"
    assert card["latest_assessment"] == {"date": "2025-01-06", "result": "missed", "assistance": "independent"}
    assert card["mastery"] == "Internalized" and card["mastery_date"] == "2025-01-04"
    assert card["evidence_type"] == "observation" and card["mastery_evidence"] is None
    assert "private" not in json.dumps(p)
    lower = _entry("lower", "2025-01-08T09:00:00Z", assessment=_assessment("understood"))
    _write(repo, "2025-01", transfer, applied, missed, lower)
    card = _project(repo)["lessons"]["layers/scale"]
    assert not card["needs_review"] and card["mastery"] == "Understood"


def test_transfer_needs_strictly_earlier_supported_evidence_on_same_lesson(repo):
    _write(
        repo, "2025-01",
        _entry("other", "2025-01-01T10:00:00Z", "layers/mask", assessment=_assessment("applied")),
        _entry("early", "2025-01-01T11:00:00Z", assessment=_assessment("internalized")),
        _entry("base", "2025-01-01T12:00:00Z", assessment=_assessment()),
        _entry("same-instant", "2025-01-01T13:00:00+01:00", assessment=_assessment("internalized")),
        _entry("later", "2025-01-01T12:01:00Z", assessment=_assessment("internalized")),
    )
    sessions, diagnostics = load_sessions(repo)
    assert [s.id for s in sessions] == ["other", "base", "later"]
    assert [d.path for d in diagnostics] == ["learning/sessions/2025-01.jsonl:2", "learning/sessions/2025-01.jsonl:4"]
    assert all("prior independent evidence" in d.message for d in diagnostics)


@pytest.mark.parametrize(
    "fields,message",
    [
        ({"lesson": "other/misc"}, "Unknown authored lesson"),
        ({"lesson": "outline/q"}, "Unknown authored lesson"),
        ({"evidence": "note:missing"}, "existing note or project"),
        ({"evidence": "collection:layers"}, "existing note or project"),
        ({"minutes": True}, "positive integer"),
        ({"phase": "up-next"}, "'phase'"),
        ({"next_action": " "}, "non-empty string"),
        ({"timestamp": "2025-01-01T12:00:00"}, "UTC offset"),
        ({"timestamp": "2025-01-01T12:00:00+00:99"}, "UTC offset"),
        ({"timestamp": "2025-02-30T12:00:00+00:00"}, "valid calendar"),
        ({"timestamp": "2024-12-31T23:59:00-08:00"}, "local month"),
        ({"assessment": []}, "object"),
        ({"assessment": {"result": "partial"}}, "assessment.assistance"),
        ({"assessment": _assessment("applied", result="partial")}, "met, independent"),
        ({"assessment": _assessment("understood", assistance="guided")}, "met, independent"),
        ({"assessment": _assessment("applied", evidence=None)}, "observed evidence"),
        ({"assessment": _assessment("expert")}, "assessment.level"),
    ],
)
def test_invalid_records_have_line_diagnostics_and_do_not_affect_valid_records(repo, fields, message):
    invalid = _entry("invalid")
    invalid.update(fields)
    _write(repo, "2025-01", "{oops", invalid, _entry("valid"))
    sessions, diagnostics = load_sessions(repo)
    assert [s.id for s in sessions] == ["valid"]
    assert [d.path for d in diagnostics] == ["learning/sessions/2025-01.jsonl:1", "learning/sessions/2025-01.jsonl:2"]
    assert all(d.code == "invalid-session" for d in diagnostics)
    assert message in diagnostics[1].message


def test_duplicate_imports_are_diagnosed_across_months(repo):
    _write(repo, "2024-12", _entry("same-id", "2024-12-31T23:00:00-05:00"))
    _write(repo, "2025-01", _entry("same-id"), _entry("good"))
    sessions, diagnostics = load_sessions(repo)
    assert [s.id for s in sessions] == ["same-id", "good"]
    d, = diagnostics
    assert d.code == "duplicate-session"
    assert d.path == "learning/sessions/2025-01.jsonl:1"
    assert "learning/sessions/2024-12.jsonl:1" in d.message


def test_record_retry_and_append_to_unterminated_file(repo, monkeypatch):
    class Clock(datetime):
        @classmethod
        def now(cls, tz=None):
            return cls(2025, 1, 8, 12, 30)

    monkeypatch.setattr(learning, "datetime", Clock)
    manual = _entry("previous", assessment=_assessment("understood"))
    path = _write(repo, "2025-01", manual)
    path.write_text(json.dumps(manual), encoding="utf-8")
    arguments = {
        "outcome": "Saw a pattern.", "next_action": "Check it tomorrow.", "minutes": 15,
        "evidence": "note:logits", "session_id": "import", "assessment": _assessment("internalized"),
    }
    saved = record_session(repo, "layers/scale", **arguments)
    assert saved.timestamp.utcoffset() is not None
    assert saved.phase == "working" and saved.next_action == arguments["next_action"]
    sessions, diagnostics = load_sessions(repo)
    assert not diagnostics and sessions == [sessions[0], saved]
    assert sessions[0].id == "previous"
    written = path.read_bytes()
    assert len(written.splitlines()) == 2 and written.endswith(b"\n")
    assert record_session(repo, " layers/scale ", **arguments) == saved
    with pytest.raises(ValueError, match="already exists with different content"):
        record_session(repo, "layers/scale", **{**arguments, "minutes": 16})
    with pytest.raises(ValueError, match="existing note or project"):
        record_session(repo, "layers/scale", **{**arguments, "evidence": "note:missing"})
    assert path.read_bytes() == written


def test_record_checks_history_and_propagates_io_errors(repo):
    directory = repo.paths.root / "learning" / "sessions"
    with pytest.raises(ValueError, match="prior independent evidence"):
        record_session(
            repo, "layers/scale", outcome="Outcome.", next_action="Next.", phase="done",
            assessment=_assessment("internalized"),
        )
    assert not list(directory.glob("*.jsonl"))
    directory.rename(directory.with_name("previous"))
    directory.write_text("not a directory", encoding="utf-8")
    with pytest.raises(OSError):
        record_session(repo, "layers/scale", outcome="Outcome.", next_action="Next.")
    sessions, diagnostics = load_sessions(repo)
    assert not sessions and diagnostics[0].code == "unreadable-sessions"


def test_record_creates_source_log_without_build_or_supplied_id(repo):
    saved = record_session(repo, "games/search", outcome="Compared trees.", next_action="Try a smaller tree.")
    assert saved.id and not repo.paths.build_dir.exists()
    month = saved.timestamp.date().isoformat()[:7]
    assert (repo.paths.root / "learning" / "sessions" / f"{month}.jsonl").is_file()
    assert load_sessions(repo) == ([saved], [])
