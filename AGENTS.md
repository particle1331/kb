# Agent Guide — Atlas Knowledge Base

Atlas is a local-first personal knowledge base built for efficient reading, writing, and navigation of highly connected ideas — linking Markdown notes, ordered collections, reproducible Python computational projects, and Quarto HTML showcases via the `kb` CLI.

## Source-of-Truth Rules

1. **Filesystem is the sole source of truth.** Everything under `build/` and `projects/*/outputs/` is derived, gitignored, and regenerable.
2. **Never duplicate relationship ownership:**
   - Note `topic` is derived **only** from its 1-level folder `notes/<topic>/<file>` (never put `topic:` in note frontmatter).
   - Collection membership & order live **only** in `collections/*.yaml` (never put `collections:` in note frontmatter).
   - Project-to-note links live **only** in `projects/<id>/project.yaml` under `notes:` (never put `projects:` in note frontmatter).
   - Reverse links (backlinks, collection memberships) are computed automatically into `build/index.db`.
3. **Stable IDs:** Notes, collections, and projects use unique lowercase kebab-case slugs (`^[a-z0-9]+(?:-[a-z0-9]+)*$`). Canonical URNs are `note:<id>`, `collection:<id>`, `project:<id>`, and `ref:<citekey>`.
4. **In-prose links:** Use wikilinks (`[[eigenvalues]]`, `[[svd|SVD]]`, `[[project:svd-exploration]]`) and Pandoc/BibTeX citations (`[@strang2016linear]`, defined in `references.bib`).
5. **Computation vs. presentation:** Reusable code belongs in `projects/<id>/src/<pkg>/`, not notebooks or `.qmd` files. `kb run` executes stages and caches artifacts under `outputs/`; `kb show` renders Quarto reports strictly from cached outputs.

## Repository Layout

- `notes/<topic>/*.ipynb` and `notes/<topic>/*.qmd` — Standalone Quarto notes strictly **one subfolder deep** under `notes/<topic>/` (no root-level notes, no nested subfolders). Both `.ipynb` (default via `kb new note <topic>/<id>`, with YAML frontmatter in cell 0 as a `raw` cell) and `.qmd` (`--qmd`) are supported. Folder `<topic>` (lowercase kebab-case) automatically derives the note's `topic` in `build/index.db` and groups the docked Notes sidebar. Static note images live under `notes/assets/`.
- `collections/<id>.yaml` — Ordered study paths / collections referencing `note:<id>` and/or `project:<id>`.
- `projects/<id>/` — Self-contained computational project (detailed format below).
- `site.yaml` — Optional portal configuration specifying site `title` (navbar wordmark & default title), Home masthead (`home.title`, `home.description`), ordered `home.projects` (1st = featured showcase, next 2 = secondary row), and `home.collections` (top 2); Home notes automatically show the 4 latest by `updated`/`created`.
- `references.bib` — Shared BibTeX bibliography.
- `kb/` — Core Python CLI, validator, SQLite FTS5/graph indexer, runner, Quarto presenter, static source explorer, and read-only MCP server.
- `build/` — Gitignored derived artifacts (`build/index.db` and `build/site/` static portal with Home search, Notes with topic-grouped sidebar, Projects, Collections, and per-project `source.html`).

## Expected Project Format (`projects/<id>/`)

Folder name **must** match `id:` in `project.yaml` (lowercase kebab-case). Use `uv run kb new project <id>` to scaffold a starter project.

```text
projects/<id>/
├── project.yaml          # Required: metadata, note/ref links, stages DAG, presentation, test cmd
├── README.md             # Developer overview: pipeline stages, caching behavior, structure, commands
├── report.qmd            # Quarto showcase narrative (reads cached outputs/; never runs heavy compute)
├── configs/              # YAML/JSON experiment configs (listed in stage inputs:)
├── src/<pkg>/            # Reusable Python modules (single source of code truth; <pkg> = snake_case)
├── tests/                # Project unit/numerical tests (run via `uv run kb test <id>`)
├── notebooks/            # Optional exploratory .ipynb scratchpads (import from src/<pkg>/)
├── data/                 # Tracked small fixtures (put large/private data in gitignored data/raw/)
├── pyproject.toml        # Optional escape hatch: only add when a project needs isolated dependencies
└── outputs/              # GITIGNORED: stage artifacts + .cache/<stage>.json manifests
```

### Project Conventions

- **`project.yaml` schema:**
  - Required: `id`, `title`, `summary`.
  - Optional metadata: `status` (`idea | active | paused | archived`), `tags` (kebab-case list), `notes` (list of note IDs), `references` (BibTeX citekeys).
  - `stages:` — Named DAG stages with `cmd` (argv list), optional `description`, `depends_on` (stage names), `inputs` (files or directories like `src/<pkg>/`), and `outputs` (declared artifacts under `outputs/`).
    - **Hybrid caching:** Stages declaring `inputs:` use content-addressed SHA-256 caching on `kb run` (`--force` re-runs). Stages omitting `inputs:` always run on `kb run`. In both cases `kb show` reuses cached `outputs/` without re-running computation.
  - `presentation:` — `entry` (default `report.qmd`), `requires_stages` (list of stage names whose declared outputs must exist before rendering), `format` (`html`), and optional `thumbnail` (e.g. `outputs/figures/spectrum.svg` shown on the Projects grid card).
  - `test:` — Optional override (`cmd: ["pytest"]` by default).
- **`README.md` vs. `report.qmd`:**
  - `README.md` documents the **engineering/operational view**: pipeline stages, inputs/outputs, caching behavior, directory structure, exploratory notebooks, and `kb` CLI commands. It is also the default landing file in the project's static Source Explorer (`source.html`).
  - `report.qmd` is the **self-contained research presentation**: keep it focused on the subject matter itself (problem formulation, math, algorithms/methods, experimental setup, results via precomputed fragments like `{{< include outputs/results.md >}}` and figures from `outputs/`, interpretation, and references `[@citekey]`). Linking to implementation files that directly explain the reported work is encouraged (e.g. pointing to `` `src/<pkg>/data.py` `` for sampling details or `` `src/<pkg>/plots.py` `` for how a figure is produced), since they auto-link into `source.html`. Do **not** include repository/tooling meta-details (caching mechanics, `kb run`/`kb show` commands, or notebook housekeeping) in `report.qmd` — those belong in `README.md`.
- **Source Explorer & automatic links in `report.qmd`:**
  - Every rendered project includes a static `source.html` viewer exposing **only non-gitignored (public) files** (respecting `.gitignore` + hard ignores for `outputs/`, `.venv/`, `__pycache__/`, `.env*`, etc.) and rendering `.ipynb` notebooks cell-by-cell with a Raw JSON toggle.
  - Inline code matching a public file path (e.g. `` `src/<pkg>/mod.py` `` or `` `notebooks/scratch.ipynb` ``) and explicit links (`[solver](src/<pkg>/mod.py#L42)`) are automatically rewritten to open `source.html#<path>` in a new tab. Gitignored paths (like `` `outputs/metrics.json` ``) remain plain text.
  - Wikilinks (`[[svd]]`, `[[project:other]]`) and `notes:` entries become real clickable links to rendered HTML pages under `notes/<id>/index.html`, `projects/<id>/index.html`, and `collections/<id>/index.html`.
- **Environment:** Projects run in the shared root `uv` environment with `PYTHONPATH=projects/<id>/src` injected automatically. If a project includes its own `projects/<id>/pyproject.toml`, `kb run` and `kb test` automatically execute via `uv run --project projects/<id>`. Also register new shared-env `projects/<id>/src` paths in root `pyproject.toml` under `[tool.pyright].extraPaths` for IDE resolution.

## UI & Portal Conventions

- **No shape or layout shift on interaction:** Interactive controls (buttons, copy chips, badges, toggles) must preserve their exact dimensions and position when interacted with. Do not swap a control's text for wider/narrower content (for example, expanding a copy chip into `"copied ..."`), change border/padding sizing, or push neighboring elements; indicate transient state via color/border changes and out-of-flow status labels instead.

## Fast Agent Queries (`--json` CLI)

Ensure the index is fresh before querying:

```bash
uv run kb index
```

Structured JSON queries:

```bash
# Full-text FTS5 search and/or multi-tag filtering (--tag = AND, --any-tag = OR)
uv run kb search "numerical stability" --json
uv run kb search --tag mathematics --tag numerical-methods --json
uv run kb search --kind project --any-tag linear-algebra --any-tag optimization --json

# Browse tag vocabulary
uv run kb tags --json

# Inspect an entity, its derived collection memberships, backlinks, and cached project runs
uv run kb info note:svd --body --json
uv run kb info project:svd-exploration --json

# Read an ordered collection
uv run kb collection linear-algebra-foundations --json

# Pull an entity + N-hop neighborhood in one call
uv run kb context svd --depth 1 --json

# Explain how two concepts/projects connect in the graph
uv run kb path eigenvalues svd-exploration --json
```

## Read-Only MCP Server (`kb mcp`)

Start the stdio MCP server (exposes `search`, `list_tags`, `get_entity`, `get_collection`, `get_context`, `find_path`, and `check_health`):

```bash
uv run kb mcp --auto-index
```

Example `.vscode/mcp.json` / MCP client configuration:

```json
{
  "servers": {
    "knowledge": {
      "type": "stdio",
      "command": "uv",
      "args": ["run", "kb", "mcp", "--auto-index"]
    }
  }
}
```

## Validation Checklist After Editing

```bash
uv run kb check          # Schema, ID uniqueness, broken wikilinks/citations, DAG cycles
uv run kb index          # Rebuild build/index.db
uv run pytest            # Platform tests
uv run kb test --all     # All computational project test suites
uv run kb build          # Check + index + full static site (Home search, Notes, Projects, Collections, source.html)
```
