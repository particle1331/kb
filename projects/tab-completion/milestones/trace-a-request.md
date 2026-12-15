**Trace.** Watch the Part 1 discussion of
[overlapping editor requests at 33:40](https://www.youtube.com/watch?v=17SLqSUGit0&t=2020s)
and [edit-history cache keys at 3:03:03](https://www.youtube.com/watch?v=17SLqSUGit0&t=10983s).
Read the archived [`InlineCompletionProvider`](https://github.com/RivaanRanawat/tab_completion/blob/5b7428df73c3df0fea9b3277933e0d7b664166ad/src/providers/inlineCompletionProvider.ts#L49-L133).
Draw a timeline for two keystrokes at the same location in successive
document versions, with the older request returning last.

**Done when** the timeline labels the snapshot, cache lookup, cancellation
and display decision for each request. Describe what context can change while
the cursor stays put, and why a cached edit needs a validity check.
