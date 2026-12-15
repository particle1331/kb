**Trace.** Watch the [mapping explanation at 2:15:13](https://www.youtube.com/watch?v=ASsL_czEuLA&t=8113s).
At the pinned revision, read the
[`GGUF loader`](https://github.com/RivaanRanawat/cpuinfer/blob/98112c17988ed7bb3e7f3b6a8eda72db99dc9517/src/gguf.cpp)
and [`Engine::Forward`](https://github.com/RivaanRanawat/cpuinfer/blob/98112c17988ed7bb3e7f3b6a8eda72db99dc9517/src/engine.cpp#L39-L148).
Draw where a tensor's weight bytes come from and where an activation is
computed. Is mapping the file equivalent to reading all its bytes at startup?

**Done when** your diagram distinguishes file-backed weights, temporary
activations, and logits over the vocabulary. Name one reason a first read of
a mapped tensor might take longer than a subsequent read. No model download
is needed.
