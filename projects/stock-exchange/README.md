# Stock Exchange

`roadmap.yaml` pins Rivaan Ranawat's C++ tutorial repository and links the
matching-engine and networking videos. Use a read-only reference checkout
under `.atlas/upstream/` if desired. The handouts use original synthetic
exercises; no tutorial source or transcripts are bundled.

Use a C++20 scratch workspace. Begin with a single instrument, integer price
ticks, and a deterministically ordered stream of inputs. Save the input
stream, emitted events, and final book for replay. Keep the ingress experiment
in-process with a simulated producer and consumer; it needs no network or
connection to any market.

Use `kb show stock-exchange` from the Atlas root for the overview. This starter
ships no implementation, stages, or automated test command.
