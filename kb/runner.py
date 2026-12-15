"""Project stage execution, explainable content-addressed caching, and test runner."""

from __future__ import annotations

import datetime
import hashlib
import json
import os
import shutil
import subprocess
import sys
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from kb.loader import load_repository
from kb.paths import RepoPaths
from kb.schemas import Project, StageSpec

_CHUNK_SIZE = 1024 * 1024  # 1 MiB streaming SHA-256 chunks
_IGNORED_DIR_NAMES = frozenset(
    {
        "__pycache__",
        ".pytest_cache",
        ".ipynb_checkpoints",
        ".mypy_cache",
        ".ruff_cache",
        ".git",
        ".venv",
    }
)
_IGNORED_FILE_SUFFIXES = frozenset({".pyc", ".pyo"})
_IGNORED_FILE_NAMES = frozenset({".DS_Store", "Thumbs.db"})


class RunnerError(RuntimeError):
    """Raised when a project, stage, or configuration cannot be executed."""


class StageExecutionError(RunnerError):
    """Raised when a stage command fails or omits declared outputs."""


@dataclass(frozen=True)
class StageCacheStatus:
    """Inspection result explaining whether a stage is fresh, stale, or uncached."""

    stage: str
    state: str  # "fresh" | "stale" | "uncached"
    cacheable: bool
    reasons: list[str]
    fingerprint: str
    inputs: dict[str, str | None]
    missing_inputs: list[str]
    outputs_present: dict[str, bool]
    env_hash: str | None
    is_isolated_env: bool
    cached_at: str | None = None
    last_duration_seconds: float | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "stage": self.stage,
            "state": self.state,
            "cacheable": self.cacheable,
            "reasons": self.reasons,
            "fingerprint": self.fingerprint,
            "missing_inputs": self.missing_inputs,
            "outputs_present": self.outputs_present,
            "is_isolated_env": self.is_isolated_env,
            "cached_at": self.cached_at,
            "last_duration_seconds": self.last_duration_seconds,
        }


@dataclass(frozen=True)
class StageRunResult:
    """Outcome of running, skipping, or planning a single stage."""

    stage: str
    action: str  # "ran" | "skipped" | "would_run" | "failed"
    reasons: list[str]
    duration_seconds: float = 0.0
    saved_seconds: float | None = None
    fingerprint: str = ""
    returncode: int = 0

    def to_dict(self) -> dict[str, Any]:
        return {
            "stage": self.stage,
            "action": self.action,
            "reasons": self.reasons,
            "duration_seconds": round(self.duration_seconds, 4),
            "saved_seconds": round(self.saved_seconds, 4) if self.saved_seconds is not None else None,
            "fingerprint": self.fingerprint,
            "returncode": self.returncode,
        }


@dataclass(frozen=True)
class ProjectTestResult:
    """Outcome of executing a project's test suite."""

    project_id: str
    passed: bool
    returncode: int
    duration_seconds: float
    cmd: list[str]
    is_isolated_env: bool
    output: str = field(default="", repr=False)

    def to_dict(self) -> dict[str, Any]:
        return {
            "project_id": self.project_id,
            "passed": self.passed,
            "returncode": self.returncode,
            "duration_seconds": round(self.duration_seconds, 4),
            "cmd": self.cmd,
            "is_isolated_env": self.is_isolated_env,
        }


def _hash_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        while chunk := fh.read(_CHUNK_SIZE):
            h.update(chunk)
    return f"sha256:{h.hexdigest()}"


def _expand_path_hashes(
    project_dir: Path,
    rel_paths: tuple[str, ...],
) -> tuple[dict[str, str | None], list[str]]:
    """Expand declared file/directory paths into sorted {posix_rel_path: sha256|None}."""
    hashes: dict[str, str | None] = {}
    missing: list[str] = []

    for raw_rel in rel_paths:
        norm_rel = raw_rel.strip().replace("\\", "/").rstrip("/")
        target = project_dir / norm_rel
        if not target.exists():
            hashes[norm_rel] = None
            missing.append(norm_rel)
            continue

        if target.is_file():
            hashes[norm_rel] = _hash_file(target)
            continue

        # Directory: hash all non-ignored files deterministically
        dir_files: list[Path] = []
        for dirpath, dirnames, filenames in os.walk(target):
            dirnames[:] = sorted(d for d in dirnames if d not in _IGNORED_DIR_NAMES)
            for fname in sorted(filenames):
                if fname in _IGNORED_FILE_NAMES:
                    continue
                fpath = Path(dirpath) / fname
                if fpath.suffix.lower() in _IGNORED_FILE_SUFFIXES:
                    continue
                dir_files.append(fpath)

        if not dir_files:
            hashes[f"{norm_rel}/"] = "sha256:empty-dir"
        else:
            for fpath in dir_files:
                rel_posix = fpath.relative_to(project_dir).as_posix()
                hashes[rel_posix] = _hash_file(fpath)

    return dict(sorted(hashes.items())), missing


def _compute_env_hash(root: Path, project_dir: Path) -> tuple[str | None, bool]:
    """Return (env_hash, is_isolated_env) for a project."""
    proj_pyproject = project_dir / "pyproject.toml"
    if proj_pyproject.is_file():
        proj_lock = project_dir / "uv.lock"
        target = proj_lock if proj_lock.is_file() else proj_pyproject
        return _hash_file(target), True

    root_lock = root / "uv.lock"
    root_pyproject = root / "pyproject.toml"
    if root_lock.is_file():
        return _hash_file(root_lock), False
    if root_pyproject.is_file():
        return _hash_file(root_pyproject), False
    return None, False


def _compute_fingerprint(
    stage: StageSpec,
    inputs: dict[str, str | None],
    upstream_fingerprints: dict[str, str],
    env_hash: str | None,
    include_env_in_fingerprint: bool,
) -> str:
    payload: dict[str, Any] = {
        "stage": stage.name,
        "cmd": list(stage.cmd),
        "inputs": inputs,
        "upstream": {dep: upstream_fingerprints.get(dep, "") for dep in sorted(stage.depends_on)},
    }
    if include_env_in_fingerprint:
        payload["env_hash"] = env_hash
    raw = json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(raw).hexdigest()


def _manifest_path(project_dir: Path, stage_name: str) -> Path:
    return project_dir / "outputs" / ".cache" / f"{stage_name}.json"


def _load_manifest(path: Path) -> dict[str, Any] | None:
    if not path.is_file():
        return None
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None
    return data if isinstance(data, dict) else None


def _write_manifest_atomic(path: Path, data: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = path.with_suffix(f".{os.getpid()}.tmp")
    tmp_path.write_text(json.dumps(data, indent=2, sort_keys=True), encoding="utf-8")
    os.replace(tmp_path, path)


def _git_provenance(root: Path) -> tuple[str | None, bool | None]:
    """Best-effort short git commit and dirty state for run provenance."""
    try:
        commit_proc = subprocess.run(
            ["git", "rev-parse", "--short", "HEAD"],
            cwd=root,
            capture_output=True,
            text=True,
            timeout=5,
            check=False,
        )
        if commit_proc.returncode != 0:
            return None, None
        commit = commit_proc.stdout.strip() or None
        status_proc = subprocess.run(
            ["git", "status", "--porcelain"],
            cwd=root,
            capture_output=True,
            text=True,
            timeout=5,
            check=False,
        )
        dirty = bool(status_proc.stdout.strip()) if status_proc.returncode == 0 else None
        return commit, dirty
    except (OSError, subprocess.SubprocessError):
        return None, None


def get_project(root: Path, project_id: str) -> Project:
    """Locate a project manifest by ID or raise RunnerError."""
    repo = load_repository(root)
    for proj in repo.projects:
        if proj.id == project_id:
            return proj
    available = ", ".join(p.id for p in repo.projects) or "(none)"
    raise RunnerError(f"Project '{project_id}' not found. Available projects: {available}.")


def topological_sort_stages(
    project: Project,
    target_stage: str | None = None,
) -> list[StageSpec]:
    """Order project stages (or the dependency closure of *target_stage*) topologically."""
    if not project.stages:
        return []

    if target_stage is not None:
        if target_stage not in project.stages:
            known = ", ".join(project.stages.keys())
            raise RunnerError(
                f"Stage '{target_stage}' not found in project '{project.id}'. Available: {known}."
            )
        selected: set[str] = set()
        stack = [target_stage]
        while stack:
            name = stack.pop()
            if name in selected:
                continue
            selected.add(name)
            for dep in project.stages[name].depends_on:
                if dep not in project.stages:
                    raise RunnerError(
                        f"Stage '{name}' depends on undefined stage '{dep}'."
                    )
                stack.append(dep)
        stage_names = [name for name in project.stages if name in selected]
    else:
        stage_names = list(project.stages.keys())

    # Validate dependencies exist
    for name in stage_names:
        for dep in project.stages[name].depends_on:
            if dep not in project.stages:
                raise RunnerError(f"Stage '{name}' depends on undefined stage '{dep}'.")

    # Deterministic DFS topological sort preserving manifest declaration order
    visited: dict[str, int] = {}  # 0=unvisited, 1=visiting, 2=done
    ordered: list[StageSpec] = []

    def visit(name: str, trail: list[str]) -> None:
        state = visited.get(name, 0)
        if state == 2:
            return
        if state == 1:
            idx = trail.index(name)
            cycle = " -> ".join(trail[idx:] + [name])
            raise RunnerError(f"Cyclic stage dependencies in '{project.id}': {cycle}.")
        visited[name] = 1
        trail.append(name)
        for dep in project.stages[name].depends_on:
            visit(dep, trail)
        trail.pop()
        visited[name] = 2
        ordered.append(project.stages[name])

    for name in stage_names:
        visit(name, [])

    return ordered


def _diff_hash_maps(
    old_map: dict[str, Any],
    new_map: dict[str, str | None],
) -> list[str]:
    changed: list[str] = []
    all_keys = sorted(set(old_map.keys()) | set(new_map.keys()))
    for key in all_keys:
        if old_map.get(key) != new_map.get(key):
            changed.append(key)
    return changed


def inspect_stage_cache(
    root: Path,
    project: Project,
    stage: StageSpec,
    *,
    upstream_fingerprints: dict[str, str],
    strict_env: bool = False,
) -> StageCacheStatus:
    """Evaluate cache freshness for one stage and explain every staleness reason."""
    project_dir = (root / project.dir_path).resolve()
    env_hash, is_isolated = _compute_env_hash(root.resolve(), project_dir)
    include_env = is_isolated or strict_env

    input_hashes, missing_inputs = _expand_path_hashes(project_dir, stage.inputs)
    output_hashes, missing_outputs = _expand_path_hashes(project_dir, stage.outputs)
    outputs_present = {
        rel.strip().replace("\\", "/").rstrip("/"): (
            project_dir / rel.strip().replace("\\", "/").rstrip("/")
        ).exists()
        for rel in stage.outputs
    }

    fingerprint = _compute_fingerprint(
        stage,
        input_hashes,
        upstream_fingerprints,
        env_hash,
        include_env_in_fingerprint=include_env,
    )

    manifest = _load_manifest(_manifest_path(project_dir, stage.name))
    cached_at = str(manifest.get("started_at")) if manifest and manifest.get("started_at") else None
    last_dur_raw = manifest.get("duration_seconds") if manifest else None
    last_duration = float(last_dur_raw) if isinstance(last_dur_raw, (int, float)) else None

    # Hybrid model: stages without declared inputs always execute on `kb run`
    if not stage.inputs:
        return StageCacheStatus(
            stage=stage.name,
            state="uncached",
            cacheable=False,
            reasons=["no inputs declared (always runs on kb run)"],
            fingerprint=fingerprint,
            inputs=input_hashes,
            missing_inputs=missing_inputs,
            outputs_present=outputs_present,
            env_hash=env_hash,
            is_isolated_env=is_isolated,
            cached_at=cached_at,
            last_duration_seconds=last_duration,
        )

    reasons: list[str] = []
    if manifest is None:
        reasons.append("no cache manifest")
    else:
        if manifest.get("status") != "success":
            reasons.append(f"previous run status was '{manifest.get('status')}'")
        if list(manifest.get("cmd") or []) != list(stage.cmd):
            reasons.append("cmd changed")
        if include_env and manifest.get("env_hash") != env_hash:
            reasons.append("environment lockfile changed")

        old_upstream = manifest.get("upstream") or {}
        for dep in stage.depends_on:
            if old_upstream.get(dep) != upstream_fingerprints.get(dep):
                reasons.append(f"upstream stage changed: {dep}")

        changed_inputs = _diff_hash_maps(manifest.get("inputs") or {}, input_hashes)
        if changed_inputs:
            preview = ", ".join(changed_inputs[:4])
            if len(changed_inputs) > 4:
                preview += f" (+{len(changed_inputs) - 4} more)"
            reasons.append(f"inputs changed: {preview}")

        if missing_outputs:
            reasons.append(f"outputs missing: {', '.join(missing_outputs)}")
        else:
            changed_outputs = _diff_hash_maps(manifest.get("outputs") or {}, output_hashes)
            if changed_outputs:
                preview = ", ".join(changed_outputs[:4])
                if len(changed_outputs) > 4:
                    preview += f" (+{len(changed_outputs) - 4} more)"
                reasons.append(f"outputs modified: {preview}")

    if missing_inputs:
        reasons.append(f"inputs missing: {', '.join(missing_inputs)}")

    state = "fresh" if not reasons else "stale"
    return StageCacheStatus(
        stage=stage.name,
        state=state,
        cacheable=True,
        reasons=reasons,
        fingerprint=fingerprint,
        inputs=input_hashes,
        missing_inputs=missing_inputs,
        outputs_present=outputs_present,
        env_hash=env_hash,
        is_isolated_env=is_isolated,
        cached_at=cached_at,
        last_duration_seconds=last_duration,
    )


def inspect_project_cache(
    root: Path,
    project_id: str,
    *,
    strict_env: bool = False,
) -> list[StageCacheStatus]:
    """Inspect cache freshness for every stage of a project without executing anything."""
    project = get_project(root, project_id)
    stages = topological_sort_stages(project)
    upstream_fps: dict[str, str] = {}
    statuses: list[StageCacheStatus] = []

    for stage in stages:
        st = inspect_stage_cache(
            root,
            project,
            stage,
            upstream_fingerprints=upstream_fps,
            strict_env=strict_env,
        )
        statuses.append(st)
        upstream_fps[stage.name] = st.fingerprint
    return statuses


def _build_subprocess_command(
    project_dir: Path,
    cmd: tuple[str, ...],
    *,
    is_isolated_env: bool,
) -> tuple[list[str], dict[str, str]]:
    """Build subprocess argv and environment respecting shared-vs-isolated execution."""
    env = os.environ.copy()
    src_dir = project_dir / "src"
    if src_dir.is_dir():
        existing_pp = env.get("PYTHONPATH", "")
        env["PYTHONPATH"] = (
            f"{src_dir}{os.pathsep}{existing_pp}" if existing_pp else str(src_dir)
        )

    if is_isolated_env:
        return ["uv", "run", "--project", str(project_dir), *cmd], env

    argv = list(cmd)
    if argv and argv[0] in {"python", "python3"}:
        argv[0] = sys.executable
    elif argv and argv[0] == "pytest":
        argv = [sys.executable, "-m", "pytest", *argv[1:]]
    return argv, env


def run_project(
    root: Path,
    project_id: str,
    *,
    stage: str | None = None,
    force: bool = False,
    dry_run: bool = False,
    strict_env: bool = False,
    quiet: bool = False,
) -> list[StageRunResult]:
    """Execute project stages in topological order using hybrid content-addressed caching."""
    root = root.resolve()
    project = get_project(root, project_id)
    project_dir = (root / project.dir_path).resolve()
    stages = topological_sort_stages(project, target_stage=stage)

    if not stages:
        return []

    upstream_fps: dict[str, str] = {}
    results: list[StageRunResult] = []

    for spec in stages:
        status = inspect_stage_cache(
            root,
            project,
            spec,
            upstream_fingerprints=upstream_fps,
            strict_env=strict_env,
        )

        should_run = force or status.state != "fresh"
        reasons = ["forced"] if force else list(status.reasons)

        if not should_run:
            upstream_fps[spec.name] = status.fingerprint
            results.append(
                StageRunResult(
                    stage=spec.name,
                    action="skipped",
                    reasons=["cached"],
                    duration_seconds=0.0,
                    saved_seconds=status.last_duration_seconds,
                    fingerprint=status.fingerprint,
                )
            )
            if not quiet:
                saved = (
                    f", saved {status.last_duration_seconds:.2f}s"
                    if status.last_duration_seconds is not None
                    else ""
                )
                cached_when = status.cached_at or "previous run"
                print(f"[SKIP] {spec.name} (cached {cached_when}{saved})")
            continue

        if dry_run:
            upstream_fps[spec.name] = status.fingerprint
            results.append(
                StageRunResult(
                    stage=spec.name,
                    action="would_run",
                    reasons=reasons,
                    fingerprint=status.fingerprint,
                )
            )
            if not quiet:
                print(f"[PLAN] {spec.name} ({'; '.join(reasons)})")
            continue

        if status.missing_inputs:
            raise StageExecutionError(
                f"Stage '{spec.name}' cannot run because declared input(s) are missing: "
                f"{', '.join(status.missing_inputs)}."
            )

        if not quiet:
            print(f"[RUN ] {spec.name} ({'; '.join(reasons)})")

        argv, env = _build_subprocess_command(
            project_dir,
            spec.cmd,
            is_isolated_env=status.is_isolated_env,
        )
        started_at = datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds")
        t0 = time.perf_counter()
        proc = subprocess.run(
            argv,
            cwd=project_dir,
            env=env,
            capture_output=quiet,
            text=True,
            check=False,
        )
        duration = time.perf_counter() - t0
        git_commit, git_dirty = _git_provenance(root)

        if proc.returncode != 0:
            fail_manifest = {
                "stage": spec.name,
                "status": "failed",
                "returncode": proc.returncode,
                "fingerprint": status.fingerprint,
                "cmd": list(spec.cmd),
                "env_hash": status.env_hash,
                "is_isolated_env": status.is_isolated_env,
                "inputs": status.inputs,
                "upstream": {dep: upstream_fps.get(dep, "") for dep in sorted(spec.depends_on)},
                "outputs": {},
                "git_commit": git_commit,
                "git_dirty": git_dirty,
                "started_at": started_at,
                "duration_seconds": round(duration, 4),
            }
            _write_manifest_atomic(_manifest_path(project_dir, spec.name), fail_manifest)
            stderr_tail = (proc.stderr or "").strip() if quiet else ""
            detail = f"\n{stderr_tail}" if stderr_tail else ""
            raise StageExecutionError(
                f"Stage '{spec.name}' failed with exit code {proc.returncode}.{detail}"
            )

        # Verify all declared outputs now exist and hash them
        output_hashes, missing_outputs = _expand_path_hashes(project_dir, spec.outputs)
        if missing_outputs:
            fail_manifest = {
                "stage": spec.name,
                "status": "missing-outputs",
                "returncode": 0,
                "fingerprint": status.fingerprint,
                "cmd": list(spec.cmd),
                "env_hash": status.env_hash,
                "is_isolated_env": status.is_isolated_env,
                "inputs": status.inputs,
                "upstream": {dep: upstream_fps.get(dep, "") for dep in sorted(spec.depends_on)},
                "outputs": output_hashes,
                "git_commit": git_commit,
                "git_dirty": git_dirty,
                "started_at": started_at,
                "duration_seconds": round(duration, 4),
            }
            _write_manifest_atomic(_manifest_path(project_dir, spec.name), fail_manifest)
            raise StageExecutionError(
                f"Stage '{spec.name}' exited 0 but did not produce declared output(s): "
                f"{', '.join(missing_outputs)}."
            )

        # Recompute final fingerprint from verified inputs
        final_manifest = {
            "stage": spec.name,
            "status": "success",
            "returncode": 0,
            "fingerprint": status.fingerprint,
            "cmd": list(spec.cmd),
            "env_hash": status.env_hash,
            "is_isolated_env": status.is_isolated_env,
            "inputs": status.inputs,
            "upstream": {dep: upstream_fps.get(dep, "") for dep in sorted(spec.depends_on)},
            "outputs": output_hashes,
            "git_commit": git_commit,
            "git_dirty": git_dirty,
            "started_at": started_at,
            "duration_seconds": round(duration, 4),
        }
        _write_manifest_atomic(_manifest_path(project_dir, spec.name), final_manifest)
        upstream_fps[spec.name] = status.fingerprint
        results.append(
            StageRunResult(
                stage=spec.name,
                action="ran",
                reasons=reasons,
                duration_seconds=duration,
                fingerprint=status.fingerprint,
                returncode=0,
            )
        )
        if not quiet:
            print(f"[DONE] {spec.name} ({duration:.2f}s)")

    return results


def clean_project_cache(
    root: Path,
    project_id: str,
    *,
    manifests_only: bool = False,
) -> dict[str, Any]:
    """Delete cached outputs (or only .cache manifests) for a project."""
    root = root.resolve()
    project = get_project(root, project_id)
    project_dir = (root / project.dir_path).resolve()
    outputs_dir = project_dir / "outputs"
    target = outputs_dir / ".cache" if manifests_only else outputs_dir

    removed_files = 0
    if target.exists():
        removed_files = sum(1 for p in target.rglob("*") if p.is_file())
        shutil.rmtree(target)

    paths = RepoPaths(root)
    return {
        "project_id": project.id,
        "target": paths.rel(target) if target.parent.exists() else f"{project.dir_path}/outputs",
        "manifests_only": manifests_only,
        "removed_files": removed_files,
    }


def run_project_tests(
    root: Path,
    project_id: str | None = None,
    *,
    run_all: bool = False,
    quiet: bool = False,
) -> list[ProjectTestResult]:
    """Run tests for one project or all projects that have not opted out."""
    root = root.resolve()
    if run_all:
        repo = load_repository(root)
        targets = list(repo.projects)
    elif project_id is not None:
        targets = [get_project(root, project_id)]
    else:
        raise RunnerError("Specify a project ID or pass --all.")

    results: list[ProjectTestResult] = []
    for proj in targets:
        cmd = proj.test_cmd
        if cmd is None:
            message = f"Project '{proj.id}' has tests disabled (test: false in project.yaml)."
            if not run_all:
                raise RunnerError(message)
            if not quiet:
                print(f"[SKIP] {message}")
            continue
        project_dir = (root / proj.dir_path).resolve()
        _, is_isolated = _compute_env_hash(root, project_dir)
        argv, env = _build_subprocess_command(
            project_dir,
            cmd,
            is_isolated_env=is_isolated,
        )
        if not quiet:
            env_label = "isolated" if is_isolated else "shared"
            print(f"[TEST] {proj.id} ({env_label} env): {' '.join(cmd)}")

        t0 = time.perf_counter()
        proc = subprocess.run(
            argv,
            cwd=project_dir,
            env=env,
            capture_output=quiet,
            text=True,
            check=False,
        )
        duration = time.perf_counter() - t0
        combined_output = ""
        if quiet:
            combined_output = ((proc.stdout or "") + "\n" + (proc.stderr or "")).strip()

        results.append(
            ProjectTestResult(
                project_id=proj.id,
                passed=(proc.returncode == 0),
                returncode=proc.returncode,
                duration_seconds=duration,
                cmd=list(cmd),
                is_isolated_env=is_isolated,
                output=combined_output,
            )
        )
    return results
