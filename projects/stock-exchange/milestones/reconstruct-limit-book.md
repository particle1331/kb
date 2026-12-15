**Challenge.** Build the smallest single-symbol book that supports the
previous trace: integer-tick limit orders, partial fills, resting orders, and
cancels. Choose a precise rule for a cancel of an unknown order ID. Watch
[level totals on cancels and fills at 5:50:24](https://www.youtube.com/watch?v=Yzkdjw7LorE&t=21024s)
and consult the pinned
[`OrderBook` submission and cancel entry points](https://github.com/RivaanRanawat/stock_exchange/blob/60d52f23e40d2194afade087e1ba5766f5d0fe9c/src/matching/order_book.h#L92-L154).
Leave special order types, allocation tuning, and networking out.

**Done when** replay produces the expected ordered trade events and final
book. Include a non-crossing order and a partial fill followed by a cancel.
Check that the sum of live orders equals the total at each level, and that
submitted quantity is accounted for by filled, live, and canceled quantity.
Use the earlier hand trace as an independent oracle.
