# RC6 current status

Software review checkpoint: 9 December 2026 (AEDT).
Authored implementation: `91f190e1d229f2e880d5763391f6f2091a927796`.
[Integrated review](REVIEW-20261209.md) · [Plan](PLAN.md) ·
[Live release](https://github.com/Julesc013/disktest/releases/tag/v0.9.0-rc.6) ·
[Current development status](https://github.com/Julesc013/disktest/blob/dev/docs/0.9.0/rc6/STATUS.md).

This checkpoint was frozen before publication. The completed software reviews
below bind their recorded source. The candidate workflow executes final
qualification of the sealed commit, publication and independent public-download
verification; the live release and current development status provide that
later result. A packaged checkpoint does not update itself after publication.

| Area | Reviewed state |
| --- | --- |
| RC5 | Published and independently verified; original download receipt retained; tag and seven assets preserved |
| Runtime | Explicit RC5/RC6 data-only settings compatibility repaired; all other runtime owners retained |
| Successor qualification | Current-version startup/control/route/screen requirements restored; exact administrator lifecycle mandatory in validation and publication |
| Delivery | All output destinations checked before writing; compact formats avoid full-audit rereads; four formats retained |
| Guides | Product README, current roadmap, exact eight-route release table, root-owned portable/source staging, lifecycle effects and limitations reconciled |
| Authored-source hosted qualification | Direct push run [48206606477](https://github.com/Julesc013/disktest/actions/runs/48206606477) passed; separate PR-merge run [48206613425](https://github.com/Julesc013/disktest/actions/runs/48206613425) passed an identical Git tree |
| Captures | 128 startup sessions/408 images/1,162 prompts; 19 control sessions/44 images; 135 routes/218 images; all 82 screens and 416 bindings closed |
| Visual review | 27 representative actual PNGs inspected; no blocking finding; sample scope retained |
| Guides and lifecycle | 114 checks/74 actual disposable commands passed; wheel/sdist reproduction and portable relocation included; administrator lifecycle separately retained |
| Events and stress | All 40 display/log combinations, seven entry edges and 11 bounded stress workloads passed; full-history growth remains explicit |
| Platform and fio supplements | Actual source-only floor/Darwin checks, source/portable ARM/below-floor checks, and both pinned fio sources passed their declared scopes |
| Public verifier | Nine focused methods pass; fresh downloads, exact rebuild, old release preservation and only-README main movement checked; movement during verification refuses |
| Failed attempts | Original 2,216-method local run remains one failure/14 native skips; obsolete RC6 future-reader fixture corrected to RC7; final hosted receipts supersede those gaps |
| Publication phase | Final sealed-source candidate workflow owns publication and public-download verification; consult the live links above |
| Physical/operator/stable acceptance | Unexecuted; 19 cases/190 physical checks and applicable external acceptance remain open |

Software reviews and original receipts are retained under [receipts](receipts/).
The exact input fingerprint excludes only the readiness register itself.
After the candidate workflow succeeds, retain the actual public-download result
and update the development checkpoint. Preserve earlier release bytes and keep
GitHub release immutability disabled.
