# CPUInfer

`roadmap.yaml` links Rivaan Ranawat's CPU inference tutorial and pins its
source. Read online or inspect a separate reference checkout under
`.atlas/upstream/`. The handouts focus on the scalar baseline and do not
include upstream source, video transcripts, or model files.

Use a C++ scratch workspace with tiny fixed tensors to check the scalar
operation before measuring it. You don't need to download model weights or
reproduce the tutorial's machine-specific timings. Record the compiler,
optimizations, CPU, tensor shapes, and timing boundaries alongside any
measurements.

Use `kb show cpuinfer` from the Atlas root for the overview. This starter
has no runnable stages or automated test command.
