# RC5 integrated closeout — 8 December 2026 (AEDT)

> **Historical status — 9 December 2026 (AEDT).** [RC5 is published](https://github.com/Julesc013/disktest/releases/tag/v0.9.0-rc.5) at `f97f8f31b9fe8701a4ca7dd659e0a1bc809f5961`.
> The original content below retains its dated review, planning and design scope; pending/current status wording describes that checkpoint.
> Current work: [RC6 status](../rc6/STATUS.md) and [RC6 plan](../rc6/PLAN.md).

Audited integrated source: 7e0b6d4f97f16120b7f257c7a293c82864af941f;
Git tree b1e0024d7749d918766f647371f452b935d601d1; complete 55-file
runtime SHA-256 963589403b0ebca4851e8ba1e1b01b538cab3becdf1ccc5fe2c7b784c4067124.
The integrated hosted Verify and publication preflight succeeded. All 2,893
tracked files, Git blob hashes, modes, source tree and original artifact
SHA-256 values were independently verified. This supersedes earlier open-stage
status prose, not their original receipts or adopted safety contracts.

## Evidence reviewed

| Boundary | Actual integrated review |
| --- | --- |
| Regression | Nine exact Python lanes (eight stable series and preview), 2,193 methods each, zero failures/errors/skips; 43 synthetic CLI scenarios per lane |
| Compatibility | 12 named Linux userspaces, 61 required native disposable-file checks, pinned fio 3.43 and master each 61 file/9 runtime methods, native floor/ARM smoke and old-Python/Darwin refusal |
| Delivery | Exact independent four-format download/build/checksums, 44 guide/lifecycle checks including byte-identical sdist rebuild, 52 administrator-owned disposable lifecycle checks, 140 independent companion methods |
| Performance/events | Five RC4-paired cases × 10 repetitions with original budgets passed; 11 repeated bounded stream/observation cases; 57 static event kinds, no unclassified producer edges; 40 display/file combinations and 7 entry cases |
| UI | 128 startup sessions (408 images, 1,162 prompts), 19 control sessions (44 images), 135 route sessions (218 images); 82 software contracts, 416 exact semantic bindings, 19 representative PNGs inspected including 40/60/80/100 and resized widths |
| Requirements | 65 reviewed software, six software reviewed/stable scope open, six conditional deferred, seven external open, one ready for seal and one postpublication pending of 86 work items; all 172 inherited IDs and 33 supplemental families have explicit dispositions and named method/accounted evidence |

[Exact retained evidence](receipts/qualification-7e0b6d4/README.md) ·
[Review summary](receipts/qualification-7e0b6d4/review-summary.json) ·
[Completion register](completion-register.csv) · [Screen map](screen-evidence.json) ·
[Inherited traceability](traceability.csv).

## Release boundaries

G1–G9 have been reviewed at the exact integrated runtime/test/tool/fixture
scope. Commit the current review and actual tracked-input fingerprint, then
run final exact-commit CI/package/publication validation. G10 follows actual
publication. G11 remains external: named hardware, unassisted operators,
company/design and stable-version approval. The physical template remains
not_run. Non-Linux storage, independent booted kernels, RHEL enforcement,
rescue boot and actual controller/firmware/cache behavior are not established.

No further proven runtime defect was found in this review. Paired budget and
stress results justify freezing runtime rather than a speculative rewrite.
Complete retained observations grow with observed commands; the 100,000
observation stress reached about 273 MiB peak RSS on the review host under
the 512 MiB worker ceiling. This is not constant-memory or hardware-throughput
proof. The full source bundle includes linked documentation/evidence; pyz is
the compact runtime. Keep existing 128 MiB acquisition/expansion limits.

Prior instrumentation saw 733 of 785 runtime definitions in the parent
process (93.38%); this is not branch coverage. Many other definitions belong
to actual separately exercised startup, portable, privileged, PTY, provider
and child writer/control paths. Four apparently unused compatibility or
formatting helpers (exception_risk, unused_log_name, size_text,
recovery_remaining) did not justify another runtime change at freeze:
no measured defect, and changed runtime bytes invalidate capture and native
evidence. Further dead-code analysis and unexercised arbitrary branches
remain evidence-driven maintenance.

Proceed through guarded prerelease publication and independent verification,
then the [workshop roadmap](../../ROADMAP.md) and
[stable acceptance](../STABLE-ACCEPTANCE.md).
