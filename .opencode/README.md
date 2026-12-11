# OpenCode project configuration

Project commands live in `commands/` and reload automatically in OpenCode.

## Agents

The seven custom agents live in `agents/*.md` in this repository, not in
`~/.config/opencode/agents/`. Keep these definitions in Git and edit them here.
Each file contains the agent's model, explicit reasoning variant, permissions
and instructions. Every custom agent must specify its reasoning level as
`openai/<model>#<variant>`; do not rely on provider defaults.

| Agents | Model and reasoning |
| --- | --- |
| Orchestrator | `openai/gpt-6.1-sol#high` |
| Fixer, designer, observer | `openai/gpt-6.2-sol#high` |
| Oracle | `openai/gpt-6.2-astra#xhigh` |
| Librarian | `openai/gpt-6-luna#medium` |
| Explore | `openai/gpt-6-luna-fast#low` |

From the repository root, inspect the configuration OpenCode actually loads:

```sh
opencode debug config
opencode debug agents
```

`debug config` lists the configuration source paths; it should include this
checkout's `.opencode` directory. `debug agents` shows the resolved models,
reasoning variants, instructions and permissions. It does not show each agent's
source filename. With no matching global agent files, the definitions here are
the source for these custom agents.

OpenCode still reads unrelated global settings, such as MCP connections and
provider configuration. This is not a global-config isolation mechanism.
Agent definitions merge across configuration sources, so avoid duplicate custom
agents in global configuration when using this repository-owned setup. These
agents are project-local and will not be available in other projects unless
those projects define them too.

Edits reload automatically; run `/reload` in OpenCode to force a refresh.
An existing session keeps its separately selected model, so changing an agent's
model preference does not change the current session's model.

## Local commits

Run `/commit` to inspect current uncommitted changes and recent history,
group related changes, and create local Conventional Commits without another
approval step. Add optional guidance, for example:

```text
/commit keep the content updates separate from tooling changes
```

The command runs in a fresh child session using `openai/gpt-6-luna`,
leaving the main session's agent and model unchanged. OpenCode returns the
child's result to the main agent. The [commit command handoff rule](../AGENTS.md#commit-command-handoff)
instructs the main agent to display the hashes and summary without repeating the review,
so you do not need to open the child session. Displaying the result uses a
main-model response; the repository review and commits run on Luna.

The child stages selected changes and creates new commits, but never pushes,
amends existing commits, rewrites history or discards work. Ambiguous files
(such as an unexplained résumé PDF update) remain uncommitted. Existing staged
work is preserved; if it prevents safe grouping, the command reports a blocker.
Before creating commits, the child runs `make doctor` once from the repository
root, even for prose-only changes, plus any applicable content or rendering
checks. The child must attempt the unmodified command; a failing or unavailable
doctor check blocks commits unless you explicitly authorize proceeding after
the reported failure. That exception does not waive content checks or commit
hooks. Clean-tree and read-only reviews do not require doctor.
Checks and commit hooks may produce generated changes, which are reviewed
rather than automatically included. Undoing commits requires a separate request.

To review existing commits instead, specify a range in your guidance:

```text
/commit review existing commits in main..HEAD instead of the working tree; do not create commits
```

The model and `subagent: true` setting are configured in
`commands/commit.md` frontmatter. This replaces `/commit-plan`; command changes
reload automatically.

## Technical mock assessments

Run `/quiz <source> [level] [goal] [minutes]` in OpenCode. Use an exact Atlas
`post/<id>` or `collection/<id>`. The defaults are `intermediate`,
`understanding check`, and 40 minutes. Levels are `foundational`,
`intermediate`, and `senior`; goals are `interview prep`,
`practical application`, and `understanding check`. Quote the goal when you
supply it.

```text
/quiz post/agentic-rag-week-1-infrastructure-setup
/quiz collection/production-agentic-rag senior "interview prep" 30
```

The quiz stays in the current conversation. It starts with eight
multiple-choice questions, then asks eight open-ended questions one at a time.
After feedback on an open-ended answer, ask a follow-up, revise your answer,
or say `next`. Say `wrap up` at any point for feedback based on what you've
answered and pointers to Atlas sections to reread.

## EPUB to PDF

For a reading PDF, ask OpenCode: `@epub-to-pdf convert @.tmp/book.epub`. The
[skill](skills/epub-to-pdf/SKILL.md) uses a reusable red-and-black layout with a
clickable table of contents, PDF bookmarks, and proportional figures. By default
it saves the PDF beside the EPUB without overwriting an existing file.

## Guided book reading

Run `/read-book <pdf-path> <selector>` in OpenCode for a guided reading of a
local PDF. Quote paths with spaces. Use a heading such as `preface`, a numbered
chapter or section such as `chapter1` or `section1.3`, or one-based PDF pages
such as `page4` or `pages10-17`. PDF page numbers are positions in the file,
not printed page labels.

```text
/read-book ".tmp/An Illustrated Guide to AI Agents.pdf" preface
/read-book ~/Downloads/book.pdf chapter1
/read-book ~/Downloads/book.pdf section1.3
/read-book ~/Downloads/book.pdf page4
/read-book ~/Downloads/book.pdf pages10-17
```

The command stays in the current conversation. It reads the selected passage
before explaining it, includes a roadmap table, and ends with a note on what
it left out. It does not modify the PDF or the repository.

### Turn a reading into a draft post

After a guided reading and any follow-up questions, run `/reading-post` in
the same conversation. It combines the reading and discussion into a
standalone Atlas draft without publishing or committing it.

```text
/reading-post
/reading-post --title "Scheduling in Airflow 3" --focus "Data-aware scheduling"
/reading-post --project airflow-examples
```

The command imports original book figures as attributed Quarto figures when
reuse is authorized. If it can't use the original, it cites and explains the
figure in prose instead of redrawing it. It saves notebook-language examples
as code cells and runs them when useful and safe.
Short, self-contained examples can stay in the notebook without a project.
If the draft belongs in a collection, name it in the conversation. The
command can reuse a suitable project only if another post in that collection
already links to it. `--project` requests reuse by folder name or
`workspace/member`; it does not bypass that rule.

When a companion is needed, the command prefers a new project under `code/`.
Before creating it, the command asks you to approve the name, confirm whether
the project is shared by the collection or dedicated to the post, and fill in
missing setup details. Standalone posts get a dedicated project if they need
one. The command sets `code_path` to the exact companion directory for both
new and reused projects.
