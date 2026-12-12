# W2 in-run recovery controls — 12 December 2026 AEDT

Baseline 6edb40049a7cc39f1e0315c314defee09bff0595, Python 3.12.16. Command: `PYTHONPATH=tests python3 -B -m unittest -v test_rc10_recovery`.

Observed six methods, three failures and three passes, no errors or skips. The transient HPE full-read, status-zero short read and preserving read-recovery cases failed their required continuation assertion; persistent ambiguous, mixed reset, Stop/noninteractive Ask controls passed. All native calls simulated, no physical devices.

The independent fixture uses an invented location, independently parses exact read intervals, and changes only synthetic read completion at that location. A successful recovered case needs at least three separately dispatched exact reads covering the failed location, full exact current read obligation, retained resolved original finding and no new zero write. A persistent unknown must remain held and bounded. Preserve these controls through implementation.
