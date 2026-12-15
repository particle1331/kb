**Challenge.** Use immutable text snapshots and a fake provider whose reply
order you control. Return an edit range and replacement text, not just a
string. Watch Part 2's
[replacement-region introduction at 0:57](https://www.youtube.com/watch?v=4evSDAFFm_w&t=57s)
and see the archived
[edit construction](https://github.com/RivaanRanawat/tab_completion/blob/5b7428df73c3df0fea9b3277933e0d7b664166ad/src/providers/inlineCompletionProvider.ts#L160-L203).
Use a declared region in the toy version rather than implementing a parser.

**Done when** an insertion and a replacement produce the expected document
with the suffix intact, a no-op replacement shows nothing, and a late response
cannot be displayed or accepted after the document version changes. Check
that an identical valid request can reuse a result without calling the stub
again, but a changed snapshot cannot reuse that edit.
