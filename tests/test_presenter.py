import json
import re
import shutil
from pathlib import Path

import pytest

import yaml

from kb.cli import main
from kb.loader import load_repository
from kb.paths import RepoPaths
from kb.presenter import (
    PresentationError,
    _make_placeholder_qmd,
    _prepare_project_qmd,
    _stage_notes_and_collections,
    _write_hub_files,
    _write_site_scaffold,
    render_all_showcases,
    render_project_showcase,
    resolve_wikilinks_for_presentation,
)
from kb.runner import run_project
from kb.site_home import build_home_qmd
from kb.site_theme import render_importance_hexes_svg

HAS_QUARTO = shutil.which("quarto") is not None


def _write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def _make_showcase_repo(tmp_path: Path) -> Path:
    _write(
        tmp_path / "references.bib",
        "@book{strang2016linear,\n  title={Introduction to Linear Algebra},\n  author={Strang, Gilbert},\n  year={2016}\n}\n",
    )
    _write(
        tmp_path / "notes/math/svd.qmd",
        "---\nid: svd\ntitle: Singular Value Decomposition\nsummary: Optimal low-rank factorization.\n---\nBody.\n",
    )
    _write(
        tmp_path / "notes/linear-algebra/eigenvalues.ipynb",
        json.dumps(
            {
                "nbformat": 4,
                "nbformat_minor": 5,
                "metadata": {"kernelspec": {"language": "python"}},
                "cells": [
                    {
                        "cell_type": "raw",
                        "metadata": {},
                        "source": [
                            "---\n",
                            "id: eigenvalues\n",
                            "title: Eigenvalues\n",
                            "summary: Spectral directions.\n",
                            "---\n",
                        ],
                    },
                    {
                        "cell_type": "markdown",
                        "metadata": {},
                        "source": ["Generalizes to [[svd]].\n"],
                    },
                    {
                        "cell_type": "code",
                        "execution_count": 1,
                        "metadata": {},
                        "source": ["print('EIGEN_SAVED_OUTPUT_OK')\n"],
                        "outputs": [
                            {
                                "output_type": "stream",
                                "name": "stdout",
                                "text": ["EIGEN_SAVED_OUTPUT_OK\n"],
                            }
                        ],
                    },
                ],
            }
        ),
    )
    _write(
        tmp_path / "projects/alpha-lab/run.py",
        "from pathlib import Path\n"
        "Path('outputs').mkdir(exist_ok=True)\n"
        "Path('outputs/result.md').write_text('Metric: **42**\\n', encoding='utf-8')\n"
        "Path('outputs/thumb.svg').write_text(\n"
        "    '<svg xmlns=\"http://www.w3.org/2000/svg\" width=\"100\" height=\"60\">'\n"
        "    '<rect width=\"100\" height=\"60\" fill=\"#2563eb\"/></svg>',\n"
        "    encoding='utf-8',\n"
        ")\n",
    )
    _write(
        tmp_path / "projects/alpha-lab/project.yaml",
        "id: alpha-lab\n"
        "title: Alpha Lab\n"
        "summary: First showcase project with SVG thumbnail.\n"
        "status: active\n"
        "tags: [mathematics, linear-algebra]\n"
        "notes: [svd]\n"
        "references: [strang2016linear]\n"
        "stages:\n"
        "  compute:\n"
        "    cmd: ['python', 'run.py']\n"
        "    inputs: [run.py, input.txt]\n"
        "    outputs: [outputs/result.md, outputs/thumb.svg]\n"
        "presentation:\n"
        "  entry: report.qmd\n"
        "  requires_stages: [compute]\n"
        "  thumbnail: outputs/thumb.svg\n",
    )
    _write(tmp_path / "projects/alpha-lab/input.txt", "v1\n")
    _write(
        tmp_path / "projects/alpha-lab/report.qmd",
        "---\n"
        'title: "Alpha Lab"\n'
        "bibliography: ../../references.bib\n"
        "---\n\n"
        "Builds on [[svd]] and connects to [[project:beta-lab]] [@strang2016linear].\n\n"
        "{{< include outputs/result.md >}}\n",
    )
    # Second project whose stage has NOT been run yet (tests placeholder card in --all grid)
    _write(
        tmp_path / "projects/beta-lab/project.yaml",
        "id: beta-lab\n"
        "title: Beta Lab\n"
        "summary: Second project awaiting computation.\n"
        "status: idea\n"
        "tags: [optimization]\n"
        "stages:\n"
        "  train:\n"
        "    cmd: ['python', '-c', 'pass']\n"
        "    inputs: [project.yaml]\n"
        "    outputs: [outputs/model.json]\n"
        "presentation:\n"
        "  entry: report.qmd\n"
        "  requires_stages: [train]\n",
    )
    _write(tmp_path / "projects/beta-lab/report.qmd", "# Beta Lab\n")
    return tmp_path


def test_wikilink_resolution_preserves_code_and_math(tmp_path: Path) -> None:
    root = _make_showcase_repo(tmp_path)
    repo = load_repository(root)
    text = (
        "See [[svd]], [[svd|SVD]], and [[project:beta-lab]].\n"
        "Code `[[svd]]` and math $[[a, b]]$ stay untouched.\n"
    )
    out = resolve_wikilinks_for_presentation(text, repo, current_project_id="alpha-lab")
    assert "[Singular Value Decomposition](../../notes/svd/index.html)" in out
    assert "[SVD](../../notes/svd/index.html)" in out
    assert "[Beta Lab](../beta-lab/index.html)" in out
    assert "`[[svd]]`" in out
    assert "$[[a, b]]$" in out


def test_show_fails_cleanly_when_required_outputs_missing(tmp_path: Path) -> None:
    root = _make_showcase_repo(tmp_path)
    with pytest.raises(PresentationError, match="Required outputs are missing"):
        render_project_showcase(root, "alpha-lab", auto_run=False, quiet=True)


def test_home_curation_uses_site_yaml_and_latest_notes(tmp_path: Path) -> None:
    root = _make_showcase_repo(tmp_path)
    _write(
        root / "notes/math/older.qmd",
        "---\nid: older\ntitle: Older Note\ncreated: 2026-01-01\nupdated: 2026-01-02\n---\nOld.\n",
    )
    _write(
        root / "notes/math/newest.qmd",
        "---\nid: newest\ntitle: Newest Note\ncreated: 2026-02-01\nupdated: 2026-12-10\n---\nNew.\n",
    )
    _write(
        root / "notes/math/mid.qmd",
        "---\nid: mid\ntitle: Mid Note\ncreated: 2026-06-15\n---\nMid.\n",
    )
    _write(
        root / "collections/first-col.yaml",
        "id: first-col\ntitle: First Collection\ndescription: A.\nitems:\n  - ref: note:svd\n",
    )
    _write(
        root / "collections/second-col.yaml",
        "id: second-col\ntitle: Second Collection\ndescription: B.\nitems:\n  - ref: note:newest\n",
    )
    _write(
        root / "site.yaml",
        "title: atlas\n"
        "home:\n"
        "  title: atlas knowledge base\n"
        "  description: |-\n"
        "    connected personal knowledge base[^fn]\n"
        "\n"
        "    [^fn]: native quarto footnote.\n"
        "  projects: [beta-lab, alpha-lab]\n"
        "  collections: [second-col]\n",
    )

    repo = load_repository(root)
    qmd = build_home_qmd(repo, {})

    # site.yaml drives home masthead title, native Markdown description (outside raw HTML), and pagetitle
    assert 'pagetitle: "atlas knowledge base"' in qmd
    assert "kb-masthead-title" in qmd
    assert (
        "::: {.kb-masthead-desc}\n"
        "connected personal knowledge base[^fn]\n\n"
        "[^fn]: native quarto footnote.\n"
        ":::"
    ) in qmd

    # site.yaml puts beta-lab first, followed by alpha-lab.
    assert qmd.index("projects/beta-lab/index.html") < qmd.index("projects/alpha-lab/index.html")
    assert "Beta Lab" in qmd

    # site.yaml puts second-col first, and backfills first-col into the 2nd collection slot
    assert qmd.index("collections/second-col/index.html") < qmd.index("collections/first-col/index.html")

    # Home notes are ordered latest-first by updated/created date
    assert qmd.index("notes/newest/index.html") < qmd.index("notes/mid/index.html")
    assert qmd.index("notes/mid/index.html") < qmd.index("notes/older/index.html")
    assert 'datetime="2026-12-10"' in qmd
    assert 'datetime="2026-06-15"' in qmd


@pytest.mark.skipif(not HAS_QUARTO, reason="Quarto CLI not installed")
def test_quarto_single_project_stale_cache_and_all_grid(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    root = _make_showcase_repo(tmp_path)

    # Auto-run missing stage and render single project showcase
    res = render_project_showcase(root, "alpha-lab", auto_run=True, open_browser=False, quiet=True)
    html_file = root / res.output_html
    assert html_file.is_file()
    html = html_file.read_text(encoding="utf-8")
    assert "Metric:" in html and "42" in html
    assert "Singular Value Decomposition" in html
    assert "../../notes/svd/index.html" in html
    assert "../beta-lab/index.html" in html
    assert (root / "build/site/projects/alpha-lab/source.html").is_file()

    # Modify input.txt so cache becomes stale: kb show should warn and still use cached outputs without re-running!
    _write(root / "projects/alpha-lab/input.txt", "v2\n")
    stale_res = render_project_showcase(root, "alpha-lab", auto_run=False, open_browser=False, quiet=True)
    assert any("cache is stale" in w for w in stale_res.warnings)

    # Render the full portal, including Home search, listings, and individual notes.
    hub_res = render_all_showcases(root, auto_run=False, open_browser=False, quiet=True)
    assert hub_res.rendered_projects == ["alpha-lab"]
    assert hub_res.placeholder_projects == ["beta-lab"]
    hub_html_path = root / hub_res.output_html
    assert hub_html_path.is_file()
    hub_html = hub_html_path.read_text(encoding="utf-8")
    assert "kbSearchInput" in hub_html
    assert "Research &amp; Knowledge Base" not in hub_html
    assert "assets/brand.svg" in hub_html
    assert "assets/brand-light.svg" in hub_html
    assert re.search(
        r'<link\b(?=[^>]*\brel="icon")(?=[^>]*\bhref="[^"]*assets/favicon\.svg")',
        hub_html,
    )
    assert "quarto-color-scheme-toggle" in hub_html
    assert 'data-mode="light"' in hub_html
    assert 'data-mode="dark"' in hub_html
    assert "kb-color-scheme" in hub_html
    assert "kb-masthead-title" in hub_html
    assert "atlas" in hub_html
    for label in ("notes", "projects", "collections"):
        assert f'<span class="menu-text">{label}</span>' in hub_html
    assert "<h2" in hub_html and "Recent notes" in hub_html
    assert 'class="kb-badge project"' not in hub_html
    assert "Alpha Lab" in hub_html
    assert "Beta Lab" in hub_html
    assert "Singular Value Decomposition" in hub_html
    assert (root / "build/site/assets/brand.svg").is_file()
    assert (root / "build/site/assets/brand-light.svg").is_file()
    assert (root / "build/site/assets/favicon.svg").is_file()
    for label in ("notes", "projects", "collections"):
        listing_html = (root / f"build/site/{label}/index.html").read_text(encoding="utf-8")
        assert re.search(rf"<h1\b[^>]*>{label}</h1>", listing_html)
        assert 'class="quarto-listing-category-title">categories<' in listing_html
        assert 'data-category="">all <span' in listing_html
    assert (root / "build/site/notes/svd/index.html").is_file()
    eigen_html = (root / "build/site/notes/eigenvalues/index.html").read_text(encoding="utf-8")
    assert "EIGEN_SAVED_OUTPUT_OK" in eigen_html
    assert "../svd/index.html" in eigen_html
    notes_html = (root / "build/site/notes/index.html").read_text(encoding="utf-8")
    for page in (eigen_html, notes_html):
        sidebar = re.search(r'<nav id="quarto-sidebar"[^>]*>(.*?)</nav>', page, re.DOTALL)
        assert sidebar is not None
        assert '<span class="menu-text">linear-algebra</span>' in sidebar[1]
        assert '<span class="menu-text">math</span>' in sidebar[1]
        assert "All notes" not in sidebar[1]
    assert (root / "build/site/thumbnails/alpha-lab.svg").is_file()
    assert (root / "build/site/projects/beta-lab/index.html").is_file()

    # Verify CLI `kb build --json` ties check + index + site together
    run_project(root, "alpha-lab", quiet=True)
    assert main(["--root", str(root), "build", "--json"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["ok"] is True
    assert payload["index"]["projects"] == 2
    assert payload["site"]["output_html"] == "build/site/index.html"


def test_collection_page_renders_overview_and_markdown_table(tmp_path: Path) -> None:
    root = _make_showcase_repo(tmp_path)
    _write(
        root / "notes/math/svd.qmd",
        "---\nid: svd\ntitle: Singular Value Decomposition\n"
        "summary: Optimal low-rank factorization.\nupdated: 2026-12-09\n---\nBody.\n",
    )
    _write(
        root / "collections/la-path.yaml",
        "id: la-path\n"
        "title: LA Path\n"
        "description: Short tagline for cards.\n"
        "overview: |\n"
        "  First motivating paragraph linking [[svd|SVD]].\n\n"
        "  Second paragraph pointing to [[project:alpha-lab]].\n"
        "status: active\n"
        "tags: [linear-algebra]\n"
        "items:\n"
        "  - ref: note:svd\n"
        "  - ref: project:alpha-lab\n"
        "    note: Benchmarks with a | pipe.\n",
    )

    repo = load_repository(root)
    stage_dir = root / "build/quarto-stage"
    _stage_notes_and_collections(root, stage_dir, repo, has_bib=True)

    staged_qmd = (stage_dir / "collections/la-path/index.qmd").read_text(encoding="utf-8")
    staged_listing = (stage_dir / "collections/collections.yaml").read_text(encoding="utf-8")
    staged_listing_qmd = (stage_dir / "collections/index.qmd").read_text(encoding="utf-8")
    staged_template = (stage_dir / "collections/collections.ejs").read_text(encoding="utf-8")
    assert "## Overview" in staged_qmd
    assert 'name="kb-wikilink" content="collection:la-path"' in staged_qmd
    assert "kb-wikilink" not in staged_listing_qmd
    assert "[SVD](../../notes/svd/index.html)" in staged_qmd
    assert "[Alpha Lab](../../projects/alpha-lab/index.html)" in staged_qmd
    assert "## Content" in staged_qmd
    assert "| # | Title | Summary | Last Modified |" in staged_qmd
    # Note row falls back to note summary and has no project box
    assert (
        "| 1 | [Singular Value Decomposition](../../notes/svd/index.html) "
        "| Optimal low-rank factorization. | 2026-12-09 |" in staged_qmd
    )
    # Project row carries the [project]{.kb-kind-pill} box and escapes literal pipes
    assert (
        "| 2 | [Alpha Lab](../../projects/alpha-lab/index.html) [project]{.kb-kind-pill} "
        r"| Benchmarks with a \| pipe. |" in staged_qmd
    )
    assert "step_count:" not in staged_listing
    assert "kb-col-count" not in staged_template
    assert "open &rarr;" not in staged_template


def test_site_scaffold_configures_light_default_and_dark_option(tmp_path: Path) -> None:
    root = _make_showcase_repo(tmp_path)
    repo = load_repository(root)
    stage_dir = root / "build/quarto-stage"
    _write_site_scaffold(stage_dir, RepoPaths(root), repo)

    assert (stage_dir / "lofi-dark.scss").is_file()
    assert (stage_dir / "lofi-light.scss").is_file()
    for filename, title_blue in (("brand.svg", "#8bb9ec"), ("brand-light.svg", "#245fa8")):
        logo = (stage_dir / "assets" / filename).read_text(encoding="utf-8")
        assert logo.count("<polygon ") == 9
        assert logo.count("<polyline ") == 4
        assert 'fill="#e95420"' in logo
        assert logo.count(f'fill="{title_blue}"') == 2
        assert re.search(rf'<polygon points="20\.8,2 [^"]+" fill="{title_blue}"/>', logo)
        assert '<g stroke="#000000" stroke-width="0.45"' in logo
        assert '<path stroke="#000000" stroke-width="1.5"' in logo
        assert '<g stroke-width="0.65"' in logo
        assert logo.count('stroke="#e95420"') == 2
        assert logo.count(f'stroke="{title_blue}"') == 2
    favicon = (stage_dir / "assets/favicon.svg").read_text(encoding="utf-8")
    assert favicon.count("<polygon ") == 2
    assert 'fill="#e95420"' in favicon
    assert 'stroke="#000000"' in favicon
    assert (stage_dir / "assets/theme-sync.html").is_file()

    cfg = yaml.safe_load((stage_dir / "_quarto.yml").read_text(encoding="utf-8"))
    theme = cfg["format"]["html"]["theme"]
    assert list(theme.keys()) == ["light", "dark"]
    assert theme["dark"] == ["darkly", "lofi-dark.scss"]
    assert theme["light"] == ["flatly", "lofi-light.scss"]
    assert cfg["format"]["html"]["respect-user-color-scheme"] is False
    assert cfg["website"]["search"] is False
    assert cfg["website"]["favicon"] == "assets/favicon.svg"
    assert cfg["website"]["navbar"]["logo"] == {
        "light": "assets/brand-light.svg",
        "dark": "assets/brand.svg",
    }
    assert cfg["format"]["html"]["include-after-body"] == [{"file": "assets/theme-sync.html"}]

    theme_sync = (stage_dir / "assets/theme-sync.html").read_text(encoding="utf-8")
    dark_scss = (stage_dir / "lofi-dark.scss").read_text(encoding="utf-8")
    light_scss = (stage_dir / "lofi-light.scss").read_text(encoding="utf-8")
    assert "kb-sidebar-toggle" in theme_sync
    assert "kb-sidebar-collapsed" in theme_sync
    assert 'getItem(SIDEBAR_KEY) !== "false"' in theme_sync
    assert ".kb-sidebar-toggle" in dark_scss
    assert "kb-sidebar-collapsed" in dark_scss
    assert (
        "body.docked.kb-sidebar-collapsed .page-columns.page-layout-full > main.content.column-body"
        in dark_scss
    )
    assert ".kb-sidebar-toggle" in light_scss
    assert "kb-sidebar-collapsed" in light_scss
    assert (
        "body.docked.kb-sidebar-collapsed .page-columns.page-layout-full > main.content.column-body"
        in light_scss
    )

def test_project_source_button_uses_margin_footer(
    tmp_path: Path,
) -> None:
    root = _make_showcase_repo(tmp_path)
    repo = load_repository(root)
    alpha = next(p for p in repo.projects if p.id == "alpha-lab")

    prepared = _prepare_project_qmd(
        alpha,
        (root / alpha.dir_path / "report.qmd").read_text(encoding="utf-8"),
        repo,
        has_bib=True,
        public_paths={"run.py", "project.yaml"},
    )
    fm_part, _, body_part = prepared.removeprefix("---\n").partition("\n---\n")
    fm = yaml.safe_load(fm_part)
    assert "Browse source files" in fm["margin-footer"]
    assert ".kb-source-btn" in fm["margin-footer"]
    assert "Browse source files" not in body_part

    placeholder = _make_placeholder_qmd(alpha, ["compute: missing outputs/result.md"], public_file_count=2)
    ph_fm_part, _, ph_body_part = placeholder.removeprefix("---\n").partition("\n---\n")
    ph_fm = yaml.safe_load(ph_fm_part)
    assert "Browse source files" in ph_fm["margin-footer"]
    assert "Browse source files" not in ph_body_part


def test_entry_pages_emit_wikilink_meta_excluding_site_pages(tmp_path: Path) -> None:
    root = _make_showcase_repo(tmp_path)
    _write(
        root / "collections/la-path.yaml",
        "id: la-path\ntitle: LA Path\ndescription: Core path.\nitems:\n  - ref: note:svd\n",
    )
    repo = load_repository(root)
    stage_dir = root / "build/quarto-stage"
    _write_site_scaffold(stage_dir, RepoPaths(root), repo)
    _stage_notes_and_collections(root, stage_dir, repo, has_bib=True)
    _write_hub_files(stage_dir, repo, [], {})

    # Individual entry pages carry <meta name="kb-wikilink" content="<kind>:<id>">
    note_qmd = (stage_dir / "notes/svd/index.qmd").read_text(encoding="utf-8")
    assert 'name="kb-wikilink" content="note:svd"' in note_qmd

    nb_note = json.loads((stage_dir / "notes/eigenvalues/index.ipynb").read_text(encoding="utf-8"))
    nb_frontmatter = "".join(nb_note["cells"][0]["source"])
    assert 'name="kb-wikilink" content="note:eigenvalues"' in nb_frontmatter

    col_qmd = (stage_dir / "collections/la-path/index.qmd").read_text(encoding="utf-8")
    assert 'name="kb-wikilink" content="collection:la-path"' in col_qmd

    alpha = next(p for p in repo.projects if p.id == "alpha-lab")
    proj_qmd = _prepare_project_qmd(
        alpha,
        (root / alpha.dir_path / "report.qmd").read_text(encoding="utf-8"),
        repo,
        has_bib=True,
    )
    assert 'name="kb-wikilink" content="project:alpha-lab"' in proj_qmd

    placeholder_qmd = _make_placeholder_qmd(alpha, ["compute: missing outputs/result.md"])
    assert 'name="kb-wikilink" content="project:alpha-lab"' in placeholder_qmd

    # Site/listing pages must NOT carry the entry wikilink meta tag
    for site_page in (
        stage_dir / "index.qmd",
        stage_dir / "notes/index.qmd",
        stage_dir / "projects/index.qmd",
        stage_dir / "collections/index.qmd",
    ):
        assert "kb-wikilink" not in site_page.read_text(encoding="utf-8")

    # Theme assets include the navbar badge renderer (left of theme toggle) and styling
    theme_sync = (stage_dir / "assets/theme-sync.html").read_text(encoding="utf-8")
    assert "kb-wikilink-badge" in theme_sync
    assert "kb-wikilink-status" in theme_sync
    assert 'status.textContent = "copied!"' in theme_sync
    assert 'badge.textContent = "copied ' not in theme_sync
    assert 'meta[name="kb-wikilink"]' in theme_sync
    assert ".quarto-navbar-tools" in theme_sync
    assert ".quarto-color-scheme-toggle" in theme_sync
    dark_scss = (stage_dir / "lofi-dark.scss").read_text(encoding="utf-8")
    light_scss = (stage_dir / "lofi-light.scss").read_text(encoding="utf-8")
    assert ".navbar .quarto-navbar-tools .kb-wikilink-badge" in dark_scss
    assert ".navbar .quarto-navbar-tools .kb-wikilink-status" in dark_scss
    assert ".navbar .quarto-navbar-tools .kb-wikilink-badge" in light_scss


def test_collection_importance_and_shared_listing_markup(
    tmp_path: Path,
) -> None:
    # Verify all 6 fill states (half-hex steps) + empty fallback
    assert render_importance_hexes_svg(None) == ""
    assert render_importance_hexes_svg(0) == ""
    assert render_importance_hexes_svg(7) == ""
    for level in range(1, 7):
        svg = render_importance_hexes_svg(level)
        assert f'data-importance="{level}"' in svg
        assert f'aria-label="Importance {level} of 6"' in svg
        assert svg.count('fill="none" stroke="#000000"') == 3
        assert svg.count('fill="#ffffff"') == 3 - level // 2
        fills = re.findall(r'<polygon points="([^"]+)" fill="#e95420"/>', svg)
        assert [len(points.split()) for points in fills] == [6] * (level // 2) + [4] * (level % 2)

    root = _make_showcase_repo(tmp_path)
    _write(
        root / "collections/col-one.yaml",
        "id: col-one\ntitle: Col One\ndescription: First.\nimportance: 1\nitems:\n  - ref: note:svd\n",
    )
    _write(
        root / "collections/col-two.yaml",
        "id: col-two\ntitle: Col Two\ndescription: Second.\nitems:\n  - ref: note:svd\n",
    )
    repo = load_repository(root)
    stage_dir = root / "build/quarto-stage"
    _write_site_scaffold(stage_dir, RepoPaths(root), repo)
    _stage_notes_and_collections(root, stage_dir, repo, has_bib=True)
    _write_hub_files(
        stage_dir,
        repo,
        [
            {
                "path": "alpha-lab/index.html",
                "title": "Alpha Lab",
                "description": "Summary",
                "categories": ["mathematics"],
                "date": "2026-12-09",
                "image": "../thumbnails/alpha-lab.svg",
            }
        ],
        {"alpha-lab": "thumbnails/alpha-lab.svg"},
    )

    # Home page renders importance hexes for col-one and omits for col-two
    home_qmd = (stage_dir / "index.qmd").read_text(encoding="utf-8")
    assert '<div class="kb-collection-list">' in home_qmd
    assert 'data-importance="1"' in home_qmd
    assert home_qmd.count('class="kb-importance"') == 1

    # Collections listing passes importance to YAML and embeds shared card HTML in EJS
    col_yaml = yaml.safe_load((stage_dir / "collections/collections.yaml").read_text(encoding="utf-8"))
    by_title = {item["title"]: item for item in col_yaml}
    assert by_title["Col One"]["importance"] == 1
    assert "importance" not in by_title["Col Two"]
    col_ejs = (stage_dir / "collections/collections.ejs").read_text(encoding="utf-8")
    assert '<div class="list kb-collection-list">' in col_ejs
    assert '<%= metadataAttrs(item) %> href="<%- item.path %>"><%= _cardsByPath[item.path] || "" %></a>' in col_ejs
    assert "_hexPolys" not in col_ejs
    marker = "const _cardsByPath = "
    json_line = next(line for line in col_ejs.splitlines() if line.startswith(marker))
    cards_by_path = json.loads(json_line.removeprefix(marker).removesuffix(";"))
    assert "kb-importance-hexes" in cards_by_path["col-one/index.html"]
    assert 'aria-label="Importance 1 of 6"' in cards_by_path["col-one/index.html"]
    assert '<ol class="kb-col-steps" role="list"><li class="kb-col-step">' in cards_by_path["col-one/index.html"]
    assert "kb-importance-hexes" not in cards_by_path["col-two/index.html"]
    # Home and Collections share the exact same inner card markup
    assert cards_by_path["col-one/index.html"] in home_qmd
    assert cards_by_path["col-two/index.html"] in home_qmd

    # Projects listing uses the custom template, retains filters, and renders optional thumbnails.
    proj_index = (stage_dir / "projects/index.qmd").read_text(encoding="utf-8")
    assert "template: projects.ejs" in proj_index
    assert "filter-ui: true" in proj_index
    assert "sort-ui: [title, date]" in proj_index
    proj_ejs = (stage_dir / "projects/projects.ejs").read_text(encoding="utf-8")
    assert "kb-project-card" in proj_ejs
    assert 'src="<%- item.image %>"' in proj_ejs
