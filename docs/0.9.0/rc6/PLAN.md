# RC6 completion and release plan

**Completed 9 December 2026:** [RC6 is published and independently verified](https://github.com/Julesc013/disktest/releases/tag/v0.9.0-rc.6).
[Current closeout](STATUS.md) and [original publication receipts](receipts/publication-5ae4c4f/README.md)
record the result. The original acceptance criteria below are retained.

Opened 9 December 2026 (AEDT). This is an implementation and publication task,
authorized by the owner, not a request for another planning-only handoff.

## Recovered baseline

- RC5 is published as `v0.9.0-rc.5` at
  `f97f8f31b9fe8701a4ca7dd659e0a1bc809f5961`.
- The candidate workflow [47973033301](https://github.com/Julesc013/disktest/actions/runs/47973033301)
  and independent public-download verification
  [47974290764](https://github.com/Julesc013/disktest/actions/runs/47974290764)
  completed successfully. Actual API state reports `immutable: false`.
- `dev` starts at the RC5 release commit; `main` remains the stable line.
- Prior software reviews remain scoped historical evidence. Physical drive,
  controller, firmware, cache, operator and company acceptance remain open.
- Preserve RC5 and other published releases. Publish a new ordinary GitHub
  prerelease for RC6; do not enable release immutability or move old tags.

## Required outcomes

| Work | Acceptance evidence |
| --- | --- |
| Recover truthful status | Record actual RC5 publication/download verification, retain its original receipt, reconcile the current TODO/checkpoint/roadmap |
| Finish concrete runtime defects | Reproduce, fix and regress defects found in independent review; retain generic HP/HPE policy, specialist preservation, coverage/approval/custody boundaries |
| Preserve settings across the candidate update | Explicit RC5-to-RC6 and RC6-to-RC6 saved-setting compatibility; preserve selected preservation/strict-engine settings without importing authority or coverage |
| Keep qualification active for RC6 | Remove RC5-only version switches that would omit screen, native-control, route or managed lifecycle verification; execute fresh source-bound captures/checks |
| Improve delivery | Protect all generated destinations before writing; avoid reading unrelated full-bundle members for compact package formats; retain all four distribution formats and audit evidence |
| Finish product documentation | Keep README focused on the product, reconcile current guides, use absolute version-specific release links, include succinct route/command/side-effect/tradeoff table |
| Qualify the actual candidate | Run required interpreter/userspace/software/native-file/package/profile lanes, review failures, keep skipped/unsupported evidence explicit |
| Publish RC6 | Commit reviewed inputs and gate evidence, seal the exact input register, execute the candidate release workflow, publish seven assets |
| Verify the download | Independently obtain published assets, verify checksums/source/package identity and safe smoke commands, retain the result and final source identity on dev |
| Refresh the repository homepage | After successful publication verification, update main's README only with product-focused download guidance; do not change its runtime or trigger stable publication |

## Work ownership and continuity

The coordinator owns the version, release workflows, qualification switches,
release notes, readiness review and publication. Independent reviews own the
runtime/settings regression, packaging/installer changes, and requirements/
roadmap reconciliation. Shared files have one editor at a time. Commits are
coherent checkpoints with problem, behavior and validation described.

The [current status](STATUS.md) and [recovery checkpoint](../../WORK_0.9.0.md)
record concrete completed work and remaining commands. An interruption does
not authorize repeating already completed stages or inventing results.

## Scope and evidence rules

The RC5 overhaul, 172 inherited requirements and 82 registered software screens
remain the foundation. RC6 must repair observed defects and close delivery
gaps; it must not discard completed work merely to call the change a rewrite.
The software candidate is downloadable before physical/operator acceptance.

Local tests use synthetic inputs, simulations or disposable regular files.
No physical target or destructive hardware operation is authorized by this
release task. Existing release validation is rerun for changed source; old
receipts are labelled historical. Release readiness never turns missing
hardware evidence into a pass. Stable qualification remains governed by
[STABLE-ACCEPTANCE.md](../STABLE-ACCEPTANCE.md).

The owner's requested roughly one-hour finishing pass is a scheduling target,
not a claim that unobserved physical testing occurred or permission to publish
a known failing candidate. Communicate actual blockers and continue through
the authorized work without asking for the same release permission again.
