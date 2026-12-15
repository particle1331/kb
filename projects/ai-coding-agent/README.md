# AI Coding Agent

This is the full Study → Reconstruct → Extend pilot. `roadmap.yaml` pins the
upstream reading and maps each `milestones/` brief to AG101. Start with the
paper trace, then use it to check the smallest useful reconstruction before
adding rejection, stop outcomes, or a comparison. The briefs specify evidence
to produce, not code to copy.

## Local workflow

Run `kb learn next --project ai-coding-agent` from the Atlas root to pick up
the next milestone.

Read Rivaan Ranawat's tutorial and repository at the links in the roadmap.
Inspect the pinned revision under `.atlas/upstream/` if desired; don't run the
upstream agent for these exercises. Do the reconstruction in a local Python
scratch workspace using synthetic fixtures, a deterministic mock policy,
in-memory read-only tools, and a fake clock. No API keys, network access, shell,
or access to the real filesystem are needed by the harness.

Keep a hand trace, replay cases and the paired comparison table as you go.
Write down the policy version, fixture IDs, and budgets alongside the results
so a second run can reproduce them. Scratch work can stay private in a
workspace outside the Atlas checkout. When a reusable implementation is ready
to share, move it into `src/<package>/` with its checks in `tests/` and enable
the project's test command. Neither directory is needed to start the pilot.

Run `kb show ai-coding-agent` from the Atlas root to render the overview. This
project ships no runnable implementation, stages, or automated test command.
Upstream source and video belong to their author; neither source nor
transcripts are bundled here.
