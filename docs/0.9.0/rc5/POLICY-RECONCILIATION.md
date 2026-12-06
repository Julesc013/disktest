# HP/HPE policy reconciliation and first RC5 regression slice

**Reviewed 7 December 2026 (AEDT).** The HP/HPE full-zero restriction introduced
during RC5 development is a regression against an already accepted procedure.
The owner clarification has been recovered and confirmed. No new workshop
permission decision is needed to specify the correction. The restoration landed at `d5002120f4044866f792f26363542dc91dc3e542`: 234 focused
methods pass, and actual synthetic HP default/required-write/3PAR captures
have their expected outcomes. Exact-candidate and physical qualification remain
separate. Sections 2–3 below retain the pre-correction inspection and acceptance
contract; they are not a claim that the erroneous runtime hold still exists.
See the [adaptive decisions](ADAPTIVE-PROCEDURE-DECISIONS.md) for the next
specialist-read, classification and status work.

## 1. Accepted policy and public evidence

On 4 December 2026 (AEDT), the owner clarified that the HP/HPE full-read default
saves procedure time. It is not a blanket write prohibition. Applicable samples
and metadata work remain permitted through the normal gates, and a deliberately
selected or required HDD full-zero stage remains available through those gates.
This is a paraphrase of the confirmed direction; private messages, attachments,
work-order identifiers and target identities are not reproduced here.

The same contract is already recorded in public repository evidence:

- [0.8.5 workshop policy correction](../../WORK_0.8.5.md#hphpe-workshop-policy-correction-added-before-publication)
  explicitly corrects the earlier write/discard ban and distinguishes defaults,
  selected/required work, actual restrictions and missing required evidence.
- [Original requirement DT090-013](../planning/requirements.csv) requires the
  accepted HDD/HP/HPE/SSD defaults and explicit HDD write requirements to remain
  enforceable. It labels this preservation of already shipped behavior.
- [Inherited requirement status](../requirement-status.csv), row DT090-013,
  separately retains eligible explicit HDD writes and restrictive policy/work
  order requirements; [RC5 traceability](traceability.csv) carries the ID forward.

The earlier RC5 inference from an older “no dd write” summary missed the later
clarification and its published implementation contract. The initial plan,
subsequent brand-only hold, and tests that enforce that hold therefore do not
establish the intended policy. No later owner reversal was found in this review.
Historical source-bound receipts remain evidence of what their source actually
did; their passing status cannot validate a wrong acceptance expectation.

| Situation | Accepted contract to restore or retain |
| --- | --- |
| HP/HPE HDD default | Applicable metadata and front/tail samples, with a full logical read as the default full-device pass; no default full zero. |
| Deliberately selected or required HP/HPE HDD zero | Admit only when ordinary target, policy, effect, capability, custody, preservation and fresh approval checks pass; retain exact write, persistence and applicable independent comparison obligations. |
| HP/HPE SSD | Common samples/read procedure without a full-zero stage; optional discard remains subject to ordinary opt-in eligibility, range and approval checks. |
| Real restrictive policy or protected/active/unknown target | Enforce the actual restriction. HP/HPE identity grants no exemption from any independent gate. |
| Required operation cannot run or finish | Retain missing required evidence and the corresponding incomplete/hold result; reads or firmware tests cannot invent a completed write or comparison. |

This workshop direction is not a manufacturer guarantee, target ownership,
approval for an attached drive, or evidence of hardware compatibility.

## 2. Historical pre-correction regression and conflicting controls

The inspection is of dev `2b5c679b853fe92f36bc4aefe761465017041ac5`, whose relevant
runtime still matches the preceding `8f0cf6d` baseline. No runtime test was run
as part of this policy reconciliation.

| Source owner | Current restriction or conflicting expectation |
| --- | --- |
| `disktest_core/plan_model.py`, `derive_policy` | The HP/HPE HDD branch blocks `zero` and `compare` using an unresolved-permission reason even for selected/required work. |
| `disktest_core/plan_model.py`, `_default_operation_keys` | Already distinguishes full-read default from explicit/required HDD zero; preserve this selection contract when removing the later veto. |
| `disktest_core/execution_flow.py`, `Execution.required` | Independently rejects any HP/HPE `dd` payload-write command before ordinary dispatch. |
| `disktest_core/policy_rules.py`, project source and `hp-proliant` guidance | Describes the erroneous hold as an unresolved policy decision. |
| `tests/test_rc5_selection.py` | `test_disputed_hpe_dd_write_is_blocked_at_execution_boundary` treats the brand-only refusal as required behavior. |
| `tests/test_unified_085.py` | Required/selected-zero and explicit-read cases were changed to expect missing write/comparison evidence. |
| `tests/test_capabilities_05.py` | The HPE missing-filesystem-tool case now excludes zero/comparison too; restore independent operation prerequisites in its acceptance. |
| `tools/capture_startup.py`, `tools/verify_release08.py` | The required-HPE-write journey and independent verifier expect exit 3 and the unresolved-permission hold. |
| `tools/qualification_catalog.py` | Named HPE coverage references the hold tests and describes the incorrect policy boundary. |
| `tests/generate_mock_buffers.py` | Still expects required HP/HPE zero, independent comparison and PASS, exposing a conflicting checked-in expectation. |

## 3. Implemented first M1 correction — R5-FIO-24 / DT090-013

This is the first implementation slice in [the completion plan](COMPLETION-PLAN.md),
before broader configuration/backend refactoring. It restores an accepted
contract; it does not introduce a new writer or expand SSD effects.

1. Remove the brand-only planner and execution vetoes and correct their policy
   descriptions. Keep ordinary independent admission, actual command-effect
   validation, target identity, work-order, approval, worker custody, lease,
   active-use, encryption, capability and geometry checks intact.
2. Restore positive synthetic cases for step-selected zero, explicit full-write
   requirement, full comparison, and a matching policy-required full write.
   Independently assert exact completed bytes, applicable persistence and
   comparison, the required-operation set and the final disposition. Check
   explicit full-read interactions without adding duplicate or invented work.
3. Retain default HP/HPE read/sample/metadata and SSD optional-discard controls.
   Keep missing approval, restrictive read-only policy, protected/active/unknown
   targets, missing dependent tools, incomplete writes, failed barriers,
   mismatched comparison, stale approval and unsettled workers as negative
   controls. A different backend cannot bypass an actual restriction.
4. Replace incorrect HOLD test/capture expectations, preserve independent
   negative controls, and update the qualification catalog's exact method IDs.
   Reconcile the already-positive mock-buffer case with the same contract.
   Regenerate source-bound captures through the real harness after runtime
   stabilization; do not hand-edit buffers, images or old receipts.
5. Commit the coherent runtime/tests/guidance correction and retain focused
   execution evidence. Complete the later frozen-source matrix and publication
   gates normally; neither this policy correction nor a focused pass closes them.

Existing focused entry points, from the repository root, are:

```sh
python3 -B -m unittest discover -s tests -p 'test_unified_085.py' -v
python3 -B -m unittest discover -s tests -p 'test_rc5_selection.py' -v
python3 -B -m unittest discover -s tests -p 'test_capabilities_05.py' -v
python3 -B -m unittest discover -s tests -p 'test_one_procedure.py' -v
python3 -B -m unittest discover -s tests -p 'test_admission_08.py' -v
```

These commands are the planned focused acceptance, not newly executed results.
The correction must also map the specific dispatch/custody, comparison and
capture checks it affects under [TEST-PLAN.md](TEST-PLAN.md). A test must assert
the accepted contract independently of whichever behavior currently passes.

## 4. Scope and evidence that remain open

R5-FIO-24 is now a **planned M1 software regression correction with an RC5 and
stable boundary**, plus its existing actual OEM/physical/operator acceptance
in M8. Its external evidence is still required through R5-047/048/051 and
R5-FIX-11. Reclassifying the software defect does not turn those rows into passes.

No device command, target approval, physical measurement, unassisted operator
trial or release occurred in this reconciliation. The physical qualification
template remains unexecuted. Named drives, controller/firmware behavior,
supported geometry, persistence and real operator outcomes require the
[stable acceptance protocol](../STABLE-ACCEPTANCE.md) on separately authorized
expendable media. Retain unknown or unavailable results as such.

The current erroneous runtime hold remains until the tested M1 correction lands.
Treat it as a known prerelease regression, not a workshop rule to preserve or a
reason to request the already supplied general policy clarification again.
