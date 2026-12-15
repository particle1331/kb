**Prediction.** When a bounded tool returns only the first three lines, can
an explicit completeness flag reduce wrong definitive answers? Name a case
where the flag is useful and a case where it may cause an abstention even
though the preview happens to preserve the count.

**Read.** Revisit the tutorial's [tool result entering history at
4:55:18](https://www.youtube.com/watch?v=3GjE_YAs03s&t=17718s). In the pinned
[`ContextManager`](https://github.com/RivaanRanawat/ai-coding-agent/blob/94fd06ebbb3aca8963efd7a5baf9250005ca7d91/context/manager.py#L86-L110),
locate the boundary where a tool result enters policy history. The flag below
is an exercise design, not a claim about the upstream implementation.

**Paired experiment.** Use the same observation text in both variants. Only
variant B includes a `complete` flag. Allow an inconclusive answer in both
arms. Freeze one policy before comparison: it answers inconclusively when
told the result is incomplete and otherwise counts the visible entries. Use
the same fixtures, action/deadline budget, and verifier in both arms. Make
separate development and held-out sets; include complete reads, previews that
hide an entry, and previews that hide only blank or comment lines.

**Done when** a paired table records each fixture ID, independent full-file
count, and both outcomes. Tally correct answers, wrong definitive answers,
abstentions and budget failures separately. Explain one changed outcome from
the trace, note any trade-off in coverage, and keep held-out results separate
from decisions made on the development set. A measured trade-off or no gain
is a valid result; abstentions do not count as correct answers.
