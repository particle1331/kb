**Challenge.** Compare a fixed-size window of nearby text with a window that
reserves some of the same budget for one imported function signature. See
Part 2's [relevant-symbol lookup at 2:15:07](https://www.youtube.com/watch?v=4evSDAFFm_w&t=8107s)
and the pinned TabAhead
[`ContextGatherer`](https://github.com/RivaanRanawat/tabahead/blob/0809c92390ae4d6314f36beb6de1448bf6674975/src/services/contextGatherer.ts#L30-L61)
for the stages that collect context.

**Done when** you replay the same two-file fixtures through both variants
with a fixed stub and budget, report signature coverage, exact-edit matches,
and repeated context-gathering times, and explain a miss. Include a case where
the signature is useful and a control where nearby text is enough. State what
the stub can establish about your context pipeline and what it cannot establish
about a live model's quality.
