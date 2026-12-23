"""Load private learning sessions and derive public progress summaries.

Each monthly JSONL record has id, timestamp, lesson (course/lesson or
project:project-id/milestone-id), outcome, and next_action, with optional
phase, minutes, evidence (a note/project URN), and assessment.
Assessment result and assistance are required together; a
mastery claim also needs an observed fact. The tutor judges the task and
whether the fact supports the level. Encountered is derived from a session,
not a mastery claim.
"""

from __future__ import annotations

import json
import os
import re
from collections import Counter
from collections.abc import Iterable, Iterator
from contextlib import contextmanager
from dataclasses import asdict, dataclass, replace
from datetime import date, datetime, timedelta
from itertools import zip_longest
from pathlib import Path
from typing import TYPE_CHECKING, Any
from uuid import uuid4

from kb.schemas import Collection, CourseEntry, Diagnostic, is_valid_slug

if TYPE_CHECKING:
    from kb.loader import RepositoryData
    from kb.schemas import Project

_TIMESTAMP = re.compile(
    r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}"
    r"(?::[0-9]{2}(?:\.[0-9]{1,6})?)?(?:Z|[+-](?:[01][0-9]|2[0-3]):[0-5][0-9])"
)
_PHASES = ("working", "review", "done")
_LEVELS = ("understood", "applied", "internalized")


@dataclass(frozen=True)
class Assessment:
    result: str
    assistance: str
    task: str | None = None
    criterion: str | None = None
    evidence: str | None = None
    level: str | None = None


@dataclass(frozen=True)
class Session:
    id: str
    timestamp: datetime
    lesson: str
    outcome: str
    next_action: str
    phase: str = "working"
    minutes: int | None = None
    evidence: str | None = None
    assessment: Assessment | None = None


def _independent_evidence(assessment: Assessment | None) -> bool:
    return (
        assessment is not None and assessment.result == "met"
        and assessment.assistance == "independent" and assessment.evidence is not None
    )


def _sessions_dir(repo: RepositoryData) -> Path:
    return repo.paths.root / "learning" / "sessions"


def _school_courses(repo: RepositoryData) -> dict[str, list[tuple[CourseEntry, Collection]]]:
    collections = {collection.id: collection for collection in repo.collections}
    return {
        school.id: [
            (entry, collections[entry.id])
            for entry in school.courses
            if not entry.is_outline and entry.id in collections
        ]
        for school in (repo.curriculum.schools if repo.curriculum else ())
    }


def _lesson_keys(repo: RepositoryData) -> set[str]:
    return {
        f"{course.id}/{lesson.id}"
        for courses in _school_courses(repo).values()
        for _, course in courses
        for lesson in course.lessons
        if is_valid_slug(course.id) and is_valid_slug(lesson.id)
    }


def _milestone_keys(repo: RepositoryData) -> set[str]:
    return {
        f"{project.urn}/{milestone.id}"
        for project in repo.projects
        if project.roadmap is not None and is_valid_slug(project.id)
        for milestone in project.roadmap.milestones
        if is_valid_slug(milestone.id)
    }


def _session_targets(repo: RepositoryData) -> set[str]:
    return _lesson_keys(repo) | _milestone_keys(repo)


def _materials(repo: RepositoryData) -> dict[str, str]:
    return {entity.urn: entity.title for entity in [*repo.notes, *repo.projects]}


def _text(value: Any, field: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"'{field}' must be a non-empty string.")
    try:
        value.encode("utf-8")
    except UnicodeEncodeError:
        raise ValueError(f"'{field}' must be valid Unicode text.") from None
    return value.strip()


def _choice(value: Any, field: str, choices: tuple[str, ...]) -> str:
    if not isinstance(value, str) or value not in choices:
        raise ValueError(f"'{field}' must be one of: {', '.join(choices)}.")
    return value


def _parse_assessment(raw: Any) -> Assessment | None:
    if raw is None:
        return None
    if not isinstance(raw, dict) or raw.keys() - {
        "result", "assistance", "task", "criterion", "evidence", "level",
    }:
        raise ValueError("'assessment' must be an object with known assessment fields.")
    result = _choice(raw.get("result"), "assessment.result", ("met", "partial", "missed"))
    assistance = _choice(
        raw.get("assistance"), "assessment.assistance", ("independent", "hinted", "guided"),
    )
    details = {
        field: _text(raw[field], f"assessment.{field}")
        for field in ("task", "criterion", "evidence", "level")
        if raw.get(field) is not None
    }
    assessment = Assessment(result, assistance, **details)
    if assessment.level:
        _choice(assessment.level, "assessment.level", _LEVELS)
        if not _independent_evidence(assessment):
            raise ValueError("A mastery level requires a met, independent assessment with observed evidence.")
    return assessment


def _parse_session(raw: Any, targets: set[str], materials: dict[str, str]) -> Session:
    if not isinstance(raw, dict) or raw.keys() - {
        "id", "timestamp", "lesson", "outcome", "next_action", "phase", "minutes", "evidence",
        "assessment",
    }:
        raise ValueError("A session must be an object with known session fields.")
    timestamp = raw.get("timestamp")
    if not isinstance(timestamp, str) or not _TIMESTAMP.fullmatch(timestamp):
        raise ValueError("'timestamp' must be an ISO local timestamp with a UTC offset.")
    try:
        parsed_timestamp = datetime.fromisoformat(timestamp)
    except ValueError:
        raise ValueError("'timestamp' must be a valid calendar date and time.") from None

    lesson = _text(raw.get("lesson"), "lesson")
    if lesson not in targets:
        kind = "project milestone" if lesson.startswith("project:") else "authored lesson"
        raise ValueError(f"Unknown {kind} {lesson!r}.")
    minutes = raw.get("minutes")
    if minutes is not None and (type(minutes) is not int or minutes <= 0):
        raise ValueError("'minutes' must be a positive integer.")
    evidence = raw.get("evidence")
    if evidence is not None:
        evidence = _text(evidence, "evidence")
        if evidence not in materials:
            raise ValueError("'evidence' must reference an existing note or project URN.")
    return Session(
        id=_text(raw.get("id"), "id"), timestamp=parsed_timestamp, lesson=lesson,
        outcome=_text(raw.get("outcome"), "outcome"),
        next_action=_text(raw.get("next_action"), "next_action"),
        phase=_choice(raw.get("phase", "working"), "phase", _PHASES),
        minutes=minutes, evidence=evidence, assessment=_parse_assessment(raw.get("assessment")),
    )


def _json_object(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("Duplicate JSON object field.")
        result[key] = value
    return result


def _order(session: Session) -> tuple[datetime, str]:
    return session.timestamp, session.id


def _validate_transfer(session: Session, prior: datetime | None) -> None:
    if session.assessment and session.assessment.level == "internalized":
        if prior is None or prior >= session.timestamp:
            raise ValueError("Internalized requires prior independent evidence for this lesson.")


def _read_sessions(
    repo: RepositoryData, targets: set[str], materials: dict[str, str],
) -> tuple[list[Session], list[Diagnostic]]:
    directory = _sessions_dir(repo)
    try:
        files = sorted(directory.iterdir())
    except FileNotFoundError:
        return [], []
    diagnostics: list[Diagnostic] = []
    entries: list[tuple[Session, str]] = []
    locations: dict[str, str] = {}
    for path in files:
        if path.suffix != ".jsonl":
            continue
        with path.open("rb") as source:
            for line_number, line in enumerate(source, start=1):
                location = f"{path.relative_to(repo.paths.root).as_posix()}:{line_number}"
                try:
                    session = _parse_session(
                        json.loads(line.decode("utf-8"), object_pairs_hook=_json_object),
                        targets, materials,
                    )
                    if path.stem != session.timestamp.date().isoformat()[:7]:
                        raise ValueError("Session month must match the timestamp's local month.")
                    if session.id in locations:
                        diagnostics.append(Diagnostic(
                            "error", "duplicate-session", location,
                            f"Session ID {session.id!r} was already used at {locations[session.id]}.",
                        ))
                        continue
                except (ValueError, RecursionError) as exc:
                    diagnostics.append(Diagnostic("error", "invalid-session", location, str(exc)))
                    continue
                locations[session.id] = location
                entries.append((session, location))

    sessions: list[Session] = []
    prior: dict[str, datetime] = {}
    for session, location in sorted(entries, key=lambda entry: _order(entry[0])):
        try:
            _validate_transfer(session, prior.get(session.lesson))
        except ValueError as exc:
            diagnostics.append(Diagnostic("error", "invalid-session", location, str(exc)))
            continue
        if _independent_evidence(session.assessment):
            prior.setdefault(session.lesson, session.timestamp)
        sessions.append(session)
    return sessions, diagnostics


def load_sessions(repo: RepositoryData) -> tuple[list[Session], list[Diagnostic]]:
    """Read source in ascending (instant, ID) order; report invalid lines with locations."""
    try:
        return _read_sessions(repo, _session_targets(repo), _materials(repo))
    except OSError as exc:
        return [], [Diagnostic("error", "unreadable-sessions", "learning/sessions", str(exc))]


@contextmanager
def _lock_sessions(directory: Path) -> Iterator[None]:
    directory.mkdir(mode=0o700, parents=True, exist_ok=True)
    with os.fdopen(os.open(directory / ".lock", os.O_RDWR | os.O_CREAT, 0o600), "r+b") as lock:
        if os.name == "nt":
            import msvcrt

            # Windows permits locking a byte beyond the end of the file.
            msvcrt.locking(lock.fileno(), msvcrt.LK_LOCK, 1)
        else:
            import fcntl

            fcntl.flock(lock.fileno(), fcntl.LOCK_EX)
        yield  # closing the file releases the lock


def record_session(
    repo: RepositoryData,
    lesson: str,
    *,
    outcome: str,
    next_action: str,
    phase: str = "working",
    minutes: int | None = None,
    evidence: str | None = None,
    assessment: dict[str, Any] | None = None,
    session_id: str | None = None,
) -> Session:
    """Append one validated session; an identical explicit-ID retry returns the original."""
    targets, materials = _session_targets(repo), _materials(repo)
    raw = {
        "id": uuid4().hex if session_id is None else session_id,
        "timestamp": datetime.now().astimezone().isoformat(),
        "lesson": lesson, "outcome": outcome, "next_action": next_action, "phase": phase,
        "minutes": minutes, "evidence": evidence, "assessment": assessment,
    }
    session = _parse_session(raw, targets, materials)
    directory = _sessions_dir(repo)
    with _lock_sessions(directory):
        return _save_session(repo, session, targets, materials, directory)


def _save_session(
    repo: RepositoryData, session: Session, targets: set[str], materials: dict[str, str],
    directory: Path,
) -> Session:
    sessions, diagnostics = _read_sessions(repo, targets, materials)
    if diagnostics:
        first = diagnostics[0]
        raise ValueError(f"{first.path}: {first.message}")
    prior: datetime | None = None
    for saved in sessions:
        if saved.id == session.id:
            if saved == replace(session, timestamp=saved.timestamp):
                return saved
            raise ValueError(f"Session ID {session.id!r} already exists with different content.")
        if prior is None and saved.lesson == session.lesson and _independent_evidence(saved.assessment):
            prior = saved.timestamp
    _validate_transfer(session, prior)

    raw = asdict(session)
    raw["timestamp"] = session.timestamp.isoformat()
    if session.assessment:
        raw["assessment"] = {key: value for key, value in raw["assessment"].items() if value is not None}
    path = directory / f"{session.timestamp.date().isoformat()[:7]}.jsonl"
    line = json.dumps({key: value for key, value in raw.items() if value is not None}, ensure_ascii=False)
    fd = os.open(path, os.O_RDWR | os.O_APPEND | os.O_CREAT, 0o600)
    with os.fdopen(fd, "a+b") as target:
        # A hand-edited last record can be valid even without a trailing newline.
        target.seek(0, os.SEEK_END)
        if target.tell():
            target.seek(-1, 2)
            if target.read(1) != b"\n":
                line = "\n" + line
        target.write((line + "\n").encode("utf-8"))
    return session


def project_progress(
    repo: RepositoryData, project: Project, sessions: Iterable[Session] | None = None,
) -> dict[str, Any]:
    """Summarize milestone phases and next actions, never outcomes or assessments.

    By default read valid sessions from the private log; callers that already
    loaded it can pass those sessions. Resume the most recently worked on or
    reviewed eligible milestone, otherwise choose the first eligible milestone
    in roadmap order. A milestone is eligible while unfinished and all its
    direct dependencies are currently done. Only the recommended unstarted
    milestone is ``up-next``; other unstarted milestones are ``not-started``.
    """
    milestones = project.roadmap.milestones if project.roadmap is not None else ()
    targets = {f"{project.urn}/{milestone.id}": milestone.id for milestone in milestones}
    latest: dict[str, Session] = {}
    if targets:
        if sessions is None:
            sessions, _ = load_sessions(repo)
        for session in sorted(sessions, key=_order):
            if session.lesson in targets:
                latest[targets[session.lesson]] = session

    done = {milestone_id for milestone_id, session in latest.items() if session.phase == "done"}
    eligible = [
        milestone.id for milestone in milestones
        if milestone.id not in done and all(dep in done for dep in milestone.depends_on)
    ]
    next_milestone = max(
        (milestone_id for milestone_id in eligible if milestone_id in latest),
        key=lambda milestone_id: _order(latest[milestone_id]),
        default=next(iter(eligible), None),
    )
    progress = {}
    for milestone in milestones:
        last = latest.get(milestone.id)
        if last is None:
            state = "up-next" if milestone.id == next_milestone else "not-started"
        else:
            state = "underway" if last.phase == "working" else last.phase
        progress[milestone.id] = {"state": state, "next_action": last.next_action if last else None}

    return {
        "milestones": progress,
        "next_milestone": next_milestone,
        "done": len(done),
        "total": len(milestones),
    }


def project_learning(
    repo: RepositoryData, sessions: Iterable[Session], *, today: date | None = None,
) -> dict[str, Any]:
    """Project validated sessions, without reading files or emitting private assessment text.

    ``schools`` is an ordered list of {id, title, last_session_date, next}.
    ``next`` is null (choose a question) or {course_id, course_code,
    course_title, lesson_id, title, question, objective, minutes, next_action}.
    ``lessons`` is an ordered map keyed by course/lesson, with the same link
    fields plus school_id, school_title, phase, encountered, last_session_date,
    needs_review, capitalized mastery (initially ``Unassessed``), and nullable
    mastery_date and evidence_type. Unstarted phase is ``up-next``.
    The latest_assessment summary is {date, result, assistance} or null.
    Evidence and mastery_evidence labels are {urn, title, type} or null.
    ``courses`` maps authored course IDs to {school_id, code, title, done, total}.
    For named paths, ``queue`` orders lesson keys for the board, keeping
    unchosen paths behind the active sequences without changing lesson order.
    Schools with parallel ``tracks`` expose independent next lessons and coverage;
    their configured lesson keys reference the existing course lessons.
    ``today`` is an ISO date; ``activity`` maps ISO dates to counts (including
    project sessions) from Monday 52 weeks ago through today, oldest first.
    Future dates are omitted.
    All text is plain text; consumers must escape it when rendering HTML.
    """
    today = today or date.today()
    fields = (
        "course_id", "course_code", "course_title", "lesson_id", "title", "question", "objective", "minutes",
    )
    lessons: dict[str, dict[str, Any]] = {}
    courses: dict[str, dict[str, Any]] = {}
    schools = []
    school_entries = repo.curriculum.schools if repo.curriculum else ()
    school_courses = _school_courses(repo)
    milestones = _milestone_keys(repo)
    materials = _materials(repo)
    latest: dict[str, Session] = {}
    latest_assessments: dict[str, Session] = {}
    latest_mastery: dict[str, Session] = {}
    by_school: dict[str, Session] = {}
    counts: Counter[date] = Counter()
    seen: set[str] = set()

    for school in school_entries:
        for entry, course in school_courses[school.id]:
            courses[course.id] = {
                "school_id": school.id, "code": entry.code, "title": course.title,
                "done": 0, "total": len(course.lessons),
            }
            for lesson in course.lessons:
                lessons[f"{course.id}/{lesson.id}"] = {
                    "school_id": school.id, "school_title": school.title,
                    "course_id": course.id, "course_code": entry.code,
                    "course_title": course.title, "lesson_id": lesson.id, "title": lesson.title,
                    "question": lesson.question, "objective": lesson.objective, "minutes": lesson.minutes,
                }

    for session in sorted(sessions, key=_order):
        if session.id in seen or (session.lesson not in lessons and session.lesson not in milestones):
            continue
        seen.add(session.id)
        counts[session.timestamp.date()] += 1
        if session.lesson not in lessons:
            continue
        latest[session.lesson] = session
        by_school[lessons[session.lesson]["school_id"]] = session
        if session.assessment:
            latest_assessments[session.lesson] = session
            if session.assessment.level:
                latest_mastery[session.lesson] = session

    def material_label(session: Session | None) -> dict[str, str] | None:
        if session and session.evidence is not None and session.evidence in materials:
            urn = session.evidence
            return {"urn": urn, "title": materials[urn], "type": urn.split(":", 1)[0]}
        return None

    def local_date(session: Session | None) -> str | None:
        return session.timestamp.date().isoformat() if session else None

    for key, card in lessons.items():
        last = latest.get(key)
        assessed = latest_assessments.get(key)
        assessed_result = assessed.assessment if assessed else None
        demonstrated = latest_mastery.get(key)
        level = demonstrated.assessment.level if demonstrated and demonstrated.assessment else None
        proof = material_label(demonstrated)
        phase = last.phase if last else "up-next"
        if phase == "done":
            courses[card["course_id"]]["done"] += 1
        card.update(
            phase=phase, encountered=last is not None, last_session_date=local_date(last),
            evidence=material_label(last),
            latest_assessment={
                "date": local_date(assessed), "result": assessed_result.result,
                "assistance": assessed_result.assistance,
            } if assessed_result else None,
            mastery=level.capitalize() if level else "Unassessed",
            mastery_date=local_date(demonstrated),
            evidence_type=(proof["type"] if proof else "observation") if level else None,
            mastery_evidence=proof,
            needs_review=phase == "review" or (
                assessed_result is not None
                and (assessed_result.result != "met" or assessed_result.assistance != "independent")
            ),
        )

    queue, electives = [], []
    for school in school_entries:
        entries = school_courses[school.id]
        last = by_school.get(school.id)
        # Finish the current course, then its path. An elective is opt-in:
        # after it, return to unfinished main work rather than another elective.
        keys = {course.id: [f"{course.id}/{lesson.id}" for lesson in course.lessons]
                for _, course in entries if course.lessons}
        current_path, main_path = [], []
        for index, (_, group) in enumerate(school.paths):
            ids = [entry.id for entry in group if entry.id in keys]
            # Each path has its own bookmark. An elective must not erase
            # where the learner stopped in the main sequence.
            bookmark = max(
                (latest[key] for course_id in ids for key in keys[course_id] if key in latest),
                key=_order, default=None,
            )
            if bookmark is not None and bookmark is last:
                target = current_path
            else:
                target = main_path if index == 0 else electives
            active = lessons[bookmark.lesson]["course_id"] if bookmark else school.start
            if active in ids:
                pos = ids.index(active)
                ids = ids[pos:] + ids[:pos]
                if bookmark:
                    current = keys[active]
                    start = current.index(bookmark.lesson)
                    keys[active] = current[start:] + current[:start]
            for course_id in ids:
                target.extend(keys[course_id])
        candidates = current_path + main_path
        queue_offset = len(queue)
        queue.extend(candidates)
        next_key = next((key for key in candidates if lessons[key]["phase"] != "done"), None)

        next_lesson = None
        if next_key is not None:
            card = lessons[next_key]
            next_lesson = {field: card[field] for field in fields}
            next_lesson["next_action"] = (
                latest[next_key].next_action if next_key in latest else card["objective"]
            )
        tracks = []
        for track in school.tracks:
            track_keys = [key for key in track.lessons if key in lessons]
            unfinished = [key for key in track_keys if lessons[key]["phase"] != "done"]
            in_progress = [key for key in unfinished if key in latest]
            next_key = (max(in_progress, key=lambda key: _order(latest[key]))
                        if in_progress else next(iter(unfinished), None))
            upcoming = None
            if next_key is not None:
                card = lessons[next_key]
                upcoming = {field: card[field] for field in fields}
                upcoming["next_action"] = latest[next_key].next_action if next_key in latest else card["objective"]
                upcoming["phase"] = card["phase"]
            tracks.append({
                "id": track.id, "title": track.title, "description": track.description,
                "lessons": track_keys, "done": len(track_keys) - len(unfinished), "total": len(track_keys),
                "next": upcoming,
                "last_session_date": local_date(max(
                    (latest[key] for key in track_keys if key in latest), key=_order, default=None,
                )),
            })
        if tracks:
            track_queues = []
            for track in tracks:
                ordered = track["lessons"]
                if upcoming := track["next"]:
                    pos = ordered.index(f'{upcoming["course_id"]}/{upcoming["lesson_id"]}')
                    ordered = ordered[pos:] + ordered[:pos]
                track_queues.append(ordered)
            parallel = [key for group in zip_longest(*track_queues) for key in group if key is not None]
            tracked = set(parallel)
            # Keep other schools and opt-in material in their existing positions.
            queue[queue_offset:] = parallel + [key for key in candidates if key not in tracked]
            electives = [key for key in electives if key not in tracked]
        schools.append({
            "id": school.id, "title": school.title, "last_session_date": local_date(last),
            "next": next_lesson,
            **({"tracks": tracks} if school.tracks else {}),
        })

    start = today - timedelta(weeks=52, days=today.weekday())
    activity = {
        day.isoformat(): counts[day]
        for day in (start + timedelta(days=offset) for offset in range((today - start).days + 1))
    }
    return {
        "schools": schools, "courses": courses, "lessons": lessons,
        **({"queue": queue + electives} if any(s.tracks or (s.courses and s.courses[0].path) for s in school_entries) else {}),
        "today": today.isoformat(), "activity": activity,
    }
