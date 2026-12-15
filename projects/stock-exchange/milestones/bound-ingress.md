**Challenge.** See Part 1's [single-producer/single-consumer handoff at
4:07:25](https://www.youtube.com/watch?v=Yzkdjw7LorE&t=14845s) and the pinned
[`SPSCQueue`](https://github.com/RivaanRanawat/stock_exchange/blob/60d52f23e40d2194afade087e1ba5766f5d0fe9c/src/core/spsc_queue.h#L23-L50).
Part 2's [gateway walkthrough](https://www.youtube.com/watch?v=45YJI87HAfc)
gives the larger networking context. Model a bounded FIFO handoff in-process;
you do not need threads, sockets, or the upstream binary protocol.

**Done when** the same synthetic order mix is replayed at a steady rate and
in bursts with equal mean offered load. State what happens when the queue is
full. Report offered and admitted counts, peak depth and queueing delay
separately from matcher service time, labeling any simulated times as such.
The matcher must emit the same events as direct replay of the admitted
sequence, including when the queue fills.
