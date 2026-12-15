# 2 · Courses in Atlas

**Goal:** Navigate school → course → lesson → real material using the existing static portal. The same information should be readable by a tutor. Depends on plan 1 for starter content; agree on this contract before authoring.

## One owner for each fact

- `curriculum.yaml` owns school identity, purpose, course ordering and suggested entry course. Undeveloped outlines contain `id`, `code`, `title`, `question`. For an authored course keep only `id` and `code` here; resolve its existing `collections/<id>.yaml`. Use stable slugs independent of display order. A repository with no curriculum remains valid.
- An authored course **is** an existing collection used in the curriculum. Preserve `collection:<id>` URNs, ordered `items`, existing file locations, backlinks, `site.yaml` references and URLs. Add optional `lessons` to the same manifest, with stable IDs, short questions, expected outcomes, optional time and associated materials. `items` stays the only owner of membership. Each item may optionally name one `lesson` in that course. Its order within the lesson follows `items`. Shared readings can be referenced in prose from another lesson. Keep unassigned items under “Further material.”
- Lesson identity is `course-id/lesson-id`. Lessons need no placeholder documents. The same existing note can belong to distinct courses. Note `prerequisites` remain concept relationships; add cross-lesson gating only if use later demonstrates a need.
- `projects/*/project.yaml` owns project-to-note links. Folders own topics, tags aid search. For a gist use the current `kb new note misc/<slug> --qmd` and a `gist` tag. Avoid a new entity or forced refiling.

### Example source contract (illustrative excerpts)

```yaml
# curriculum.yaml
schools:
  - id: machine-intelligence
    title: Machine Intelligence
    purpose: Understand, adapt and serve models.
    start: transformer-architecture
    courses:
      - id: neural-computation
        code: ML101
        title: Neural Computation
        question: How do gradients flow through a computation graph?
      - id: transformer-architecture
        code: ML102
```

```yaml
# collections/transformer-architecture.yaml
id: transformer-architecture
title: Transformer Architecture
description: Trace a token from embedding to prediction.
overview: |
  Derive attention, implement a tiny decoder and explain its scaling behavior.
status: active
start: attention-scaling
lessons:
  - id: attention-scaling
    title: Why divide by √d?
    objective: Predict the variance of attention logits and test the prediction.
    minutes: 20
  - id: causal-mask
    title: Which tokens can see each other?
    objective: Construct a mask and check that future tokens cannot affect earlier outputs.
    minutes: 30
items:
  - ref: note:attention-scaling
    lesson: attention-scaling
    note: Derive the variance before opening the experiment.
```

## Implementation checklist

- [ ] Extend `kb/paths.py`, `kb/schemas.py`, `kb/loader.py` and `kb/validator.py` minimally. Validate file references, unique codes/slugs, malformed outlines, conflicting outline/manifest metadata, entry points, lesson IDs, material-to-lesson links and positive minutes. A planned outline never generates a broken link. Allow a valid material-free lesson. Existing collections still load.
- [ ] In `kb/indexer.py`, `kb/query.py`, `kb/cli.py` and existing read-only `kb/mcp_server.py` surfaces, expose school/course codes, objectives, lesson order and materials without duplicating graph ownership. Reuse stored manifest metadata where sufficient. `kb collection <id> --json` and `get_collection` should surface lessons and their linked material; existing fields stay readable. Search should find ML102 and the scaling question. The tutor can read `curriculum.yaml` for future outlines. Do not index private sessions or profile as knowledge.
- [ ] Use the existing Quarto pipeline. Label the main nav **Curriculum** and point it to `curriculum/index.html`; keep existing course links and redirect the old catalog and board URLs. Group courses by topic (the `schools` in `curriculum.yaml`), with a clear entry point, developed vs planned distinction, and stable lesson anchors. Existing noncurricular collections remain accessible as “Other reading paths.” Keep the Notes topic sidebar and tag filters secondary to curriculum navigation. Maintain Home search and note/project reverse links.
- [ ] Hide importance hexes and stop encouraging ratings in new documents. Preserve legacy `importance` parsing and CLI compatibility. Keep note/project status, course publication status and learning state distinct. A complete document says nothing about learner mastery.
- [ ] Handle missing curriculum, empty schools, partially authored courses, legacy notebooks and unassigned material gracefully. Update `README.md` and `AGENTS.md` with ownership, outline promotion, and note/gist examples. No automatic migration, new server or empty projects.

## Verification

- Add fixture-based coverage in `tests/test_loader.py`, `test_validator.py`, `test_index_and_query.py`, `test_mcp.py` and `test_presenter.py` where behavior changes. Verify old collections, mixed outline/authored schools, dangling lessons, no phantom material, and consistent CLI/MCP links.
- Build and open an authored lesson from Home → Curriculum. Follow a material link and backlink, check a noncurricular reading path, and confirm note and project search. Opening an outline explains its question without a dead link or progress requirement.
- An unfamiliar user can open ML102 without completing ML101 or any systems course. A tutor can retrieve its objectives from the manifest/query without reading the whole graph.
