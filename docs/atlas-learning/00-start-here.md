# Atlas learning plans

**Outcome:** Open Atlas after a long break, find one interesting question, work it out with an LLM, and leave a useful starting point for next time. The best evidence of progress is an unfamiliar problem the learner can now solve independently.

These plans describe what now ships in Atlas. Start with the [one-page guide](04-one-page-guide.md)
or use **?** next to the theme toggle in the built portal. The next milestone is a real study
session, not another feature.

| Order | Plan | What becomes usable |
|---|---|---|
| 1 | [Curriculum and teaching](01-curriculum-and-teaching.md) | Four independent starting lessons, longer syllabi and a tutor that knows how to teach this learner. Usable directly from source. |
| 2 | [Courses in Atlas](02-courses-in-atlas.md) | Discover and follow those paths in the existing portal, search, CLI and read-only MCP. |
| 3 | [Sessions and momentum](03-sessions-and-momentum.md) | One record drives resume, the board, the activity calendar and evidence of mastery. |
| 4 | [One-page guide and release](04-one-page-guide.md) | A visible **(?)** next to the theme toggle opens one short guide, including the actual prompts and commands. Final copy is included in the plan. |

**First useful milestone:** Complete the attention lesson from plan 1 before spending time building the dashboard. After that, test each increment with the same example: predict a result, run an experiment, explain a discrepancy, record an unanswered question, leave, and resume. There is no required order between schools.

## Product decisions

- Four parallel schools. Course codes are labels, not a global dependency chain. One resume point per school. No semester or weekly quota.
- Teach through short mathematical explanations, predictions, experiments and transfer questions. Prioritize the learner's thinking over generated output. An LLM can do a lot of the administrative work.
- Use **Course** in the learning UI. Extend the existing ordered collection data rather than create a competing membership system. Keep legacy files, IDs, links, CLI and graph compatible. Retire importance from the learning UI; no priority or mastery inferred from it.
- Keep folders as physical topics. Use `notes/misc/` for gist-like notes. Keep temporary dumps, standalone notes, projects and references. No bulk filing or empty scaffolds.
- Keep the local-first static site. Curriculum, knowledge and learning records are source files; pages, board, summary metrics and search are derived. No browser-only state, new service, drag-and-drop, tutor API, daily streak, grading algorithm or separate task database.
- Start with the four paths, simple UI and real sessions. Add functionality only for a repeated problem in actual use.

## Working agreement for implementation

1. Inspect `git status`, the current `AGENTS.md`, and the relevant code at the start of each increment. Protect in-progress changes, especially the dump workflow, agent-loop notebook and dependency files. Existing examples are neither course requirements nor evidence of mastery.
2. In each increment, keep source ownership explicit and update the repo docs alongside behavior. Add meaningful regression checks for changed contracts, not snapshot tests for prose. Do not edit generated files under `build/` or `projects/*/outputs/`.
3. For the integrated build, run `kb check`, `kb index`, `uv run pytest`, `kb test --all`, and `kb build`. Check the rendered experience, including a clean single-project `kb show`. Log any missing local prerequisites separately from code defects.
4. After a handful of real sessions, ask: How quickly could I resume? What can I now do without an answer from the model? Which question did I want to come back to? What did I have to enter twice? Make the next change based on these answers.

**Implementation handoff:** “Read `00-start-here.md` and the next numbered plan in `docs/atlas-learning/`. Implement that increment in Atlas, verify its exit criteria, and summarize how I can use it now.”
