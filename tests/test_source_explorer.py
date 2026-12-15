import json
import re
from pathlib import Path

from kb.guide import GUIDE_CSS, GUIDE_JS, GUIDE_MARKUP
from kb.loader import load_repository
from kb.presenter import link_public_project_files
from kb.source_explorer import (
    collect_public_project_files,
    render_source_explorer_html,
    write_project_source_explorer,
)


def _write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def _make_repo(tmp_path: Path) -> Path:
    _write(
        tmp_path / ".gitignore",
        "*.log\n"
        "!important.log\n"
        "projects/*/outputs/\n"
        "projects/*/data/raw/\n"
        "secret_notes/\n",
    )
    _write(
        tmp_path / "projects/demo/project.yaml",
        "id: demo\ntitle: Demo Project\nsummary: Demo\n",
    )
    _write(tmp_path / "projects/demo/.gitignore", "local_only.txt\n")
    _write(tmp_path / "projects/demo/src/demo/core.py", "def hi():\n    return '</script>'\n")
    _write(tmp_path / "projects/demo/src/demo/__pycache__/core.cpython-313.pyc", "junk")
    _write(tmp_path / "projects/demo/outputs/metrics.json", '{"a": 1}\n')
    _write(tmp_path / "projects/demo/data/raw/huge.csv", "1,2,3\n")
    _write(tmp_path / "projects/demo/data/fixture.csv", "x,y\n1,2\n")
    _write(tmp_path / "projects/demo/debug.log", "ignored log\n")
    _write(tmp_path / "projects/demo/important.log", "kept via negation\n")
    _write(tmp_path / "projects/demo/local_only.txt", "ignored by project gitignore\n")
    _write(tmp_path / "projects/demo/.env", "API_KEY=supersecret\n")
    _write(tmp_path / "projects/demo/secret_notes/private.md", "nope\n")
    (tmp_path / "projects/demo/blob.bin").write_bytes(b"\x00\x01\x02binary")
    return tmp_path


def test_collect_public_files_respects_gitignore_and_hard_ignores(tmp_path: Path) -> None:
    root = _make_repo(tmp_path)
    proj = load_repository(root).projects[0]

    files = collect_public_project_files(root, proj)
    by_path = {f.rel_path: f for f in files}

    assert "project.yaml" in by_path
    assert "src/demo/core.py" in by_path
    assert "data/fixture.csv" in by_path
    assert "important.log" in by_path
    assert "blob.bin" in by_path

    # Gitignored & private files must never be exposed
    for forbidden in (
        "outputs/metrics.json",
        "data/raw/huge.csv",
        "debug.log",
        "local_only.txt",
        ".env",
        "secret_notes/private.md",
        "src/demo/__pycache__/core.cpython-313.pyc",
    ):
        assert forbidden not in by_path

    # Binary file metadata is kept without dumping raw bytes
    assert by_path["blob.bin"].content is None
    assert by_path["blob.bin"].language == "binary"
    assert by_path["blob.bin"].notice is not None


def test_notebooks_are_tagged_for_cell_rendering_and_labels_say_projects(tmp_path: Path) -> None:
    root = _make_repo(tmp_path)
    nb_data = {
        "nbformat": 4,
        "nbformat_minor": 5,
        "metadata": {"kernelspec": {"language": "python"}},
        "cells": [
            {"cell_type": "markdown", "metadata": {}, "source": ["# Exploration\n", "Quick check."]},
            {
                "cell_type": "code",
                "execution_count": 1,
                "metadata": {},
                "source": ["print(1 + 1)\n"],
                "outputs": [{"output_type": "stream", "name": "stdout", "text": ["2\n"]}],
            },
        ],
    }
    _write(root / "projects/demo/notebooks/scratch.ipynb", json.dumps(nb_data))
    proj = load_repository(root).projects[0]

    files = collect_public_project_files(root, proj)
    nb_file = next(f for f in files if f.rel_path == "notebooks/scratch.ipynb")
    assert nb_file.language == "notebook"
    assert nb_file.content is not None

    html_text = render_source_explorer_html(proj, files)
    assert '<link rel="icon" href="../../assets/favicon.svg" type="image/svg+xml" />' in html_text
    assert "All Projects" in html_text
    assert "Back to Project" in html_text
    assert "function renderNotebook" in html_text
    assert "color-scheme: light;" in html_text
    assert ':root[data-theme="dark"]' in html_text
    assert 'id="themeToggleBtn"' in html_text
    assert 'aria-label="Switch to dark mode"' in html_text
    assert "kb-color-scheme" in html_text
    assert "quarto-color-scheme" in html_text
    assert 'placeholder="Filter files..."' in html_text
    assert "treeMeta" not in html_text
    assert "public file(s)" not in html_text
    assert 'id="copyStatus" class="copy-status" role="status"' in html_text
    assert 'copyStatus.textContent = "Copied!"' in html_text
    assert "copyBtn.textContent =" not in html_text


def test_source_explorer_embeds_shared_guide_with_theme_anchor(tmp_path: Path) -> None:
    root = _make_repo(tmp_path)
    project = load_repository(root).projects[0]
    out_file = root / "build/site/projects/demo/source.html"
    write_project_source_explorer(root, project, out_file)

    head, body = out_file.read_text(encoding="utf-8").split("<body>", 1)
    assert head.count(GUIDE_CSS) == 1
    assert body.count(GUIDE_MARKUP) == 1
    assert body.count(GUIDE_JS) == 1
    anchor = re.search(r'<button id="themeToggleBtn"[^>]*\sdata-kb-guide-anchor\b', body)
    assert anchor is not None
    assert anchor.start() < body.index(GUIDE_MARKUP) < body.index(GUIDE_JS)


def test_source_explorer_html_safely_embeds_json_with_script_close(tmp_path: Path) -> None:
    root = _make_repo(tmp_path)
    proj = load_repository(root).projects[0]
    out_file = tmp_path / "build/site/projects/demo/source.html"

    files = write_project_source_explorer(root, proj, out_file)
    html_text = out_file.read_text(encoding="utf-8")

    # Ensure raw </script> from core.py did not leak unescaped inside the JSON script block
    m = re.search(
        r'<script type="application/json" id="source-data">(.*?)</script>',
        html_text,
        re.DOTALL,
    )
    assert m is not None
    embedded = json.loads(m.group(1))
    assert embedded["projectId"] == "demo"
    assert len(embedded["files"]) == len(files)
    core_entry = next(item for item in embedded["files"] if item["path"] == "src/demo/core.py")
    assert "</script>" in core_entry["content"]
    # Also verify render_source_explorer_html matches written file
    assert render_source_explorer_html(proj, files) == html_text


def test_link_public_project_files_rewrites_public_paths_only() -> None:
    public_paths = {"src/svd_exploration/svd.py", "tests/test_svd.py"}
    md = (
        "Code lives in `src/svd_exploration/svd.py` and [the solver](src/svd_exploration/svd.py#L42).\n"
        "Verified by `tests/test_svd.py`.\n"
        "Generated `outputs/metrics.json` is gitignored and stays plain code.\n"
        "External [Quarto](https://quarto.org) and image ![plot](outputs/figures/spectrum.svg) stay untouched.\n"
        "```python\n"
        "path = 'src/svd_exploration/svd.py'\n"
        "```\n"
    )
    rewritten = link_public_project_files(md, public_paths)
    assert '[`src/svd_exploration/svd.py`](source.html#src/svd_exploration/svd.py){target="_blank"}' in rewritten
    assert '[the solver](source.html#src/svd_exploration/svd.py:L42){target="_blank"}' in rewritten
    assert '[`tests/test_svd.py`](source.html#tests/test_svd.py){target="_blank"}' in rewritten
    assert "`outputs/metrics.json`" in rewritten
    assert "source.html#outputs/metrics.json" not in rewritten
    assert "[Quarto](https://quarto.org)" in rewritten
    assert "![plot](outputs/figures/spectrum.svg)" in rewritten
    assert "path = 'src/svd_exploration/svd.py'" in rewritten


def test_markdown_preview_toggle_targets_md_only_not_qmd(tmp_path: Path) -> None:
    root = _make_repo(tmp_path)
    _write(root / "projects/demo/README.md", "# Demo\n\nSee [`project.yaml`](./project.yaml).\n")
    _write(root / "projects/demo/report.qmd", "---\ntitle: Demo\n---\n\n# Report\n")
    proj = load_repository(root).projects[0]

    files = collect_public_project_files(root, proj)
    by_path = {f.rel_path: f for f in files}
    assert by_path["README.md"].language == "markdown"
    assert by_path["report.qmd"].language == "markdown"

    html_text = render_source_explorer_html(proj, files)
    assert 'id="previewToggle"' in html_text
    assert 'id="previewToggleInput" type="checkbox" role="switch"' in html_text
    assert "function renderMarkdownPreview" in html_text
    assert r"return Boolean(f && /\.md$/i.test(f.path));" in html_text
