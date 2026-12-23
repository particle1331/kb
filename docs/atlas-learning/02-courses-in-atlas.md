# 2 · Courses in Atlas

**Goal:** Navigate school → course → lesson → real material using the existing static portal. The same information should be readable by a tutor. Depends on plan 1 for starter content; agree on this contract before authoring.

## One owner for each fact

- `curriculum.yaml` owns school identity, purpose, course ordering and suggested entry course. Undeveloped outlines contain `id`, `code`, `title`, `question`. For an authored course keep only `id` and `code` here; resolve its existing `collections/<id>.yaml`. Use stable slugs independent of display order. A repository with no curriculum remains valid.
- An authored course **is** an existing collection used in the curriculum. Preserve `collection:<id>` URNs, ordered `items`, existing file locations, backlinks, `site.yaml` references and URLs. Add optional `lessons` to the same manifest, with stable IDs, short chapter-style titles, guiding questions (`question`) as subtitles, expected outcomes and optional time. `items` stays the only owner of membership. Each item may optionally name one `lesson` in that course. Attached notes are visibly separate from the lesson: use them for extra experiments or examples, not a second version of the same walkthrough. Keep unassigned items under “Further material.”
- Courses supply their own examples and checks. Project milestones may point to lessons through `roadmap.yaml`; do not insert reverse milestone links on course pages. Standalone collections can include projects. Paused standalone collections retain their pages but stay out of the curriculum catalog.
- Each named path has a unique `title`, an `outcome` and an ordered list of `courses`. List the main path first; `start` must match its first authored course. Subsequent paths are optional. Use either `paths` or a legacy flat `courses` list, not both.
- Write `lessons[].body` as Markdown in **Lesson**: explain the mechanism, show a small example and link local walkthroughs here. Use `objective` for **Exercise**: give a new case and enough inputs to try it without leaving the page. Add an optional Markdown `answer` learners can reveal after trying. Keep `resources` for optional reading. Legacy lessons without a body still render.
- Lesson identity is `course-id/lesson-id`. Lessons need no placeholder documents. The same existing note can belong to distinct courses. Note `prerequisites` remain concept relationships; add cross-lesson gating only if use later demonstrates a need.
- Course pages list plain-text `lessons[].abstract` entries, not the teaching content. Each title opens the dedicated `curriculum/<course-id>/lesson-<lesson-id>.html`, which also has the exercise, resources, and adjacent-lesson navigation. Progress surfaces and note backlinks link there. Old `index.html#lesson-<lesson-id>` bookmarks forward to the detail page. Standalone reading paths still render under `collections/<id>/index.html`.
- `projects/*/project.yaml` owns project-to-note links. Folders own topics, tags aid search. For a gist use the current `kb new note misc/<slug> --qmd` and a `gist` tag. Avoid a new entity or forced refiling.

### Example source contract (illustrative excerpts)

```yaml
# curriculum.yaml
schools:
  - id: machine-intelligence
    title: Machine Intelligence
    purpose: Understand, adapt and serve models.
    start: transformer-architecture
    paths:
      - title: Trace a decoder
        outcome: Predict which tokens can influence a logit.
        courses:
          - {id: transformer-architecture, code: ML102}
```

```yaml
# collections/transformer-architecture.yaml
id: transformer-architecture
title: Transformer Architecture
description: Trace a token from embedding to prediction.
overview: |
  Derive attention, implement a tiny decoder and explain its scaling behavior.
status: active
lessons:
  - id: attention-scaling
    title: Attention Scaling
    abstract: Predict how dot-product variance changes with width and verify the prediction.
    question: Why divide by √d?
    body: |
      A dot product adds $d$ products. If all coordinates are independent,
      centered and have unit variance, each product has variance one and
      the variances add. Doubling the width doubles the variance, not the
      standard deviation. See [[attention-scaling]] for a seeded check.
    objective: Predict the variance of attention logits and test the prediction.
    minutes: 20
    resources: |
      - Read §3.2.1 of [@vaswani2017attention].
      - [Paper PDF](https://arxiv.org/pdf/1706.03762)
  - id: causal-mask
    title: Causal Masking
    question: Which tokens can see each other?
    body: |
      A prediction at position 1 can use positions 0 and 1, not 2.
      Replace the forbidden scores by negative infinity before softmax
      so they contribute neither weight nor normalization mass.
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
