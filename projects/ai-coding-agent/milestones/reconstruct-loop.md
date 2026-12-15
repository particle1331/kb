**Challenge.** Turn the paper trace into a local Python harness. Use a
deterministic policy that accepts a history and proposes either
`read_fixture` with a logical fixture ID or `answer` with an integer. Keep
`read_fixture` backed by an in-memory mapping; no command execution, real
filesystem access, writes, or model calls belong in the tool set.

**Read.** Compare the decision loop introduced at
[1:16:03](https://www.youtube.com/watch?v=3GjE_YAs03s&t=4563s) with the
pinned [`agent/events.py`](https://github.com/RivaanRanawat/ai-coding-agent/blob/94fd06ebbb3aca8963efd7a5baf9250005ca7d91/agent/events.py#L10-L49).
Which event distinctions do you need to explain a single read and an answer,
and which only matter for streaming or a UI?

**Work sequence.** Decide the shape of an action, an observation, and a
terminal outcome before wiring them together. Start with the full-file
observation. Write the expected event order for one fixture in advance, then
run it twice. Keep the independent checker outside the policy and dispatcher.

**Done when** both runs have the same ordered decisions and observations,
the policy sees the tool result before answering, and the checker can reject
an intentionally wrong answer. Demonstrate a task that completes with one tool
dispatch and one answer decision; neither timing nor a model is needed.
