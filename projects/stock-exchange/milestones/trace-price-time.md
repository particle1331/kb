**Predict.** Watch the Part 1
[price-time priority explanation at 5:17:36](https://www.youtube.com/watch?v=Yzkdjw7LorE&t=19056s)
and find FIFO matching in the pinned
[`OrderBook`](https://github.com/RivaanRanawat/stock_exchange/blob/60d52f23e40d2194afade087e1ba5766f5d0fe9c/src/matching/order_book.h#L374-L397).
Start with two resting sells at 101 ticks, quantities 3 and 4, followed by a
sell at 102 for 5. Submit a buy at 102 for 9, then cancel the surviving sell.

**Done when** your trace shows the order IDs and quantities for every fill,
which order is still live before the cancel, and the book after each input.
Explain where an arrival-order-only matcher could disagree with price-time
priority; add a case that would detect that mistake.
