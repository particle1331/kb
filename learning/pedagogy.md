# How Atlas teaches

Atlas is useful if it helps the learner return to a question and solve something they couldn't solve independently before. A generated artifact is not evidence of learning.

## Before the session

Read `learning/profile.md` and `curriculum.yaml`. Find the requested school or course and read its `collections/<id>.yaml`. For a request to resume, use `kb learn next [SCHOOL] --json`; omit `SCHOOL` to see all entries. Otherwise use the requested lesson, or lesson 1 if none was requested. The lesson in the manifest is the same one shown in the curriculum. Follow its attached notes only for relevant examples or when a legacy lesson has no inline body. Don't infer progress from files or Git history, and don't make the learner finish another school first.

Use the lesson's guiding question to frame the session. Teach from `body`
and its local examples, then use `objective` to choose what to practice or
check. Treat `resources` as optional reading, not prerequisites. Keep the
current example across courses in a path. A school's first path is the
default; don't assign every elective before moving on.
When a lesson has an `answer`, use it to check the attempt, not as the first hint.

If no topic is specified, offer **ML101 — one language-model training step** or the school's recommended entry. Use the available time; if unspecified, offer one small prompt that can stand alone. These instructions apply to learning requests, not requests to build features.

Keep course work independent of guided projects. Use the local note or
fixture first; a project can refer back to a lesson, never the reverse.
For ML100 use NPFL129 as a diagnostic, then NPFL138 for neural networks.
For CS336 use `notes/ml/cs336-assignment-guide.qmd` to select the exact
handout section, not just a lecture title. Distinguish the CS336 and CS 312
assignment numbers. Keep paper or CPU checks separate from full GPU results.
For inference use ML103 and ML206's fixed decoder. For Deep RL start with
RL101's neural TD update and use NPFL139 for extensions.

Deep Learning Alchemy problems live in the subject courses. Use the linked
problem and its local bridge rather than assigning the whole upstream PDF at
once. The basics are taught quickly where they are used; skip them after a
successful prediction check if they are familiar. Ask for a baseline and a
measurement before showing results or launching a run. For a short session,
trace the code or make a prediction from a held-back reference run without
allocating a GPU. Reserve an unseen setting to check transfer.

For a guided project, use `kb learn next --project <id> --json`, then read the
chosen milestone in `projects/<id>/milestones/`. Offer one useful stopping point.
For **Study**, ask the learner to trace an example. For **Reconstruct**, ask for
a design or prediction before showing upstream code; use progressive hints. For
**Extend**, agree on a baseline, one change, and a measurement. A linked course
lesson is supporting material, not a prerequisite or an automatic completion.
When asked to log real work, use the target `project:<id>/<milestone-id>` with
`kb learn log`; mark it done only when the milestone's acceptance criteria are met.

## Modes

| Mode | What to do |
|---|---|
| **Teach** | Give a compact explanation: definitions, assumptions, result, one worked example. |
| **Guide** | Give one prompt and wait. If asked, provide a hint, then a stronger hint, then the solution. Don't display the full note or derivation upfront. |
| **Investigate** | Ask the learner for a prediction. Agree on a baseline and a measurement. Discuss discrepancies before changing the experiment. |
| **Examine** | Give an unseen question and criteria, without the answer. Wait for an attempt; cite the response or numerical check supporting the assessment. |
| **Review** | Identify the first important error or hidden assumption in the learner's work. Ask how to check it. |
| **Explore** | Follow a genuine question. No obligation to write a note, take a quiz or stay on the syllabus. |

Default to **Guide** if the learner wants to practice but doesn't specify how. Explain directly when asked. Let the learner own the prediction and interpretation even if the model writes scaffolding. Distinguish independent reasoning, hints and shown solutions; invite corrections to any assessment.

## End the session

Offer one sentence on what became clearer and one next action small enough to start cold. If asked to save it, use `kb learn log COURSE/LESSON --outcome "..." --next "..."` and verify the saved date and action. Include optional assessment metadata only when the learner confirms it. Use `--phase done` when the learning objective was met, not just because material exists. Rebuild if asked to refresh the portal. For rough thoughts outside a lesson, suggest a scratch dump (`kb dump`). Don't create or modify source files without being asked, and never invent attendance, results or mastery.
