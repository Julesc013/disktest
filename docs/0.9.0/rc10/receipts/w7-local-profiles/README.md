# W7 actual local software performance and terminal trial evidence

These original profile receipts are **failed intermediate measurements**,
not release qualification. Both contain ten alternating paired iterations per
case (100 fresh measured processes, plus warm-ups), immutable RC9 baseline,
raw Debug recording checks, exact runtime hashes, all samples, and unchanged
source and harness confirmations. No results were discarded, no thresholds
were changed, and no native target or physical throughput was measured.
The exact candidate must pass a new bound measurement after further changes.

| Synthetic workflow | Initial `8166fb3` RC9 / RC10 median wall | Post-transport `764425b` RC9 / RC10 median wall |
| --- | ---: | ---: |
| HDD default | 0.522 / 0.683 s (failed) | 0.550 / 0.611 s |
| SSD default | 0.587 / 0.762 s (failed) | 0.569 / 0.677 s (failed) |
| Restricted OEM | 0.351 / 0.356 s | 0.373 / 0.318 s |
| Encrypted read | 0.394 / 0.563 s (failed) | 0.418 / 0.436 s |
| Plan startup | 0.277 / 0.294 s | 0.291 / 0.251 s |

Both applied the unchanged 15% and 25 ms wall increase limits, and the
unchanged RSS limits. Neither had an RSS failure. The second measurement
reduced three failing wall cases to one. It still fails; it is not a waiver.
The first benchmark was run before the screen capture lanes. Other local
integration work was active on the host, so these receipts retain observed
load and do not establish deployed-machine latency.

An exploratory HDD cProfile run on the exact initial source versus the
immutable RC9 source identified supervised audit transport (735 to 1,229
acknowledged calls) and an additional fixed 50 ms writer exit polling delay.
A targeted transport correction retained actual held-file verification, write,
second verification and fsync with one acknowledged operation, and shortened
only the initial waitpid poll, retaining the old ceiling and actual worker
settlement requirement. A separate exploratory post-change profile confirmed
1,082 acknowledged calls (147 fewer) and faster reaping. This is a causal
transport count witness; exploratory wall times are not a release gate.

### Intermediate terminal evidence

On the exact `8166fb3` runtime, the independent startup verifier passed all
131 sessions, 418 viewports and 1,239 prompts. The route gallery verifier
passed all 138 actual non-workload and disposable installation routes with
196 viewports, binding its actual ZIP SHA-256
`e5d4829f049eed0148466b3f1c0f96126b3baa0367cc82e6e90eab158e13c497`.
The full text transcript trial passed 265/275 actual invocations; all ten
failures were the two recovered scenarios at five display/file levels, whose
legitimate new PASS subtype and explanation no longer match the old clean
wording. The new independent verifier requires the explicit recovered
subtype, original finding, settled replacement command, linked accepted
range (and matching persistence for write), complete stage and retained
result. New negative controls alter subtype, original/replacement identity,
settlement, proof, persistence or invalidation and must fail.

After the verifier correction, 22 focused verifier methods and 10/10 new
actual read-/write-resume captured invocations passed. The complete terminal
matrix must still be recaptured from the final combined source and independently
verified. The intermediate control gallery was incomplete because the
disposable continuing-worker fixture exited before a delayed Ctrl+C; the UI
owner is correcting that fixture. No screen contract or release gate was sealed
by these interim results. No physical devices were used.

### Actual post-serialization applied gate (`e317223`)

The second code correction preserves the exact canonical history record and
hash chain while avoiding a duplicate nested payload encoding; the private
writer socket carries a bounded operation byte plus the same verified UTF-8
bytes, with existing actual write/verify/fsync and acknowledgment semantics.
The final paired local measurement on exact commit
`e317223324dd842e88b3600c8127aa95881e1432`, runtime tree SHA-256
`a39114c0cac1f14863d1b7f078953533b0d2d7e2c5044d9371fae5eecb99c9b1`,
**passed all applied performance gates**. The unmodified receipt
`e317223-passed.json` has SHA-256
`2701446f00665efa66dc085c1e45a524bfd2f604942fc8fe798b7b73b2004ec7`.

| Synthetic workflow | RC9 / RC10 median wall | Relative change |
| --- | ---: | ---: |
| HDD default | 0.524 / 0.577 s | +10.1% |
| SSD default | 0.553 / 0.629 s | +13.7% |
| Restricted OEM | 0.366 / 0.313 s | -14.3% |
| Encrypted read | 0.432 / 0.469 s | +8.5% |
| Plan startup | 0.295 / 0.259 s | -12.1% |

Exactly 100 fresh measured processes and all warm-ups completed. Source,
temporary source copies and harness were unchanged. No failing gate or RSS
failure, no excluded sample, no threshold change. The installer tests had
finished; a short root focused integration suite could overlap the beginning
of the measurement, and later capture/package jobs began only after it ended.
The recorded host had nine logical CPUs and one-minute average load 0.307 at
start and 0.917 at finish. CPU time remains higher on several active scenarios
(as expected with the additional durable proof and history work); a passed
wall/RSS gate is not a claim of no overhead or real hardware throughput.

The earlier failed receipts remain unchanged. This is real local synthetic
performance evidence only, not the G8 reviewed release seal, full hosted
interpreter/Linux matrix, actual device qualification or workshop approval.
