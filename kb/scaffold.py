"""Scaffolding helpers for `kb new note|collection|project`."""

from __future__ import annotations

import datetime
import json
from pathlib import Path

import yaml

from kb.loader import load_repository
from kb.paths import RepoPaths
from kb.schemas import (
    COLLECTION_IMPORTANCE_MAX,
    COLLECTION_IMPORTANCE_MIN,
    is_valid_slug,
)


class ScaffoldError(ValueError):
    """Raised when scaffolding inputs are invalid or conflict with existing artifacts."""


def _slug_to_title(slug: str) -> str:
    return " ".join(part.capitalize() for part in slug.split("-"))


def _slug_to_pkg(slug: str) -> str:
    pkg = slug.replace("-", "_")
    if pkg[0].isdigit():
        pkg = f"p_{pkg}"
    return pkg


def _today_iso() -> str:
    return datetime.date.today().isoformat()


def create_note(
    root: Path,
    note_id: str,
    *,
    title: str | None = None,
    topic: str | None = None,
    subdir: str | None = None,
    as_qmd: bool = False,
) -> Path:
    """Scaffold a new Quarto note (.ipynb by default, or .qmd when *as_qmd* is True).

    Enforces the strict 1-level folder convention: ``notes/<topic>/<id>.<ext>``.
    Supports passing ``topic/id`` shorthand in *note_id* or explicit ``topic`` / ``subdir``.
    """
    resolved_topic = (topic or subdir or "").strip().strip("/\\")
    raw_id = note_id.strip()
    if "/" in raw_id or "\\" in raw_id:
        parts = [p for p in raw_id.replace("\\", "/").split("/") if p]
        if len(parts) != 2:
            raise ScaffoldError(
                f"Invalid note path '{note_id}': expected '<topic>/<id>' (1 folder deep)."
            )
        if resolved_topic and resolved_topic != parts[0]:
            raise ScaffoldError(
                f"Conflicting topics '{resolved_topic}' and '{parts[0]}'."
            )
        resolved_topic, raw_id = parts[0], parts[1]

    if not resolved_topic:
        raise ScaffoldError(
            "Notes require a 1-level topic folder under notes/<topic>/. "
            "Pass --topic <topic> or use '<topic>/<id>'."
        )
    if "/" in resolved_topic or "\\" in resolved_topic:
        raise ScaffoldError(
            f"Topic '{resolved_topic}' must be a single folder name (notes/<topic>/, max 1 level deep)."
        )
    if resolved_topic == "assets" or not is_valid_slug(resolved_topic):
        raise ScaffoldError(
            f"Invalid topic folder '{resolved_topic}': must be lowercase kebab-case (and not 'assets')."
        )
    if not is_valid_slug(raw_id):
        raise ScaffoldError(f"Invalid note id '{raw_id}': must be lowercase kebab-case.")

    paths = RepoPaths(root.resolve())
    repo = load_repository(paths.root)
    existing = {n.id: n.file_path for n in repo.notes}
    if raw_id in existing:
        raise ScaffoldError(f"Note id '{raw_id}' already exists at {existing[raw_id]}.")

    ext = ".qmd" if as_qmd else ".ipynb"
    target_dir = paths.notes_dir / resolved_topic
    target_path = target_dir / f"{raw_id}{ext}"
    if target_path.exists():
        raise ScaffoldError(f"File already exists: {paths.rel(target_path)}")

    resolved_title = title.strip() if title and title.strip() else _slug_to_title(raw_id)
    today = _today_iso()

    frontmatter = (
        "---\n"
        f"id: {raw_id}\n"
        f"title: {resolved_title}\n"
        "status: draft\n"
        'summary: ""\n'
        "tags: []\n"
        "prerequisites: []\n"
        "related: []\n"
        "references: []\n"
        f"created: {today}\n"
        f"updated: {today}\n"
        "---"
    )

    target_dir.mkdir(parents=True, exist_ok=True)
    if as_qmd:
        content = (
            f"{frontmatter}\n\n"
            "## Overview\n\n"
            "## Key Ideas\n\n"
            "## Notes & Open Questions\n"
        )
        target_path.write_text(content, encoding="utf-8")
    else:
        notebook = {
            "cells": [
                {
                    "cell_type": "raw",
                    "metadata": {},
                    "source": [line + "\n" for line in frontmatter.splitlines()[:-1]] + ["---"],
                },
                {
                    "cell_type": "code",
                    "execution_count": None,
                    "metadata": {},
                    "outputs": [],
                    "source": [
                        "#| echo: false\n",
                        "%config InlineBackend.figure_format = 'svg'",
                    ],
                },
                {
                    "cell_type": "markdown",
                    "metadata": {},
                    "source": [
                        "## Overview\n",
                        "\n",
                        "## Key Ideas\n",
                    ],
                },
                {
                    "cell_type": "code",
                    "execution_count": None,
                    "metadata": {},
                    "outputs": [],
                    "source": [
                        "# Runnable code snippet\n",
                    ],
                },
            ],
            "metadata": {
                "kernelspec": {
                    "display_name": "Python 3",
                    "language": "python",
                    "name": "python3",
                },
                "language_info": {"name": "python"},
            },
            "nbformat": 4,
            "nbformat_minor": 5,
        }
        target_path.write_text(json.dumps(notebook, indent=1) + "\n", encoding="utf-8")
    return target_path


def create_collection(
    root: Path,
    collection_id: str,
    *,
    title: str | None = None,
    description: str | None = None,
    overview: str | None = None,
    importance: int | None = None,
) -> Path:
    """Scaffold a new ordered collection YAML manifest."""
    if not is_valid_slug(collection_id):
        raise ScaffoldError(f"Invalid collection id '{collection_id}': must be lowercase kebab-case.")
    if importance is not None and (
        isinstance(importance, bool)
        or not isinstance(importance, int)
        or not (COLLECTION_IMPORTANCE_MIN <= importance <= COLLECTION_IMPORTANCE_MAX)
    ):
        raise ScaffoldError(
            f"Invalid collection importance '{importance}': must be an integer from "
            f"{COLLECTION_IMPORTANCE_MIN} to {COLLECTION_IMPORTANCE_MAX}."
        )

    paths = RepoPaths(root.resolve())
    repo = load_repository(paths.root)
    existing = {c.id: c.file_path for c in repo.collections}
    if collection_id in existing:
        raise ScaffoldError(
            f"Collection id '{collection_id}' already exists at {existing[collection_id]}."
        )

    target_path = paths.collections_dir / f"{collection_id}.yaml"
    if target_path.exists():
        raise ScaffoldError(f"File already exists: {paths.rel(target_path)}")

    resolved_title = title.strip() if title and title.strip() else _slug_to_title(collection_id)
    resolved_desc = (
        description.strip()
        if description and description.strip()
        else f"Ordered study path for {resolved_title}."
    )
    resolved_overview = overview.strip() if overview and overview.strip() else ""
    overview_block = (
        "overview: |\n"
        + "\n".join(f"  {line}" if line else "" for line in resolved_overview.splitlines())
        + "\n"
        if resolved_overview
        else 'overview: ""\n'
    )
    importance_line = f"importance: {importance}\n" if importance is not None else ""

    content = (
        f"id: {collection_id}\n"
        f"title: {resolved_title}\n"
        f"description: {resolved_desc}\n"
        f"{overview_block}"
        "status: draft\n"
        f"{importance_line}"
        "tags: []\n"
        "items: []\n"
    )

    paths.collections_dir.mkdir(parents=True, exist_ok=True)
    target_path.write_text(content, encoding="utf-8")
    return target_path


def create_project(
    root: Path,
    project_id: str,
    *,
    title: str | None = None,
    summary: str | None = None,
    roadmap: bool = False,
    language: str | None = None,
) -> Path:
    """Scaffold either a guided project or the existing Python experiment template."""
    if not is_valid_slug(project_id):
        raise ScaffoldError(f"Invalid project id '{project_id}': must be lowercase kebab-case.")
    if language is not None and (not roadmap or not language.strip()):
        raise ScaffoldError("--language requires --roadmap and a non-empty language label.")

    paths = RepoPaths(root.resolve())
    repo = load_repository(paths.root)
    existing = {p.id: p.file_path for p in repo.projects}
    if project_id in existing:
        raise ScaffoldError(f"Project id '{project_id}' already exists at {existing[project_id]}.")

    project_dir = paths.projects_dir / project_id
    if project_dir.exists():
        raise ScaffoldError(f"Directory already exists: {paths.rel(project_dir)}")

    resolved_title = title.strip() if title and title.strip() else _slug_to_title(project_id)
    resolved_summary = (
        summary.strip()
        if summary and summary.strip()
        else (
            f"Guided engineering study of {resolved_title}." if roadmap
            else f"Computational exploration and experiments for {resolved_title}."
        )
    )
    if roadmap:
        milestones = project_dir / "milestones"
        milestones.mkdir(parents=True)
        manifest = {
            "id": project_id, "title": resolved_title, "summary": resolved_summary, "status": "idea", "featured": False,
            **({"language": language.strip()} if language is not None else {}),
            "presentation": {"entry": "report.qmd"},
            "test": False,
        }
        (project_dir / "project.yaml").write_text(
            yaml.safe_dump(manifest, sort_keys=False, allow_unicode=True), encoding="utf-8",
        )
        (project_dir / "roadmap.yaml").write_text(
            "milestones:\n"
            "  - id: architecture\n"
            "    title: Trace one example through the system\n"
            "    mode: study\n"
            "    objective: Identify the components, inputs and outputs of one operation.\n",
            encoding="utf-8",
        )
        (milestones / "architecture.md").write_text(
            "Choose a small input and trace it through the reference implementation. "
            "Draw the boundaries between components before looking at how each component works.\n",
            encoding="utf-8",
        )
        (project_dir / "README.md").write_text(
            f"# {resolved_title}\n\n"
            "Edit `roadmap.yaml` and the matching files under `milestones/` to plan study, "
            "reconstruction, and extensions. This project starts without executable stages or tests.\n\n"
            f"- `kb show {project_id} --no-open`\n"
            f"- `kb learn next --project {project_id}`\n",
            encoding="utf-8",
        )
        title_yaml = yaml.safe_dump({"title": resolved_title}, allow_unicode=True)
        (project_dir / "report.qmd").write_text(
            f"---\n{title_yaml}toc: true\n---\n\n## Overview\n\n{resolved_summary}\n",
            encoding="utf-8",
        )
        return project_dir
    pkg = _slug_to_pkg(project_id)

    src_pkg_dir = project_dir / "src" / pkg
    tests_dir = project_dir / "tests"
    notebooks_dir = project_dir / "notebooks"
    data_dir = project_dir / "data"

    for directory in (src_pkg_dir, tests_dir, notebooks_dir, data_dir):
        directory.mkdir(parents=True, exist_ok=True)

    (project_dir / "project.yaml").write_text(
        f"id: {project_id}\n"
        f"title: {resolved_title}\n"
        f"summary: {resolved_summary}\n"
        "status: active\n"
        "featured: false\n"
        "tags: []\n"
        "notes: []\n"
        "references: []\n\n"
        "stages:\n"
        "  run:\n"
        "    description: Execute primary computation and write metrics\n"
        f'    cmd: ["python", "-m", "{pkg}.pipeline"]\n'
        "    inputs:\n"
        f"      - src/{pkg}/\n"
        "    outputs:\n"
        "      - outputs/metrics.json\n\n"
        "presentation:\n"
        "  entry: report.qmd\n"
        "  requires_stages: [run]\n"
        "  format: html\n\n"
        "test:\n"
        '  cmd: ["pytest"]\n',
        encoding="utf-8",
    )

    (src_pkg_dir / "__init__.py").write_text(
        f'"""Reusable computation modules for {resolved_title}."""\n',
        encoding="utf-8",
    )

    (src_pkg_dir / "pipeline.py").write_text(
        '"""Primary experiment entrypoint."""\n\n'
        "from __future__ import annotations\n\n"
        "import json\n"
        "from pathlib import Path\n\n\n"
        "def run_experiment() -> dict[str, object]:\n"
        '    return {"status": "ok"}\n\n\n'
        "def main() -> None:\n"
        '    out_dir = Path("outputs")\n'
        "    out_dir.mkdir(parents=True, exist_ok=True)\n"
        "    metrics = run_experiment()\n"
        '    (out_dir / "metrics.json").write_text(json.dumps(metrics, indent=2), encoding="utf-8")\n\n\n'
        'if __name__ == "__main__":\n'
        "    main()\n",
        encoding="utf-8",
    )

    (tests_dir / "test_smoke.py").write_text(
        f"from {pkg}.pipeline import run_experiment\n\n\n"
        "def test_run_experiment_smoke() -> None:\n"
        "    result = run_experiment()\n"
        '    assert result["status"] == "ok"\n',
        encoding="utf-8",
    )

    (notebooks_dir / ".gitkeep").write_text("", encoding="utf-8")
    (data_dir / ".gitkeep").write_text("", encoding="utf-8")

    (project_dir / "README.md").write_text(
        f"# {resolved_title}\n\n"
        f"{resolved_summary}\n\n"
        "## Pipeline Stages\n\n"
        "Defined in [`project.yaml`](./project.yaml):\n\n"
        f"1. **`run`** — executes `python -m {pkg}.pipeline` (inputs: `src/{pkg}/`, outputs: `outputs/metrics.json`).\n\n"
        "## Structure\n\n"
        f"- `src/{pkg}/` — reusable Python modules.\n"
        "- `tests/` — unit and numerical tests.\n"
        "- `notebooks/` — exploratory scratchpads.\n"
        "- `report.qmd` — self-contained technical report.\n\n"
        "## Commands\n\n"
        "```bash\n"
        f"kb run {project_id}\n"
        f"kb test {project_id}\n"
        f"kb show {project_id}\n"
        "```\n",
        encoding="utf-8",
    )

    (project_dir / "report.qmd").write_text(
        "---\n"
        f'title: "{resolved_title}"\n'
        "bibliography: ../../references.bib\n"
        "format:\n"
        "  html:\n"
        "    toc: true\n"
        "    code-fold: false\n"
        "---\n\n"
        "## Overview\n\n"
        f"{resolved_summary}\n\n"
        "## Problem Formulation\n\n"
        "## Mathematical Background\n\n"
        "## Method\n\n"
        "## Experiments & Results\n\n"
        "## Interpretation\n\n"
        "## References\n\n"
        "::: {#refs}\n:::\n",
        encoding="utf-8",
    )

    return project_dir
