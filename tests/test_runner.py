import json
from pathlib import Path

import pytest

from kb.cli import main
from kb.runner import (
    RunnerError,
    StageExecutionError,
    _build_subprocess_command,
    _compute_env_hash,
    clean_project_cache,
    inspect_project_cache,
    run_project,
    run_project_tests,
)


def _write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def _make_pipeline_repo(tmp_path: Path) -> Path:
    _write(tmp_path / "pyproject.toml", "[project]\nname='demo'\nversion='0.1.0'\n")
    _write(
        tmp_path / "projects/demo-lab/project.yaml",
        "id: demo-lab\n"
        "title: Demo Lab\n"
        "summary: Test pipeline\n"
        "stages:\n"
        "  step-a:\n"
        "    cmd: ['python', '-m', 'demo_lab.steps', 'a']\n"
        "    inputs:\n"
        "      - src/demo_lab/\n"
        "      - data.txt\n"
        "    outputs:\n"
        "      - outputs/a.txt\n"
        "  step-b:\n"
        "    depends_on: [step-a]\n"
        "    cmd: ['python', '-m', 'demo_lab.steps', 'b']\n"
        "    inputs:\n"
        "      - src/demo_lab/\n"
        "      - outputs/a.txt\n"
        "    outputs:\n"
        "      - outputs/metrics.json\n"
        "  always-step:\n"
        "    depends_on: [step-b]\n"
        "    cmd: ['python', '-m', 'demo_lab.steps', 'c']\n"
        "    outputs:\n"
        "      - outputs/c.txt\n"
        "test:\n"
        "  cmd: ['pytest']\n",
    )
    _write(tmp_path / "projects/demo-lab/data.txt", "hello\n")
    _write(tmp_path / "projects/demo-lab/src/demo_lab/__init__.py", "")
    _write(
        tmp_path / "projects/demo-lab/src/demo_lab/helper.py",
        "FACTOR = 2\n",
    )
    _write(
        tmp_path / "projects/demo-lab/src/demo_lab/steps.py",
        "import json, sys\n"
        "from pathlib import Path\n"
        "from demo_lab.helper import FACTOR\n"
        "out = Path('outputs')\n"
        "out.mkdir(parents=True, exist_ok=True)\n"
        "mode = sys.argv[1]\n"
        "if mode == 'a':\n"
        "    val = Path('data.txt').read_text(encoding='utf-8').strip()\n"
        "    (out / 'a.txt').write_text(f'{val}:{FACTOR}', encoding='utf-8')\n"
        "elif mode == 'b':\n"
        "    aval = (out / 'a.txt').read_text(encoding='utf-8')\n"
        "    (out / 'metrics.json').write_text(json.dumps({'result': aval}), encoding='utf-8')\n"
        "elif mode == 'c':\n"
        "    count_file = out / 'c.txt'\n"
        "    n = int(count_file.read_text(encoding='utf-8')) + 1 if count_file.exists() else 1\n"
        "    count_file.write_text(str(n), encoding='utf-8')\n",
    )
    _write(
        tmp_path / "projects/demo-lab/tests/test_helper.py",
        "from demo_lab.helper import FACTOR\n\n"
        "def test_factor() -> None:\n"
        "    assert FACTOR == 2\n",
    )
    return tmp_path


def test_hybrid_caching_skip_invalidate_and_force(tmp_path: Path) -> None:
    root = _make_pipeline_repo(tmp_path)

    # 1. Initial run executes all 3 stages
    res1 = run_project(root, "demo-lab", quiet=True)
    assert [(r.stage, r.action) for r in res1] == [
        ("step-a", "ran"),
        ("step-b", "ran"),
        ("always-step", "ran"),
    ]
    assert (root / "projects/demo-lab/outputs/c.txt").read_text(encoding="utf-8") == "1"

    # 2. Second run skips cached stages (step-a, step-b), but always runs uncached always-step
    res2 = run_project(root, "demo-lab", quiet=True)
    assert [(r.stage, r.action) for r in res2] == [
        ("step-a", "skipped"),
        ("step-b", "skipped"),
        ("always-step", "ran"),
    ]
    assert (root / "projects/demo-lab/outputs/c.txt").read_text(encoding="utf-8") == "2"

    # 3. Editing a helper invalidates both stages. Change the file size too so
    # CPython cannot reuse timestamp-based bytecode from the same second.
    _write(root / "projects/demo-lab/src/demo_lab/helper.py", "FACTOR = 50\n")
    statuses = {s.stage: s for s in inspect_project_cache(root, "demo-lab")}
    assert statuses["step-a"].state == "stale"
    assert any("helper.py" in reason for reason in statuses["step-a"].reasons)
    assert statuses["always-step"].state == "uncached"

    res3 = run_project(root, "demo-lab", stage="step-b", quiet=True)
    assert [(r.stage, r.action) for r in res3] == [
        ("step-a", "ran"),
        ("step-b", "ran"),
    ]
    metrics = json.loads((root / "projects/demo-lab/outputs/metrics.json").read_text(encoding="utf-8"))
    assert metrics == {"result": "hello:50"}

    # 4. Tampering with an output invalidates only step-b
    _write(root / "projects/demo-lab/outputs/metrics.json", '{"tampered": true}')
    statuses_after_tamper = {s.stage: s for s in inspect_project_cache(root, "demo-lab")}
    assert statuses_after_tamper["step-a"].state == "fresh"
    assert statuses_after_tamper["step-b"].state == "stale"
    assert any("outputs modified" in r for r in statuses_after_tamper["step-b"].reasons)

    res4 = run_project(root, "demo-lab", stage="step-b", quiet=True)
    assert [(r.stage, r.action) for r in res4] == [
        ("step-a", "skipped"),
        ("step-b", "ran"),
    ]

    # 5. --force re-runs even when fresh
    res5 = run_project(root, "demo-lab", stage="step-a", force=True, quiet=True)
    assert [(r.stage, r.action, r.reasons) for r in res5] == [("step-a", "ran", ["forced"])]


def test_dry_run_and_cache_clean(tmp_path: Path) -> None:
    root = _make_pipeline_repo(tmp_path)
    plan = run_project(root, "demo-lab", dry_run=True, quiet=True)
    assert [r.action for r in plan] == ["would_run", "would_run", "would_run"]
    assert not (root / "projects/demo-lab/outputs").exists()

    run_project(root, "demo-lab", stage="step-a", quiet=True)
    # Clean manifests only keeps outputs/a.txt but invalidates cache
    cleaned_manifests = clean_project_cache(root, "demo-lab", manifests_only=True)
    assert cleaned_manifests["removed_files"] == 1
    assert (root / "projects/demo-lab/outputs/a.txt").is_file()
    assert inspect_project_cache(root, "demo-lab")[0].state == "stale"

    # Full clean deletes outputs/
    cleaned_all = clean_project_cache(root, "demo-lab", manifests_only=False)
    assert cleaned_all["removed_files"] >= 1
    assert not (root / "projects/demo-lab/outputs").exists()


def test_failed_stage_and_missing_outputs_are_not_cached_as_fresh(tmp_path: Path) -> None:
    _write(
        tmp_path / "projects/broken/project.yaml",
        "id: broken\n"
        "title: Broken\n"
        "summary: Fails\n"
        "stages:\n"
        "  crash:\n"
        "    cmd: ['python', '-c', 'import sys; sys.exit(3)']\n"
        "    inputs: [project.yaml]\n"
        "    outputs: [outputs/never.txt]\n"
        "  silent-omit:\n"
        "    cmd: ['python', '-c', 'pass']\n"
        "    inputs: [project.yaml]\n"
        "    outputs: [outputs/missing.txt]\n",
    )

    with pytest.raises(StageExecutionError, match="exit code 3"):
        run_project(tmp_path, "broken", stage="crash", quiet=True)
    st_crash = {s.stage: s for s in inspect_project_cache(tmp_path, "broken")}["crash"]
    assert st_crash.state == "stale"
    assert any("failed" in r for r in st_crash.reasons)

    with pytest.raises(StageExecutionError, match="did not produce declared output"):
        run_project(tmp_path, "broken", stage="silent-omit", quiet=True)
    st_omit = {s.stage: s for s in inspect_project_cache(tmp_path, "broken")}["silent-omit"]
    assert st_omit.state == "stale"


def test_isolated_pyproject_escape_hatch_detection(tmp_path: Path) -> None:
    root = _make_pipeline_repo(tmp_path)
    proj_dir = root / "projects/demo-lab"

    _, isolated_before = _compute_env_hash(root, proj_dir)
    assert isolated_before is False

    _write(proj_dir / "pyproject.toml", "[project]\nname='isolated'\nversion='0.1.0'\n")
    _, isolated_after = _compute_env_hash(root, proj_dir)
    assert isolated_after is True

    argv, _ = _build_subprocess_command(
        proj_dir, ("python", "-m", "demo_lab.steps"), is_isolated_env=True
    )
    assert argv[:4] == ["uv", "run", "--project", str(proj_dir)]


def test_project_test_runner_and_cli_json(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    root = _make_pipeline_repo(tmp_path)
    results = run_project_tests(root, "demo-lab", quiet=True)
    assert len(results) == 1 and results[0].passed is True

    assert main(["--root", str(root), "run", "demo-lab", "--stage", "step-b", "--json"]) == 0
    run_payload = json.loads(capsys.readouterr().out)
    assert run_payload["ok"] is True
    assert [s["action"] for s in run_payload["stages"]] == ["ran", "ran"]

    assert main(["--root", str(root), "cache", "status", "demo-lab", "--json"]) == 0
    cache_payload = json.loads(capsys.readouterr().out)
    states = {s["stage"]: s["state"] for s in cache_payload["stages"]}
    assert states == {"step-a": "fresh", "step-b": "fresh", "always-step": "uncached"}

    assert main(["--root", str(root), "test", "--all", "--json"]) == 0
    test_payload = json.loads(capsys.readouterr().out)
    assert test_payload["ok"] is True

    with pytest.raises(RunnerError):
        run_project(root, "nonexistent-project", quiet=True)
