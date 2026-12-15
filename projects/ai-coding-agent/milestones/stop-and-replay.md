**Challenge.** Give the harness a decision limit and a deadline driven by a
fake monotonic clock. Define what consumes a decision, where the deadline is
checked, and what wins when two limits are reached together. Compare a normal
read-and-answer run, a repetitive policy that cannot finish within the
decision limit, and a stub read whose simulated latency reaches the deadline.

**Read.** Watch Ranawat explain
[maximum turns at 6:34:30](https://www.youtube.com/watch?v=3GjE_YAs03s&t=23670s)
and [loop detection at 17:13:03](https://www.youtube.com/watch?v=3GjE_YAs03s&t=61983s).
Read the pinned [`LoopDetector`](https://github.com/RivaanRanawat/ai-coding-agent/blob/94fd06ebbb3aca8963efd7a5baf9250005ca7d91/context/loop_detector.py#L5-L46).
Explain why detecting repeated actions is not a substitute for a hard cap;
the toy harness need not implement a repetition heuristic.

**Replay.** Collect decision order, observed results or rejections,
dispatch count, budget used and terminal reason. Save a script of decisions
and clock advances for one failed run. Replay it from a clean harness, and
identify the last event from which it could still have completed.

**Done when** success, exhaustion and timeout have distinct outcomes.
No tool is newly dispatched once a budget is exhausted, no late result is
reported as success, and replay yields the same event order and stop reason
without waiting on real time. Include a boundary case at the exact deadline.
