"""Repository root discovery and canonical path helpers."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class RepoPaths:
    """Canonical locations inside a knowledge repository."""

    root: Path

    @property
    def notes_dir(self) -> Path:
        return self.root / "notes"

    @property
    def collections_dir(self) -> Path:
        return self.root / "collections"

    @property
    def projects_dir(self) -> Path:
        return self.root / "projects"

    @property
    def references_file(self) -> Path:
        return self.root / "references.bib"

    @property
    def site_config_file(self) -> Path:
        return self.root / "site.yaml"

    @property
    def curriculum_file(self) -> Path:
        return self.root / "curriculum.yaml"

    @property
    def build_dir(self) -> Path:
        return self.root / "build"

    @property
    def index_db(self) -> Path:
        return self.build_dir / "index.db"

    @property
    def site_dir(self) -> Path:
        return self.build_dir / "site"

    @property
    def quarto_stage_dir(self) -> Path:
        return self.build_dir / "quarto-stage"

    def rel(self, path: Path) -> str:
        """Return a deterministic POSIX repo-relative path string."""
        return path.resolve().relative_to(self.root.resolve()).as_posix()


def find_repo_root(start: Path | None = None) -> Path:
    """Locate the repository root by walking upward from *start* (default: cwd)."""
    current = (start or Path.cwd()).resolve()
    if current.is_file():
        current = current.parent

    for candidate in (current, *current.parents):
        if (candidate / "pyproject.toml").is_file() and (
            (candidate / "kb").is_dir()
            or (candidate / "notes").is_dir()
            or (candidate / "projects").is_dir()
        ):
            return candidate
        if (candidate / "notes").is_dir() and (candidate / "collections").is_dir():
            return candidate

    return current
