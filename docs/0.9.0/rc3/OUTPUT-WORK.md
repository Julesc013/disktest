# RC3 output and logging implementation checkpoint

## Linear processing foundation

Parent source: `a8cab18`. Runtime SHA-256 after the processing changes: `328069645d3f06182408ace071ea3f2bdecb1c711809ff230e622393319dd12c`.

Replaced repeated fio prefix scans/decodes with incremental framing. Each incoming
character advances nesting/string/escape state once; UTF-8 bytes and depth are
bounded, strict semantic decoding runs on complete frames, and malformed or
incomplete terminal streams cannot recover completion from earlier snapshots.
The framing counter plus independent depth-scanner instrumentation establishes
linear work over one-byte through whole-document fragments.

Prose wrapping now measures each word once and slices it by advancing indices.
Unicode combining characters and oversized glyphs retain their ordered content;
commands still use their separate exact renderer. Independent ASCII prose,
Unicode reconstruction, indentation and counted 64 KiB token controls pass.

Validation on CPython 3.12: six new RC3 methods, twenty core-hardening methods and
42 UI methods passed. The existing runner-07 suite ran 41 methods with two
native-prerequisite skips (39 passed); this is not a complete native or release
qualification pass. The initial prose-oracle test incorrectly assumed textwrap's
long-word filling policy; its input was corrected to compare the shared ordinary
word contract while separate controls independently verify long tokens.

Next: immutable event schema and raw command-stream events, complete versus
summary projections, default-on protected invocation journals and deliberate
settings migration. The current processing commit does not claim those changes.

## Event and stream boundary

Added `disktest_core/events.py`: immutable serialized records, one invocation
sequence, target identity, exact argv, reversible 64 KiB byte chunks, per-stream
positions/digests/EOF and explicit terminal events. The stream retains no history;
summary projections omit raw events by choice, while verbose/debug cover the same
event scope. Native bytes are observed before decoding in normal and exceptional
drains. Recovery/finding/diagnostic transitions are explicit, including bounded
excerpt eviction. The existing single-process supervised file writer remains the
custody boundary. Terminal/pipe backpressure now has a bounded nonblocking write
path and preserves descriptor flags.

Ten new focused methods pass, including actual controlled-process decoder failure
and exceptional drain, immutable payload mutation attempts, raw binary round-trip,
summary-versus-complete files and pipe saturation. A synthetic full SSD invocation
produced 829 parseable, ordered JSONL events. This does not qualify physical I/O.

This intermediate commit deliberately does not qualify the candidate: legacy
logging tests still expect plain text debug, one-record rejection instead of
bounded chunking, or obsolete MemoryLog fakes. The actual mixed simulated/native
PTY witness exposed duplicate synthetic replay after real stream EOF; the source
now checks the explicit open-stream state before synthetic-only replay. Default
logging, early setup, settings migration and old assertion migration follow.
