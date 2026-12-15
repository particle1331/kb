**Predict.** A policy is asked how many color entries are in `palette.txt`.
An entry is a non-blank line whose first non-space character is not `#`. The
scripted policy first asks to read the fixture, then answers from what it was
shown. Invent a five-line fixture with blank lines, a comment, and at least one
entry after line three. What difference do you expect if the observation is
the full file versus a three-line preview?

**Read and trace.** Watch Rivaan Ranawat introduce the
[agent loop at 1:16:03](https://www.youtube.com/watch?v=3GjE_YAs03s&t=4563s).
Then follow the pinned [`Agent._agentic_loop`](https://github.com/RivaanRanawat/ai-coding-agent/blob/94fd06ebbb3aca8963efd7a5baf9250005ca7d91/agent/agent.py#L37-L165)
from a policy response through a tool call to the result fed back into history.
Note which machinery the toy exercise can omit.

**Your evidence.** Draw two traces with columns for step, owner, action,
observation, and checker verdict. Mark what the policy can see and what only
the checker can see. The checker must use the original fixture, not the
returned preview. Explain whether the first divergence is a change to policy
behavior or to the information the harness delivers.
