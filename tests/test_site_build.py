import json
import io
import shutil
from pathlib import Path

import pytest
import yaml

from kb.site_build import SiteBuild
from kb.presenter import _invoke_quarto
from kb.site_build import paint


def write(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def build(root, inputs, calls, *, fail=False, full=False):
    cache = SiteBuild(root / "build", full=full, quiet=True)

    def render(stage, **kwargs):
        config = yaml.safe_load((stage / "_quarto.yml").read_text())
        targets = config["project"]["render"]
        calls.append(targets)
        for target in targets:
            write(root / "build/site" / Path(target).with_suffix(".html"), (stage / target).read_text())
        if fail:
            raise RuntimeError("render failed")

    with cache as stage:
        write(stage / "_quarto.yml", yaml.safe_dump({
            "project": {"render": ["index.qmd", "notes/*/index.*", "projects/*/index.qmd"]},
        }))
        for name, content in inputs.items():
            write(stage / name, content)
        cache.render(render)
    cache.commit()
    return cache


def test_noop_and_body_edit_preserve_other_html_and_input_mtimes(tmp_path):
    inputs = {"index.qmd": "Home", "notes/one/index.qmd": "One", "notes/two/index.ipynb": "Two"}
    calls = []
    first = build(tmp_path, inputs, calls)
    assert (first.rebuilt, first.reused) == (3, 0)
    unchanged = tmp_path / "build/site/notes/two/index.html"
    staged = tmp_path / "build/quarto-stage/notes/two/index.ipynb"
    before = (unchanged.stat().st_mtime_ns, staged.stat().st_mtime_ns)
    noop = build(tmp_path, inputs, calls)
    assert (noop.rebuilt, noop.reused) == (0, 3)
    assert len(calls) == 1
    inputs["notes/one/index.qmd"] = "Edited body"
    edit = build(tmp_path, inputs, calls)
    assert calls[-1] == ["notes/one/index.qmd"]
    assert (edit.rebuilt, edit.reused) == (1, 2)
    assert (unchanged.stat().st_mtime_ns, staged.stat().st_mtime_ns) == before
    assert (tmp_path / "build/site/notes/one/index.html").read_text() == "Edited body"


def test_shared_assets_project_outputs_and_deleted_pages(tmp_path):
    inputs = {
        "index.qmd": "Home", "notes/one/index.qmd": "One",
        "projects/demo/index.qmd": "Report", "projects/demo/outputs/result.md": "Result",
        "assets/theme.html": "Theme",
    }
    calls = []
    build(tmp_path, inputs, calls)
    inputs["projects/demo/outputs/result.md"] = "New result"
    build(tmp_path, inputs, calls)
    assert calls[-1] == ["projects/demo/index.qmd"]
    inputs["assets/theme.html"] = "Updated theme"
    assert build(tmp_path, inputs, calls).rebuilt == 3
    del inputs["notes/one/index.qmd"]
    build(tmp_path, inputs, calls)
    assert not (tmp_path / "build/site/notes/one/index.html").exists()
    assert not (tmp_path / "build/quarto-stage/notes/one/index.qmd").exists()
    (tmp_path / "build/site/projects/demo/index.html").unlink()
    build(tmp_path, inputs, calls)
    assert calls[-1] == ["projects/demo/index.qmd"]


def test_failed_render_invalidates_cache_and_full_rebuild_recovers(tmp_path):
    inputs = {"index.qmd": "Home", "notes/one/index.qmd": "One"}
    calls = []
    build(tmp_path, inputs, calls)
    inputs["notes/one/index.qmd"] = "Edited"
    with pytest.raises(RuntimeError, match="render failed"):
        build(tmp_path, inputs, calls, fail=True)
    assert not (tmp_path / "build/site-manifest.json").exists()
    assert build(tmp_path, inputs, calls).rebuilt == 2
    assert build(tmp_path, inputs, calls, full=True).rebuilt == 2
    manifest = json.loads((tmp_path / "build/site-manifest.json").read_text())
    assert set(manifest["pages"]) == set(inputs)


def test_live_progress_separates_colored_warnings_and_respects_no_color(tmp_path, monkeypatch):
    class Terminal(io.StringIO):
        def isatty(self):
            return True

    class Process:
        stdout = iter(["[1/2] index.qmd\n", "WARN: Missing link\n", "[2/2] notes/index.qmd\n"])

        def __enter__(self):
            return self

        def __exit__(self, *exc):
            pass

        def wait(self):
            return 0

    terminal = Terminal()
    monkeypatch.setattr("sys.stderr", terminal)
    monkeypatch.setattr("kb.presenter.shutil.which", lambda _: "quarto")
    monkeypatch.setattr("kb.presenter.subprocess.Popen", lambda *args, **kwargs: Process())
    monkeypatch.delenv("NO_COLOR", raising=False)
    monkeypatch.setenv("TERM", "xterm-256color")
    _invoke_quarto(tmp_path)
    output = terminal.getvalue()
    assert "\x1b[36m" in output and "\x1b[33mWARN:" in output
    assert "index.qmd\n\x1b[33mWARN:" in output
    monkeypatch.setenv("NO_COLOR", "")
    assert paint("plain", "green") == "plain"
    monkeypatch.delenv("NO_COLOR")
    monkeypatch.setenv("TERM", "dumb")
    assert paint("plain", "green") == "plain"


@pytest.mark.skipif(shutil.which("quarto") is None, reason="Quarto CLI not installed")
def test_real_quarto_partial_render_preserves_other_pages(tmp_path, capsys):
    inputs = {"index.qmd": "# Home\n", "notes/one/index.qmd": "# One\n", "notes/two/index.qmd": "# Two\n"}

    def render():
        cache = SiteBuild(tmp_path / "build")
        with cache as stage:
            write(stage / "_quarto.yml", yaml.safe_dump({
                "project": {"type": "website", "output-dir": "../site", "render": ["index.qmd", "notes/*/index.qmd"]},
                "website": {"title": "Test", "navbar": {"left": ["index.qmd", "notes/one/index.qmd", "notes/two/index.qmd"]}},
            }))
            for name, body in inputs.items():
                write(stage / name, body)
            cache.render(_invoke_quarto)
        cache.commit()
        return cache

    assert render().rebuilt == 3
    preserved = tmp_path / "build/site/notes/two/index.html"
    before = preserved.read_bytes(), preserved.stat().st_mtime_ns
    inputs["notes/one/index.qmd"] += "\nChanged body marker.\n"
    assert render().rebuilt == 1
    assert (preserved.read_bytes(), preserved.stat().st_mtime_ns) == before
    assert "Changed body marker" in (tmp_path / "build/site/notes/one/index.html").read_text()
    assert "notes/two/index.html" in (tmp_path / "build/site/index.html").read_text()
    assert render().reused == 3
    progress = capsys.readouterr().err
    assert "1/1" in progress and "reused" in progress and "━" in progress
