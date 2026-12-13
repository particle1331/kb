# atlas-knowledge-base

A personal local-first knowledge base built for efficient reading, writing, and navigation of highly connected ideas — linking mathematical notes, reproducible Python computation, Quarto showcases, and AI-assisted knowledge retrieval via the `kb` CLI.

## Core Principles

- **Filesystem is the source of truth:** Plain Markdown, YAML, BibTeX, Python modules, and Quarto `.qmd` files.
- **No duplicated ownership:** Collection manifests (`collections/*.yaml`) own membership and ordering; projects (`projects/*/project.yaml`) own note links. Reverse links are derived.
- **Stable IDs:** Notes, collections, and projects use lowercase kebab-case IDs independent of folder layout, linked in prose with wikilinks (`[[eigenvalues]]`, `[[project:svd-exploration]]`).
- **Shared environment with escape hatch:** One root `uv` environment verified by tests, with optional per-project `pyproject.toml` isolation when a project needs conflicting dependencies.
- **Derived artifacts stay disposable:** `build/` and `projects/*/outputs/` are gitignored and regenerable.

## Repository Layout

```text
atlas/
├── pyproject.toml         # Root Python environment & `kb` CLI
├── site.yaml              # Portal identity (title, home masthead) & featured curation
├── references.bib         # Shared BibTeX bibliography
├── kb/                    # Core CLI, parser, validator, scaffolder
├── notes/<topic>/         # Quarto notes (.ipynb default or .qmd), strictly 1 folder deep
├── collections/           # Ordered study paths / collections (YAML manifests)
├── projects/              # Self-contained computational projects + report.qmd
├── tests/                 # Automated tests for `kb`
├── .atlas/dumps/          # Local, gitignored scratch notebooks and proposals
└── build/                 # Gitignored derived index & rendered HTML showcases
```

## Quick Start

Install the environment with `uv`:

```bash
uv sync
```

Validate all schemas, IDs, wikilinks, and citations:

```bash
uv run kb check
```

Build or rebuild the SQLite + FTS5 + graph index (`build/index.db`):

```bash
uv run kb index
```

Search by full-text query, topic folder, multiple tags (AND / OR), or both:

```bash
uv run kb search "low-rank approximation"
uv run kb search --topic math
uv run kb search --tag mathematics --tag numerical-methods
uv run kb search "orthogonal" --any-tag linear-algebra --any-tag optimization --json
uv run kb tags
```

Inspect entities, backlinks, collections, neighborhood context, and graph paths:

```bash
uv run kb info svd
uv run kb collection linear-algebra-foundations
uv run kb context eigenvalues --depth 1 --json
uv run kb path eigenvalues svd
```

Run projects with explainable stage caching, inspect/clean caches, and run project test suites:

```bash
uv run kb run svd-exploration
uv run kb run svd-exploration --stage benchmark-svd --force
uv run kb run svd-exploration --dry-run
uv run kb cache status svd-exploration
uv run kb cache clean svd-exploration
uv run kb test svd-exploration
uv run kb test --all
```

Render polished Quarto HTML showcases (single project or searchable card grid hub, complete with a static public-file Source Explorer at `source.html` linked from inline file paths in `report.qmd`) and run full builds:

```bash
uv run kb show svd-exploration
uv run kb show --all
uv run kb show svd-exploration --no-open
uv run kb build
```

Connect an AI agent via the read-only stdio MCP server (see [AGENTS.md](./AGENTS.md) for client config and `--json` workflows):

```bash
uv run kb mcp --auto-index
```

Scaffold new artifacts (notes default to `.ipynb` under `notes/<topic>/`; pass `--qmd` for plain Markdown):

```bash
uv run kb new note ml/gradient-descent
uv run kb new note math/spectral-theorem --qmd
uv run kb new collection numerical-optimization
uv run kb new project svd-exploration
```

### Capture and develop a rough thought

```bash
uv run kb dump                # Open a blank Markdown notebook in VS Code
uv run kb dump develop        # Develop the newest non-empty saved dump
uv run kb dump ls             # See recent dumps with short IDs and previews
uv run kb dump develop <id>   # Develop an earlier dump
```

Write and save without choosing a title, topic, or tags. Capture and listing
stay local; set up the VS Code `code` command on your PATH and install its
Jupyter extension to open notebooks. If VS Code can't open, the file is still
saved and the CLI prints its path.

Development uses OpenCode V2 and the repository's read-only `atlas-dump`
agent. It sends the dump and relevant Atlas context to the configured model.
The result opens in VS Code as a Markdown proposal: a new note, an addition to
an existing note, or one next step. It can suggest tags, links, and a spot in a
collection without changing any of them. To file it, review it, then ask your
usual Atlas agent to **apply the approved proposal** at the path printed by
the command. The scratch notebook stays untouched and is not indexed or built.

### Tests

Run tests:

```bash
uv run pytest
```
