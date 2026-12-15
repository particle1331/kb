# 3 · Sessions and momentum

**Goal:** It should take less than a minute to leave a useful resume point. One source record drives all progress views. The static site remains read-only.

## 1. One small learning log

- [ ] Add `learning/sessions/YYYY-MM.jsonl`, one local learning session per line. Store an ID, ISO local timestamp including offset, stable `course/lesson` key, a short outcome and a next action. Optional: minutes, phase, actual note/project evidence, and one assessment. No second board file, journal summary, per-school cursor or manually maintained counts.
- [ ] Add one CLI writer: `kb learn log COURSE/LESSON --outcome "..." --next "..."`. Default `phase` to `working`; accept `review` and `done` explicitly. Allow an `--assessment` JSON object for the tutor and optional `--minutes`, `--evidence` (existing URN) and `--id` for retry-safe imports. Use the same parsing and validation for manually written records and CLI entries. Confirm the date, lesson and saved next action. A saved entry survives a later build failure.
- [ ] Provide `kb learn next [SCHOOL] --json` for the tutor and a short human-readable output by default. Read source files directly so the next session works without rebuilding. After recording, refresh the portal with `kb build` when needed; let the tutor handle the refresh. Do not make a full build a prerequisite for a study session.
- [ ] Validate malformed lines with filename and line, duplicate IDs, nonexistent lesson/material references, invalid assessments and timestamps. Use stable IDs for historical data; if renaming is unavoidable, migrate references explicitly. Don't silently drop history. A genuine correction edits the source entry and rebuilds.

Example of the **proposed** command after a real attempt:

```sh
kb learn log transformer-architecture/attention-scaling --outcome "Derived the variance; haven't checked the simulation." --next "Compare raw and scaled logits at d=64." --minutes 20
```

Keep all real session data out of fixtures and sample data out of a new user's dashboard. The profile, raw sessions, assessment answers and tutor transcripts must not be copied into the site or search index. Render only the intentional summary fields, such as the short next action, evidence labels and activity counts. Escape learner-entered text.

## 2. Explicit derived rules

| View | Rule |
|---|---|
| Continue learning | Latest timestamp per school, independent of other schools, shown in local calendar time; deterministic ID tie-break. Show the saved next action and linked lesson. If done, offer the next unfinished lesson, preferring the same course. If none, show “Choose a question” for that school. With no history, use configured `start` or first authored lesson. |
| Board | One card per authored lesson, not per note, event or syllabus outline. Columns: **Up next**, **Working**, **Review**, **Done**. Unstarted lessons are Up next; the preview alternates courses by default, preserving each course’s lesson order. Expand to see the rest. A card opens its lesson. Drag or use the arrow buttons to reorder Up next; with a filter on, only matching lessons move. Custom order is browser-local, not a curriculum or progress edit. The most recent session phase wins; revisiting can reopen a lesson. |
| Coverage | Distinct lessons marked done / authored lessons in that course. Display counts, not mastery percentages. No penalty for unfinished future outlines, absences or switching schools. |
| Activity | Last 52 weeks plus current week, using the recorded local date. Count distinct session IDs per day; legend `0 / 1 / 2 / 3+`. Today's cell is identifiable. Future dates are blank. Provide text dates/counts, accessible focus or a compact list equivalent, both themes, and small-screen horizontal scroll. Do not reward commits, builds, generated notes or word counts. |
| Mastery | Per lesson, show the latest supported independent demonstration, its date and evidence type. A guided attempt may suggest review but never silently upgrades an independent level. Missing evidence is **Unassessed**, not failure. Separate the latest review result from previous demonstrated ability. |

## 3. Assessment contract

Use the existing LLM conversation. Request an unseen task, let the learner answer, then grade using stated criteria. Optional assessment fields: `task`, `criterion`, `result` (`met`, `partial`, `missed`), `assistance` (`independent`, `hinted`, `guided`), `evidence` (one observed fact) and `level` when supported. Review the tutor's proposed record with the learner; never promote from file existence.

| Label | Minimum evidence |
|---|---|
| Encountered | A session documents work on the concept. This is coverage only. |
| Understood | Independently explained the mechanism and its assumptions. |
| Applied | Independently solved a representative problem or implemented a mechanism, with a check. |
| Internalized | Independently succeeded on an unfamiliar transfer task at a later session after prior evidence. |

Record only the level demonstrated by a met, independent assessment; use previous sessions to check the later-session condition. A failed or assisted reassessment should make the review need visible without erasing history. A project test corroborates a demonstration; it cannot establish who reasoned through it. Keep the game path free of mandatory assessments.

## 4. Small UI surface

- [ ] Put compact **Continue learning** entries for the four schools on Home near the existing search. Use next-action text as the main cue. Add a secondary activity grid and a short **Review** list only when useful. Empty state: a genuine starter question, no fabricated counts, no guilt copy.
- [ ] Place **Board** as a view within Curriculum; show coverage and mastery on course/lesson pages rather than another primary tab. Preserve filter state while following links where practical. Keep dimensions stable in hover, focus and selected states.
- [ ] Share a small pure Python projection across CLI and rendered views. Keep session reads independent of the built index. Prefer existing template/JS/CSS patterns. Integrate validation with `kb check`, and document source format, refresh and correction workflow.

## Verification and stopping point

Test clean start, a three-week gap, two schools on one day, repeated lessons, ties, interrupted work, completed last lesson, assisted vs independent answers, one later transfer, duplicate import, invalid links, and a year boundary. Remove derived output in a test fixture and prove a rebuild reproduces the same progress. Confirm personal text cannot inject HTML. Check that `kb learn next` and Home agree.

With the learner, try: “I have 15 minutes; resume ML102 in Guide mode.” Then “Record the outcome and next question.” Switch to a different school and come back. If this requires maintaining a ticket, manually totaling a score, or explaining the context again, simplify before adding features.
