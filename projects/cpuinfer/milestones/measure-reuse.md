**Challenge.** Watch the [roofline estimate at 11:39:25](https://www.youtube.com/watch?v=ASsL_czEuLA&t=41965s)
and the [prefill and decode split at 11:43:46](https://www.youtube.com/watch?v=ASsL_czEuLA&t=42226s).
Use the pinned
[`scalar_linear`](https://github.com/RivaanRanawat/cpuinfer/blob/98112c17988ed7bb3e7f3b6a8eda72db99dc9517/src/backend_scalar.cpp#L94-L117)
as the reading reference. With fixed weights, compare repeated one-row
products against a multi-row traversal designed to reuse weights. Predict
how the work and ideal weight traffic per row change before taking timings.

**Done when** the traversals agree within tolerance on the same inputs.
Report repeated timings with the same allocation policy and compiler flags,
at least for a small and a larger weight matrix. Explain whether the
measurements support your reuse hypothesis and what this microbenchmark
cannot establish about end-to-end token generation.
