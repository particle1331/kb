**Challenge.** Watch the [causal mask at 6:11:23](https://www.youtube.com/watch?v=ASsL_czEuLA&t=22283s)
and consult the pinned
[`scalar_causal_attention`](https://github.com/RivaanRanawat/cpuinfer/blob/98112c17988ed7bb3e7f3b6a8eda72db99dc9517/src/backend_scalar.cpp#L141-L202).
Use three positions with short fixed query, key and value vectors. Compute an
independent reference for one head before writing a scalar routine. Choose
tolerances and clear axis labels before comparing.

**Done when** all three output rows agree with the reference within tolerance.
Change only the last key and value to confirm that the first two output rows
are unchanged, and choose a perturbation that does affect the last row.
Include a one-position case as a separate sanity check.
