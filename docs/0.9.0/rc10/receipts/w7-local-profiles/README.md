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
