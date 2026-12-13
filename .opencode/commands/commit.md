---
description: Group current changes and create local Conventional Commits
agent: general
model: openai/gpt-6-luna
subagent: true
---

Review the current Git working tree, group related changes, and create local
Conventional Commits. Invoking this command authorizes staging and creating
new commits for clear, in-scope changes without another approval step.

Additional user guidance: $ARGUMENTS

If the user requests a read-only review, review the requested range or working
tree and report your findings without staging, committing, or running
pre-commit checks. Otherwise, if the working tree is clean, report that and stop.

1. Read the applicable AGENTS.md instructions. Inspect `git status --short`,
   recent commit history, staged and unstaged diffs, and untracked file names.
   Read relevant untracked text files selectively; do not read secrets or dump
   large generated files, binaries, or notebook JSON. For notebook inspection,
   follow this repository's notebook tooling instructions.
2. Group changes by purpose, not merely by directory or file extension. Keep
   related implementation, tests, documentation, authored content, managed
   records, and deliberate generated assets together when appropriate.
   Identify unrelated changes and files that contain multiple concerns.
3. Choose a sensible commit order. For each group, identify exact paths and
   its purpose, and use a message in the form `type(scope): description`
   (scope optional). Use appropriate Conventional Commit types such as feat,
   fix, refactor, docs, test, chore, build, ci, perf, or style. Reserve style
   for formatting-only changes. Mark breaking changes only when supported by
   evidence and explain the required BREAKING CHANGE footer.
4. Leave secrets, suspicious generated output, and changes whose purpose is
   unclear uncommitted. Report these exclusions without discarding them.
5. Inspect the existing index before staging. Preserve unrelated staged work;
   do not silently include, unstage, or overwrite it. If an ambiguous or
   out-of-scope staged change prevents safe commits, stop and explain the
   blocker rather than changing the user's staging choices.
6. Before staging any groups, run the applicable checks from AGENTS.md once
   for the reviewed working tree. Use `uv run pytest` for the platform test
   suite. Run `git diff --check` and `git diff --cached --check`.
   If an applicable check fails or cannot run, stop before committing and
   report the blocker.
   Do not execute notebook cells or start project services just to commit.
   Report draft publication blockers and other known limitations accurately;
   do not repair unrelated drafts or modify authored files to make checks pass.
7. Stage only the selected paths or hunks for each group, inspect the staged
   diff, and create the commit. Keep managed records with their authored
   changes. If splitting a file cannot be done safely, keep related concerns
   together or leave it uncommitted. Never use blanket staging.
8. Respect commit hooks. If a hook fails or modifies files, inspect the result
   and report the blocker; do not bypass hooks or blindly retry. Verify each
   successful commit and finish by checking Git status and recent history.

Do not edit authored files, amend existing commits, rewrite history, reset,
discard work, or push. Do not change Git configuration or bypass signing.
Validation may produce generated output; review and leave incidental changes
uncommitted. Do not undo commits unless the user separately requests it.

Return a self-contained result for the parent agent to display in the main
conversation: begin with the number of commits actually created, then list
their hashes, messages and brief purposes. Include checks actually run,
failures, excluded paths and remaining working-tree changes. Say explicitly
that nothing was pushed. If blocked or only partly complete, say so; do not
describe proposed commits as completed. Keep the result concise.
