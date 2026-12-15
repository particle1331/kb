**Challenge.** Decide which proposed actions the harness may dispatch before
letting the policy call even a harmless mock tool. Keep the valid read and
answer behavior from the previous milestone. Treat an incomplete observation
as a data-quality issue, not a schema error.

**Read.** Watch Ranawat discuss
[validation before execution at 3:58:00](https://www.youtube.com/watch?v=3GjE_YAs03s&t=14280s).
Find the lookup, validation and dispatch boundaries in the pinned
[`ToolRegistry.invoke`](https://github.com/RivaanRanawat/ai-coding-agent/blob/94fd06ebbb3aca8963efd7a5baf9250005ca7d91/tools/registry.py#L68-L135);
the reference has capabilities outside the scope of this exercise.

**Try three rejections.** Script an unregistered action name, a wrong-typed
fixture ID, and a well-typed ID not in the fixture allowlist. Add a valid read
as a positive control. Predict which boundary rejects each proposal. Use a
dispatch counter to check your prediction instead of inferring dispatch from
the final answer.

**Done when** each invalid proposal yields a typed rejection visible in the
trace, without incrementing the dispatch counter or changing any fixture.
The valid control still returns its expected observation. Explain the
difference between rejecting a proposal and a valid tool invocation failing.
