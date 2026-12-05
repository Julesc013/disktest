# Fresh verification for the consolidated 0.9 handoff

**4 December 2026, AEDT. Planning review complete; identified runtime defects remain unfixed.** This is a fresh evidence ledger for the supplied DiskTest 0.8.5 source and frozen Adaptive LSBLK 2.0 component. No production runtime was changed, committed, merged or released. Counts below describe different, sometimes overlapping activities and must not be added into a grand “tests passed” total. The machine-readable record is [fresh-verification.json](fresh-verification.json).

## Result that matters

The full existing DiskTest suite ran **1,536 methods: 1,533 passed, one failed, two skipped, zero errors**, in **103.320 seconds** under **CPython 3.12.16**. The runtime, test and fixture bytes remained unchanged. Its failure is real in the current extraction location: ordinary result wrapping physically splits the suggested nonroot shell invocation and its long script pathname. A short-path control passes. The two skipped native fio methods were later run separately against the rebuilt native tool and both passed; this does not make the original full run green or zero-skip. [Full suite receipt](evidence/evidence/offline-suite.json), [full output](evidence/evidence/offline-suite.txt), [isolated rendering observations](evidence/evidence/nonroot-command-wrap.json), [native supplement](evidence/runtime/native-existing-tests.txt).

New counterexamples establish another optional-diagnostic false-PASS route and a constructed detached-worker case in which Runner returns quiescent and accepts replacement work while its child still reads. Passing the reproduction assertions means these bugs remain demonstrable; it is not passing 0.9 acceptance. The runtime and evidence reviews preserve the exact source boundaries and limits. [Evidence review](evidence/evidence/EVIDENCE-AUDIT.md), [runtime review](evidence/runtime/RUNTIME_REVIEW.md).

## Fresh activities, kept separate

| Activity | Count and observed outcome | Receipt / interpretation |
| --- | --- | --- |
| Full existing DiskTest offline suite | 1,536 methods; 1,533 passed, one failed, two skipped | One full CPython 3.12.16 run; [receipt](evidence/evidence/offline-suite.json). |
| Native fio supplement | Two previously skipped existing methods; 2/2 passed in 9.297 s | Separate targeted run, overlapping the full suite; [output](evidence/runtime/native-existing-tests.txt). These old pause assertions do not measure actual worker submission cessation. |
| Runtime counterexamples and controls | 15 cases: 13 supplied cases freshly rerun plus two new closed-output-pipe cases | Three native topology cases, four Runner cases, six classification cases, two constructed pipe-closure cases. Bug-presence/control assertions passed; [review](evidence/runtime/RUNTIME_REVIEW.md). |
| New optional-query mixed faults | Seven cases: four false PASS results and three controls | A pure compatibility control succeeds; two explicit fault controls block; [receipt](evidence/evidence/optional-mixed-faults.json). |
| Root independent optional-query replay | Same seven cases reproduced | Zero additional unique cases; [receipt](evidence/repository/root-optional-mixed-faults.json). |
| Known async mixed faults | Two auto cases reproduce false PASS; the same two inputs with stop remain non-PASS | [Auto](evidence/evidence/mixed-access-auto.json), [stop](evidence/evidence/mixed-access-stop.json). Stop is a limited mitigation, not a fix. |
| Amendment adjacent-contract observations | 13: six synthetic procedures, five optional-query cases, two presentation cases | Ask/budget and cache-provenance defects/control observations; [receipt](evidence/evidence/adjacent-contracts.json). |
| Cleanup boundary controls | Four: three uncertain stops plus a clean completion | Existing no-mutation-after-uncertain-stop behavior preserved; [receipt](evidence/evidence/cleanup-boundaries.json). |
| Nonroot rendering isolation | Two: long-path failure and short-path positive control | Isolates the full-suite failure; zero probes, native calls or questions; [receipt](evidence/evidence/nonroot-command-wrap.json). |
| LSBLK focused tests | 43/43 passed | [Output](evidence/ux-integration/focused.stderr.txt). |
| LSBLK ordinary frozen output | 16 configurations × 10,000 widths = 160,000 byte comparisons, all matching | [Receipt](evidence/ux-integration/golden-results.json). |
| LSBLK supplementary Unicode output | Two configurations × 10,000 widths = 20,000 byte comparisons, all matching | [Receipt](evidence/ux-integration/unicode-results.json). |
| LSBLK process/PTY scenarios | 23/23 groups passed | Mock-native and PTY behavior; [receipt](evidence/ux-integration/process-results.json). |

The runtime total of 15 excludes the two existing native test methods. The LSBLK 180,000 total is output comparisons over widths 1–10,000, not 180,000 independent hardware or behavioral cases. The copied historical LSBLK live-mode and performance receipts remain historical. No new launcher or installer exists merely because the existing companion's process suite passed.

## Exact identities and integrity

The reviewed DiskTest runtime is **734,667 bytes**, version **0.8.5**, SHA256 `61a7d7aa81a37c7b22acb08caec9528f7530038594e5dc3457b4ea46d7151109`. Fresh GitHub metadata records both `main` and `dev` at `bb5dda89f516231fb27edff3dd56f7c3e63a52c2`. The release receipt records `v0.8.5`; the uploaded Python ZIP matches its SHA256 release-asset digest. These branch snapshots must be refreshed before implementation. The separate 404 source-content lookup supplies no remotely fetched source bytes. [Branch snapshot](evidence/repository/initial-0.json), [release snapshot](evidence/repository/initial-1.json), [404 receipt](evidence/repository/initial-2.json).

Native fio **3.39** was rebuilt from the amendment's source archive, SHA256 `e2f4ff137061b44ceb83a55eb9ca8856fe188db6d9b00cb59f8629c9162afe0a`; the local binary is `7141eaea307b41285358660fa066accbc93d0dfde5129f385c9a6daaaf681306`. Runtime environment: Linux 6.18.64, x86-64, glibc 2.41. Different build environments can legitimately produce different binary hashes. [Provenance](evidence/runtime/fresh-provenance.json).

Adaptive LSBLK retains runtime version **2.0**. Its original ZIP SHA256 is `7f82119bb3205ba2aec1347e3e357f8c99d2eae5e7a885449b75d1fc0a32c367`; runtime SHA256 is `7353784acbc85ce30788566a76e894ba18839371aa3825c3ba74110a260803ad`. All **30 members** match the original archive before and after the fresh tests; standalone, handoff and amendment archive copies are identical. The proposed distribution label 2.0.0 is not an implemented runtime edit or published release. [Frozen-component receipt](evidence/ux-integration/frozen-equality.json).

Fresh hashing verified all **70 entries** in the original handoff manifest and **330 entries** in the amendment manifest. All **71 original handoff files**, including its self-excluded manifest, match the amendment's retained baseline. This verifies preserved bytes, not re-execution of every inherited test. [Integrity receipt](evidence/repository/inherited-integrity.json).

### Original six attachments

| Input | Bytes | SHA256 |
| --- | ---: | --- |
| DiskTest-0.8.5-python.zip | 22,600,604 | `abd83e351eb22591441e8c5c73692055c033d9882ebe8685e5d144bcb6d5c07b` |
| DiskTest-0.9.0-Amendment-1-Handoff.zip | 13,341,114 | `977b5a880f025627ddc4613fbc9ec7e70e13221a3d882e6454cab1ed47133e6d` |
| DiskTest-0.9.0-Handoff.zip | 700,979 | `1e55b03838af7a13815332f128839a56d706a862e6535f49bec0bd72e6b6a0dd` |
| Pasted text (2)(1).txt | 27,709 | `bac16577def162c38884944deedc44f0b09cd9b7b2865eba867cd9433e616cdd` |
| Pasted text(20261204-023552).txt | 28,001 | `645d80a59b233f17fee450cd68d0764e0290649008fbce843ee7ab206ea23248` |
| lsblk-auto-2.0(1).zip | 207,518 | `7f82119bb3205ba2aec1347e3e357f8c99d2eae5e7a885449b75d1fc0a32c367` |

Hashes were calculated from the supplied attachment copies. [Input-identity receipt](evidence/repository/input-identity.json).

## Evidence still unavailable

No physical block-device or actual workshop configuration was tested in this review. No novice/operator pilot was conducted. The current supported Python 3.8/3.12/3.15 CI matrix was not rerun. The proposed 0.9 UI, launcher, installer and release pipeline were not implemented or qualified. Existing simulations and regular-file process tests cannot establish hardware reliability, electrical hotplug safety, population diagnostic accuracy or tutorial-free usability. Those remain separate, explicitly scoped implementation and qualification gates.
