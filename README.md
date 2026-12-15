# atlas-knowledge-base

A personal local-first knowledge base built for efficient reading, writing, and navigation of highly connected ideas — linking mathematical notes, reproducible Python computation, Quarto showcases, and AI-assisted knowledge retrieval via the `kb` CLI.

**[Atlas learning plans](docs/atlas-learning/00-start-here.md)** — Design and implementation notes for the curriculum, AI tutoring, progress tracking, and [one-page user guide](docs/atlas-learning/04-one-page-guide.md).

## Start learning

Pick any of the four paths in [`curriculum.yaml`](curriculum.yaml). They run in parallel:

| Topic | First question |
|---|---|
| Computer Systems | [Where did the elapsed time go?](notes/systems/wall-and-cpu-time.qmd) |
| Machine Intelligence | [What happens in one language-model training step?](notes/ml/one-language-model-update.qmd) |
| Agentic Systems | [Can a harness change outcomes with the same policy?](notes/agents/agent-policy-and-harness.qmd) |
| Game AI & RL | [How does a creature slow down for food?](notes/game-ai/seek-and-arrive.qmd) |

Build with `kb build` and open [`build/site/index.html`](build/site/index.html).
**Continue learning** remembers a place for each topic. Open [**curriculum**](build/site/curriculum/index.html) to
browse the full paths and [**learning board**](build/site/curriculum/board.html) to see lessons by state.
**Up next** mixes courses; drag a lesson by its grip or use its arrow buttons
to reorder it. The board saves your order in this browser when storage is
available. The reset icon beside **Up next** restores the default mix across all courses.
The **?** next to the theme toggle opens a one-page guide.

In a chat with this repo open, try: **“ML101, Guide mode. I have 20 minutes.
Ask for my prediction before showing the code.”** The
[learner profile](learning/profile.md) and [tutor instructions](learning/pedagogy.md)
give the assistant context. Afterwards, ask it to record what you worked out
and one concrete next question. Use `kb dump` for a thought you aren't
ready to turn into a note.

Stanford CS 312's Deep Learning Alchemy experiments are split across the
existing courses. Start with a fast training-loop check in
[ML101](collections/neural-computation.yaml), then follow the relevant thread:
[decoder architecture](collections/transformer-architecture.yaml),
[training dynamics](collections/training-dynamics.yaml),
[capacity and architecture variants](collections/modern-llm-architectures.yaml),
or [scaling and generalization](collections/small-scale-pretraining.yaml).
A6 is a local CPU adaptation. A7 is optional
[policy-gradient work](collections/deep-rl.yaml) in Game AI & RL.

### Record or resume from the terminal

```bash
kb learn next machine-intelligence
kb learn log neural-computation/one-training-step \
  --outcome "Predicted the shifted targets and checked which rows changed." \
  --next "Compare one batch gradient against two accumulated microbatches." --minutes 20
kb build
```

The sample command illustrates a record; use your actual outcome. Omit the
school to see all next actions, or add `--json` for a tutor. `log` saves the
session immediately; the static portal shows it after the next build.
`--phase review` marks a lesson for review; `--phase done` counts it toward
coverage. A new working session can reopen a finished lesson. The calendar
counts sessions, not commits or mastery.

An optional `--assessment` JSON object records `result` (`met`, `partial`,
`missed`) and `assistance` (`independent`, `hinted`, `guided`), with `task`,
`criterion` and `evidence` text. Only a met, independent assessment with
observed evidence can claim `level`: `understood`, `applied` or `internalized`
(requires prior independent evidence on the same lesson). The tutor proposes
the assessment; confirm it before recording. `--evidence note:<id>` or
`project:<id>` labels supporting material without conferring mastery on its own.

`learning/sessions/YYYY-MM.jsonl` is the canonical local log. For a correction,
edit the saved line, run `kb check`, and rebuild. Preserve IDs when
editing, and back up this gitignored directory separately. Raw history,
outcomes, and assessment text aren't published; next actions, activity
counts and short evidence labels appear in the local site, so keep next
actions free of private details if you share a build.

### Author a course or a gist

`curriculum.yaml` orders schools and courses. For a planned course, keep its
`id`, `code`, `title` and `question` there. When ready to author it, create
`collections/<id>.yaml` with the course title, objective and ordered `lessons`;
remove the outline title and question from `curriculum.yaml`. Keep membership
in `items` and use each item's optional `lesson` field to attach a note or
project to a lesson. A lesson can have no material yet. Course and lesson IDs
are stable because links and session records use them.

For a useful standalone snippet, `kb new note misc/<id> --qmd` and tag it
`gist`. Topics still come from note folders; courses don't own the notes.

## Core Principles

- **Filesystem is the source of truth:** Plain Markdown, YAML, BibTeX, Python modules, and Quarto `.qmd` files.
- **No duplicated ownership:** Collection manifests (`collections/*.yaml`) own membership and ordering; projects (`projects/*/project.yaml`) own note links. Reverse links are derived.
- **Stable IDs:** Notes, collections, and projects use lowercase kebab-case IDs independent of folder layout, linked in prose with wikilinks (`[[attention-scaling]]`, `[[collection:transformer-architecture]]`).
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
kb check
```

Build or rebuild the SQLite + FTS5 + graph index (`build/index.db`):

```bash
kb index
```

Search by full-text query, topic folder, multiple tags (AND / OR), or both:

```bash
kb search "softmax entropy"
kb search --topic ml
kb search --tag systems --tag performance
kb search "policy" --any-tag agents --any-tag evaluation --json
kb tags
```

Inspect entities, backlinks, collections, neighborhood context, and graph paths:

```bash
kb info note:attention-scaling
kb collection transformer-architecture
kb context attention-scaling --depth 1 --json
kb path note:attention-scaling collection:transformer-architecture
```

Once you have a project, run it with explainable stage caching, inspect/clean caches, and run its tests. Replace `my-project` with its ID:

```bash
kb run my-project
kb run my-project --dry-run
kb cache status my-project
kb cache clean my-project
kb test my-project
kb test --all
```

Render polished Quarto HTML showcases (single project or searchable card grid hub, complete with a static public-file Source Explorer at `source.html` linked from inline file paths in `report.qmd`) and run full builds:

```bash
kb show my-project
kb show --all
kb show my-project --no-open
kb build
```

Connect an AI agent via the read-only stdio MCP server (see [AGENTS.md](./AGENTS.md) for client config and `--json` workflows):

```bash
kb mcp --auto-index
```

Scaffold new artifacts (notes default to `.ipynb` under `notes/<topic>/`; pass `--qmd` for plain Markdown):

```bash
kb new note ml/gradient-descent
kb new note math/spectral-theorem --qmd
kb new collection numerical-optimization
kb new project my-project
```

### Study an engineering project

Open **Projects → AI Coding Agent → Continue** after `kb build`. Each milestone
asks you to **Study** a component, **Reconstruct** it before looking at the
reference solution, or **Extend** it with a controlled experiment. The roadmap
links to pinned upstream source, timestamped videos, and relevant curriculum
lessons. Projects can start before any code, benchmark, or API key is needed.

```bash
kb learn next --project ai-coding-agent
# After doing a milestone, log what actually happened:
kb learn log project:ai-coding-agent/trace-one-run \
  --outcome "Traced one request from input to final response." \
  --next "Predict what the mock policy sees after a tool returns."
kb build
```

The example is illustrative; use the target printed by `kb learn next` and your
actual outcome. Use `--phase done` when the milestone's criteria are met.
Project sessions reuse the private learning log without marking the linked
course lesson complete. A saved next action appears on the project page; avoid
private details in this field if you share a build.

To bring in another tutorial, run
`kb new project my-project --roadmap --language TypeScript`. Put the ordered
milestones and upstream pointers in `roadmap.yaml`, and write the challenges in
`milestones/<id>.md`. Keep upstream checkouts and raw transcripts under the
gitignored `.atlas/upstream/` and `.atlas/youtube-transcripts/` directories.
Track only your own write-up, links, and implementation; check upstream licensing
before redistributing anything. The build doesn't fetch or run upstream code.
When a project has code, replace `test: false` with a real `test.cmd` and add
stages for reproducible experiments. Stage and test commands can invoke your
installed toolchain (for example, `npm`, `cmake`, or `ctest`).

### Capture and develop a rough thought

```bash
kb dump                # Open a blank Markdown notebook in VS Code
kb dump develop        # Develop the newest non-empty saved dump
kb dump ls             # See recent dumps with short IDs and previews
kb dump develop <id>   # Develop an earlier dump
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
