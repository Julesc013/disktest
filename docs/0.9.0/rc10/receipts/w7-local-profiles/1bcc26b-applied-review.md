# W7 corrected exact-runtime applied paired performance — passing receipt

The [specific IO readiness correction and regression evidence](transport-ready-wait-green.md) is the only runtime change after the frozen integrated `e5c2b9b` qualification. The tested clean local commit `1bcc26bc83f5e75935d5b0e04c47ffb2a8b503ff` and independently pushed work commit `410c31580f364bd7fecf06b6715c1f5cbefe28f7` have the same exact Git tree `bd21a1d6765fd9f02a2c3e824f63082954f00796`, runtime tree SHA-256 `6fb33538dd4d9f36d0af8f180e4c8bfd330b5f9695f7d39296ac2d35f3421296`. The raw [applied passing report](1bcc26b-passed.json) is SHA-256 `bf52a39e4bcd4a15dcf526ea94bd06b8c9d70397b1012b3b6c5e39ba8551374f`; independently verified by `python3 -B tools/profile_release083.py --verify <report>`.

Actual quiet-host command `python3 -B tools/profile_release083.py --output <audit>/performance.json --baseline-ref v0.9.0-rc.9 --repeats 10 --apply-gates`, Python 3.12.16, exit 0. All five cases, 100 fresh measured processes plus warm-ups, closed required raw Debug, unchanged source/tool/harness, exact immutable RC9 `430bb4ce51f4541e8ce15bb9556d540103385b74`. Applied gate contract remains `rc3-p04-v1`: failure only when both relative and absolute limits for that metric are exceeded (15% / 25 ms wall; 10% / 8,192 KiB RSS). Zero failures.

| Synthetic workflow | Paired RC9 median wall (s) | Corrected RC10 median wall (s) | Wall change |
| --- | ---: | ---: | ---: |
| HDD-default | 0.518391 | 0.576490 | +11.21% |
| SSD-default | 0.585379 | 0.562480 | −3.91% |
| Restricted OEM | 0.338262 | 0.288475 | −14.72% |
| Encrypted read | 0.390726 | 0.393716 | +0.77% |
| Plan startup | 0.264475 | 0.225303 | −14.81% |

The earlier [e5c2b9b failed applied measurement](e5c2b9b-failed.json) and both earlier historical failed profiles are retained. This was a new measured source after a deterministic protocol correction, not an automatic retry or discarded sample. Host load and fresh baseline medians differ, so do not attribute every wall difference to code; the independent request-count witness establishes the removed redundant polls without changing acknowledgements. SSD RSS median increase is +2,864 KiB (+10.06%), below the joint absolute/relative failure criterion. No physical storage throughput or multi-hour field resource/acceptance measurement. Full current-source CI and exact integrated package/gate review still required.
