# RC6 supplemental platform and fio receipts

Reviewed 9 December 2026 (AEDT). These are the original GitHub artifact ZIP
bytes from the two completed supplemental workflows below. All six archive
SHA256 values match their retrieved artifact metadata, all ZIP CRC checks
passed, and their receipts bind source
`ccd9cb1dbbc10cb73754dd157fb8a1f3dabdb50f` and runtime
`16fab379c2f8c8ec949cfee877e8ce1cef3ef01eac265fd3779544b0c4303028`.
The complete runtime file manifest also matches the reviewed checkout at
`1fb7d44d8d14fb658d7044fe172f73f2f79515a2`.

[Provenance and original member digests](provenance.json) record the artifact
IDs, workflow URLs, archive lengths, nested receipt hashes and exact scope.
The six original archives total 254,630 bytes. No original receipt or output
was edited, re-encoded or attributed to a later source commit.

## Observed results

| Original artifact | Executed scope | Result |
|---|---|---|
| [Linux AArch64](linux-aarch64.zip) | Native AArch64 Linux, Python 3.12.3; six source and six portable entry smoke checks | All 12 passed |
| [Python 3.8.0](python-3.8.0.zip) | Exact minimum interpreter on x86-64 Linux; six source entry smoke checks | All six passed; portable entry and full suite were not run in this lane |
| [Python 3.7.17 refusal](python-3.7-refusal.zip) | Six source and six portable entry checks below the supported interpreter floor | All 12 returned the expected refusal, exit 125 |
| [macOS ARM64 refusal](macos-arm64.zip) | Native Darwin ARM64, Python 3.15.2; six source entry checks | All six returned the expected platform refusal, exit 125; this does not establish macOS support |
| [fio 3.43 release](fio-3.43.zip) | Exact upstream source `d2dcd7e053d1902d2420f151c83990e6acdd9f8c`, built and exercised as the ordinary hosted Linux user | 61 disposable-file controls and nine named native runtime methods passed, with no unavailable controls |
| [fio master snapshot](fio-master.zip) | Exact upstream source `14cb88074d190c5193ad062660ea31ce4aae57b0`, 60 commits after fio 3.43; a development snapshot | 61 disposable-file controls and nine named native runtime methods passed, with no unavailable controls |

The platform smoke cases are version, help, mode catalog, effective
configuration, synthetic inspection and synthetic planning. Each fio archive
retains the top-level source qualification, nested native control and method
receipts, and original supporting build/output files. The nested receipt
digests and built fio executable identity were checked against their parent
receipt; all nine method IDs are unique and passed in each lane.

## Source and limits

The platform artifacts come from [workflow run 48204674869](https://github.com/Julesc013/disktest/actions/runs/48204674869).
The fio artifacts come from [workflow run 48204678208](https://github.com/Julesc013/disktest/actions/runs/48204678208).
These are supplemental checks on the recorded source and identical runtime,
separate from the full interpreter/userspace matrix and exact final release
publication validation. A source or portable smoke pass is not a complete
suite pass on that environment. The fio source identity is a pinned commit
and tree, without an independent signature or malware audit.

No physical target access, drive cache/controller/firmware qualification,
real hotplug, unassisted operator trial, booted rescue or alternative distro
kernel, company acceptance or stable approval is established by these
receipts. Original scope flags explicitly retain those boundaries.
