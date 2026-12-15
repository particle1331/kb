import json
from datetime import datetime

import pytest

from kb.learning import Session, load_sessions, project_learning, project_progress, record_session
from kb.loader import RepositoryData
from kb.paths import RepoPaths
from kb.schemas import (
    Collection,
    CourseEntry,
    Curriculum,
    Lesson,
    Project,
    ProjectMilestone,
    ProjectRoadmap,
    School,
)


@pytest.fixture
def repo(tmp_path):
    def milestone(id, *, depends_on=(), lesson=None):
        return ProjectMilestone(
            id=id, title=id.title(), mode="study", objective=f"Explore {id}.", body="Instructions.",
            file_path=f"projects/simulation/milestones/{id}.md", depends_on=depends_on, lesson=lesson,
        )

    return RepositoryData(
        paths=RepoPaths(tmp_path),
        curriculum=Curriculum("curriculum.yaml", (
            School("math", "Math", "Build models.", courses=(CourseEntry("simulation", "ML101"),)),
        )),
        collections=[
            Collection("simulation", "Simulation", "", "collections/simulation.yaml", lessons=(
                Lesson("model", "Model", "Predict the model output."),
            )),
        ],
        projects=[
            Project(
                "simulation", "Simulation", "", "projects/simulation", "projects/simulation/project.yaml",
                roadmap=ProjectRoadmap(milestones=(
                    milestone("compare", depends_on=("model",)),
                    milestone("model", lesson="simulation/model"),
                    milestone("report"),
                )),
            ),
            Project("plain", "Plain", "", "projects/plain", "projects/plain/project.yaml"),
        ],
    )


def test_clean_start_and_project_without_roadmap(repo):
    project, plain = repo.projects
    assert project_progress(repo, project) == {
        "milestones": {
            "compare": {"state": "not-started", "next_action": None},
            "model": {"state": "up-next", "next_action": None},
            "report": {"state": "not-started", "next_action": None},
        },
        "next_milestone": "model", "done": 0, "total": 3,
    }
    assert project_progress(repo, plain) == {
        "milestones": {}, "next_milestone": None, "done": 0, "total": 0,
    }


def test_shared_log_keeps_project_progress_separate_from_linked_lesson(repo):
    project, _ = repo.projects
    arguments = {
        "outcome": "private project outcome", "next_action": "Try a larger sample.",
        "phase": "done", "evidence": project.urn, "session_id": "project-work",
        "assessment": {
            "result": "met", "assistance": "independent", "level": "applied",
            "task": "private task", "evidence": "private observed result",
        },
    }
    saved = record_session(repo, "project:simulation/model", **arguments)
    assert record_session(repo, "project:simulation/model", **arguments) == saved
    assert load_sessions(repo) == ([saved], [])

    today = saved.timestamp.date()
    school_only = project_learning(repo, [], today=today)
    with_project = project_learning(repo, [saved], today=today)
    with_project["activity"][today.isoformat()] -= 1
    assert with_project == school_only  # Only the activity count changes.
    assert school_only["lessons"]["simulation/model"]["mastery"] == "Unassessed"

    course = record_session(repo, "simulation/model", outcome="Tried it.", next_action="Check.")
    sessions, diagnostics = load_sessions(repo)
    assert not diagnostics and sessions == [saved, course]
    logs = sorted((repo.paths.root / "learning/sessions").glob("*.jsonl"))
    assert [json.loads(line)["lesson"] for log in logs for line in log.read_text().splitlines()] == [
        "project:simulation/model", "simulation/model",
    ]

    progress = project_progress(repo, project)
    assert progress == {
        "milestones": {
            "compare": {"state": "up-next", "next_action": None},
            "model": {"state": "done", "next_action": "Try a larger sample."},
            "report": {"state": "not-started", "next_action": None},
        },
        "next_milestone": "compare", "done": 1, "total": 3,
    }
    assert project_progress(repo, project, sessions) == progress


@pytest.mark.parametrize("target", [
    "project:simulation/missing", "project:missing/model", "project:plain/model",
])
def test_unknown_project_milestone_cannot_be_logged(repo, target):
    with pytest.raises(ValueError, match="Unknown project milestone"):
        record_session(repo, target, outcome="Tried it.", next_action="Check.")
    assert not (repo.paths.root / "learning/sessions").exists()


def test_no_curriculum_needed_and_dependencies_do_not_prevent_logging(repo):
    repo.curriculum = None
    project, _ = repo.projects
    saved = record_session(repo, "project:simulation/compare", outcome="Explored.", next_action="Continue.")
    sessions, diagnostics = load_sessions(repo)
    assert not diagnostics and sessions == [saved]
    progress = project_progress(repo, project, sessions)
    assert progress["milestones"]["compare"] == {"state": "underway", "next_action": "Continue."}
    assert progress["next_milestone"] == "model"
    today = saved.timestamp.date()
    learning = project_learning(repo, sessions, today=today)
    assert learning["schools"] == [] and learning["courses"] == learning["lessons"] == {}
    assert learning["activity"][today.isoformat()] == 1


def test_resume_uses_latest_eligible_work_and_reopening_blocks_dependents(repo):
    project, _ = repo.projects

    def entry(day, milestone, phase, action):
        return Session(
            f"session-{day}", datetime.fromisoformat(f"2025-01-{day:02d}T12:00:00Z"),
            f"project:simulation/{milestone}", "Private outcome.", action, phase,
        )

    sessions = [
        entry(1, "compare", "working", "Run more comparisons."),
        entry(2, "model", "done", "Check the fit if revisiting."),
        entry(3, "compare", "review", "Recheck the baseline."),
        entry(4, "report", "working", "Draft results."),
        entry(5, "report", "done", "Proofread later."),
        entry(6, "model", "review", "Try the other model."),
        entry(7, "compare", "working", "Compare the other model."),
        entry(8, "model", "done", "Fit confirmed."),
        entry(9, "compare", "done", "Comparison confirmed."),
    ]

    def progress(count):
        return project_progress(repo, project, sessions=reversed(sessions[:count]))

    assert [progress(n)["next_milestone"] for n in range(1, 10)] == [
        "model", "compare", "compare", "report", "compare", "model", "model", "compare", None,
    ]
    assert progress(1)["milestones"]["compare"] == {
        "state": "underway", "next_action": "Run more comparisons.",
    }
    assert progress(5)["milestones"]["compare"] == {
        "state": "review", "next_action": "Recheck the baseline.",
    }
    assert progress(6)["milestones"]["model"] == {"state": "review", "next_action": "Try the other model."}
    assert [progress(n)["done"] for n in range(5, 10)] == [2, 1, 1, 2, 3]
