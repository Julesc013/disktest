# DiskTest completion TODO

**Current direction: 7 December 2026 (AEDT).** RC5 is under development;
stable remains 0.8.5. Start with the [completion plan](docs/0.9.0/rc5/COMPLETION-PLAN.md)
and [live recovery checkpoint](docs/WORK_0.9.0.md). Historical successful
tests remain bound to their recorded source.

## Recovery planning checkpoint — 7 December 2026 (AEDT)

Read the [source-bound recovery design](docs/0.9.0/rc5/RECOVERY-DESIGN-20261207.md) first. Planning only; publication stays blocked.

- [x] Repair the hosted PTY fixture counter race; 30 repeated focused checks passed after fixing a second refresh-prompt timing race; the 81-method control catalog passed with two native-fio prerequisite skips. Final source qualification still required.
- [x] Recover capture commit `44178ac` into dev (`f72473d`); 1,332 local source checks passed. Regenerate after new runtime/generator inputs at freeze.
- [ ] Reconcile the [supplemental fixture design](docs/0.9.0/rc5/RECOVERY-FIXTURE-DESIGN.csv) against existing cases and implement uncovered obligations in M1–M5.
- [ ] Rerun affected qualification; both hosted Verify runs on `55be28f` failed. All twelve userspace lanes passed; full release evidence was skipped. See the linked design and receipt.

- [x] Recover `4862751` (parent `2cc806c`) to dev: exact gallery/source verifier passed 1,451 checks; later runtime edits require regenerated captures.
- [x] Split procedure context field ownership and unify selection-origin metadata; exercise typed inputs and fresh recovery. See [focused receipt](docs/0.9.0/rc5/receipts/m1-selection-origins-20261207.json).

## Immediate closeout work

- [x] Independently audit RC5 implementation, delivery and stable release gaps.
- [x] Finish and independently review read-only installer status; commit its
  41 installer / six delivery test receipt without claiming the full matrix.
- [x] Preserve the original 8f0cf6d hosted validation and scoped stress,
  delivery, display/log and exploratory evidence.
- [x] Commit a finite plan and map all 51 work, 24 FIO and 11 fixture items
  in the [current register](docs/0.9.0/rc5/completion-register.csv).
- [x] Enforce and test the open [release-readiness register](docs/0.9.0/rc5/RELEASE-READINESS.json)
  before actual publication; preserve useful ordinary software CI.

## Current procedure and status decisions

Follow [ADAPTIVE-PROCEDURE-DECISIONS.md](docs/0.9.0/rc5/ADAPTIVE-PROCEDURE-DECISIONS.md)
for generic/specialist handling, geometry/PI, scoped reclassification, the complete
workflow, recovery, display/logging and RC5 → 0.9 → 1.0 boundaries.

- [x] Repair package TODO omission and explicit JSON depth bounds (`a57718b`).
- [x] Implement and independently review the useful specialist baseline/read/post
  cap (`c44cbe3`), with no writes, firmware-test starts, detach or false
  intended-system PASS. Repeat its final integrated evidence at freeze.
- [x] Implement and independently review retained progress and truthful
  same-observation Ctrl+C status (`fa8f277`); actual disposable-file capture
  tooling covers stalled, paused, resumed and continuing workers.
- [x] Generate and verify both complete declared capture catalogs at `120d3a1`:
  78 canonical sessions/184 images and six native-control sessions/fourteen images.
- [ ] Regenerate after the visual-review wording correction; map all required
  screens and remaining inventory/local-I/O/firmware/journal actors.
- [x] Reject contradictory native SMART block counts at initial/fresh/recovery
  observations (`527661d`); retain unknowns and PI/data separation.
- [x] Retain explicit self-test requests across unsupported/prohibited/disabled
  steps; distinguish current invocation, editor and newly restored selections.
  The narrow fix has 323 affected and 96 independent passing methods; broad
  canonical settings ownership remains M1 work.
- [x] Decode supported optional READ CAPACITY(16) diagnostic reports; keep
  native vs Linux geometry and protection evidence separate, hold contradictions.
- [x] Implement exact trusted-site, target-bound classification review; preserve
  observations and independent technical/ownership/approval gates. No real
  part equivalences are shipped; final UI and site evidence remain open.
- [x] Add reviewed generic Preserve data action and CLI; preserve unmet ordinary
  requirements and no-write/no-test-start scope. Focused regression and CLI evidence
  pass; final capture/qualification still required.
- [x] Define preferred/strict read-engine selection; keep strict missing work
  visible, do not use an unapproved runtime alternative, tighten legacy stderr-only
  classification. Current native prerequisite and complete source gates remain open.
- [x] Settle RC5 discard ordering: explicitly selected final deallocation for
  eligible SSDs, off by default, after samples/read/applicable cleanup and before
  final assessment. Preserve its separate effect/evidence/physical limits; the
  preparation-stage proposal is not implemented.

## Required before RC5 publication

- [x] Split invocation-only settings/destinations from the immutable procedure
  context (88 → 63 fields); add validatable config template and metadata.
- [ ] **M1:** Finish final classification/selection roundtrip and delivered acceptance.
  Four procedure field owners, canonical selection provenance and observed
  capability ownership are implemented and tested.
- [x] Restore ordinary HP/HPE default full read and selected/required HDD zeroing
  through ordinary gates; detect explicit 3PAR evidence separately. Commit
  `d500212` has 234 passing focused methods; see
  [policy reconciliation](docs/0.9.0/rc5/POLICY-RECONCILIATION.md).
- [x] Implement the common Adaptive/custom/stock/kernel/none inventory,
  literal-argv ordinary-account provider custody and startup inventory editor.
  Focused provider/launcher checks and exact byte capture below; final acceptance
  stays open.
- [ ] **M2:** Finish remaining delivered provider/cancellation/nonsettlement and
  selector/layout variants. Actual ordinary fixture provider and selector
  streams and representative frames are retained.
- [x] Add combined observed actor snapshot and single reached-stage start/terminal
  owner. Keep native progress, local/provider custody, autonomous firmware and
  recording distinct; synthetic evidence remains synthetic.
- [ ] **M3:** Complete remaining phase/producer/backend and exceptional actor acceptance.
  Exactly-once command terminal, blocked-writer status and settled journal
  transitions are implemented and tested. The measured plan-only
  startup regression is corrected with a passing unchanged paired gate;
  repeat at exact final publication freeze.
- [x] Add the four new actual PTY review/editor journeys and executable semantic
  screen map (all 82 registered IDs explicitly accounted for; no implicit closure).
- [ ] **M4:** Close the explicitly remaining 58 registered screen contracts in
  [screen-evidence.json](docs/0.9.0/rc5/screen-evidence.json), and all generated settings/steps. All 82 IDs are now mapped and 24 scoped
  contracts closed; all 172 inherited entries have current work-owner/evidence
  pointers but final per-requirement acceptance remains open. Candidate workflow rejects
  an incomplete screen register; ordinary CI reports the open contracts.
- [x] Correct selected launcher schema ownership and exercise actual RC4 ↔ RC5
  ordinary-user install/upgrade/rollback/downgrade/status/uninstall.
- [ ] **M5:** Execute the isolated hosted administrator-owned rehearsal and final
  four-format/user/system/shell/environment qualification. Actual ordinary
  RC4↔RC5 managed and wheel lifecycle and Bash/Zsh activation/cleanup passed.
- [ ] **M6:** Freeze exact source; execute the [final test plan](docs/0.9.0/rc5/TEST-PLAN.md),
  review all G1–G9 evidence and seal publication-input binding.
  Preserve the measured local performance failures; final mandatory hosted
  performance/native/interpreter/userspace gates and complete screen register
  must pass before publication.
- [ ] **M7:** Publish immutable RC5 through its candidate route; independently
  download, verify and rebuild all assets; preserve latest stable and companion.

## Required before stable 0.9

- [ ] **M8:** Complete the [stable acceptance protocol](docs/0.9.0/STABLE-ACCEPTANCE.md)
  for a named, explicitly authorized support envelope.
- [ ] Record actual per-target HP/HPE work-order effects and physical outcomes;
  the general workshop policy is already clarified and does not need reapproval.
- [ ] Obtain applicable physical/controller/firmware, unassisted-operator and
  company acceptance; never substitute fixtures for those observations.
- [x] Add/test explicit stable recovery compatibility without importing old
  authority or coverage (`c8c48ea`); retain unknown/future/downgrade rejection.
- [x] Correct/test stable workflow path filtering for the actual version owner
  (`c8c48ea`); preserve main-only publication and exact-commit validation.
- [x] Actually dry-build/test RC5, stable 0.9 and 1.0 packages, defaults,
  packaged recovery and ordinary-user delivery lifecycle: 710 passing audit
  checks at `40cd378`, with independent receipt/artifact review. See the
  [bounded rehearsal](docs/0.9.0/rc5/receipts/stable-rehearsal-20261207.json).
- [ ] Freeze the public contracts and finish the remaining system/shell/guest
  lifecycle and stable-source qualification; the rehearsal does not close these.
- [ ] Qualify distinct stable source; complete G11; merge and publish only then.

Conditional formats, new backends/effects, additional platforms and performance
experiments need explicit inclusion/exclusion decisions. They do not silently
expand the release. The current register carries each decision and next step;
this page is navigation, not a second acceptance authority.
