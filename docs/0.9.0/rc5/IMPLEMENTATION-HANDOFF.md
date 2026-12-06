# RC5 implementation handoff — recover from the actual repository

**Prepared:** 6 December 2026 AEDT. The planning phase is complete at the committed dev checkpoint containing this document. No runtime, release, tag or distribution change is part of that planning phase. The next development session implements the plan and qualifies a distinct RC5 candidate. Do not start a second audit from a remembered chat or treat these proposals as shipped functionality.

**Fixture follow-up:** Read [FIXTURE-MATRIX.md](FIXTURE-MATRIX.md) for 57 new synthetic discovery cases, 15 fio classifier cases (one intentionally pending F19), the repaired standalone historical replay and 11 supplemental acceptance items. A partition-only case highlights the difference between the existing generic erase warning and a verified target-specific partition warning. Preserve the former and implement and verify the latter. These test/tool additions do not implement RC5 runtime features. Historical intake and planning-validation receipts describe their original exact trees only.

## Recovery invariants

1. Inspect the actual checkout and remote refs:
   `git status --short --branch`, `git log -8 --oneline`, `git fetch origin`, `git rev-parse HEAD origin/dev`, `git rev-parse v0.9.0-rc.4^{commit}`. Read `AGENTS.md`, `CONTRIBUTING.md` and [WORK_0.9.0.md](../../WORK_0.9.0.md). Preserve any intervening owner or agent changes; never force-push or reset unrelated work.
2. The audited dev intake was `324454c77b0be0d1901df554eae7e67ac5da4fac`, tree `0682ce65a8204b00ebc3cf8ae166b3bf2943d2d0`, runtime-tree SHA-256 `f2b8f2b749fc37b0b39f7a64aaf60661df042263eed5e18dbf6be0aac6130ff8`. It contains `6e165a40fce00bacbceb692f8640660899826933` (postpublication event-lifecycle fix) and deliberately still reports RC4. The published RC4 is **different**: commit `ab611498f3c0c3a3e660eca3ac373bc44a391170`, runtime-tree SHA-256 `55805ae0144ba327f763780d05696f64362bd1220b104cde9d6fe73d9822b3d6`. Latest stable at intake is v0.8.5. Verify again before publishing.
3. Read [intake and defect report](REPORT.md), [design](DESIGN.md), [delivery and OS matrix](DELIVERY-AND-COMPATIBILITY.md), [UX contract](UX-AND-DOCUMENTATION.md) and [ordered plan](PLAN.md). Use [work-items.csv](work-items.csv) as the open implementation ledger, [traceability.csv](traceability.csv) for 172 inherited rows, [screens.csv](screens.csv) for 82 state/transition acceptance entries and [INTAKE.json](receipts/INTAKE.json) for exact observations. This is one active direction, not independent competing designs.
4. Keep published RCs, companion and historical receipts intact. Source-bound claims need their own receipts. The historical hardware/operator G5 remains open independently of the RC5 software gate namespace R5-G0–R5-G11. No physical testing unless separately authorized on named expendable media.

The [planning verification](receipts/PLANNING-VALIDATION.json) checks all inherited IDs, work/screen registers, receipt hashes and local documentation references. Reproduce that *intake-only* check on this planning snapshot with `python3 -B docs/0.9.0/rc5/validate_plan.py --output /tmp/disktest-rc5-planning-validation.json`. Once runtime changes, qualify the new source instead.

The subsequent [fio/backend amendment](FIO-AND-CAPABILITY-STRATEGY.md) adds 24 mapped acceptance items and F19, reproduced with actual exact RC4 and dev supervision. After F01–F04, fix F19 before broad backend refactoring using real diagnostic-prefix-plus-JSON, zero-I/O and strict safety controls; do not broaden generic permission-error fallback. Original [planning verification](receipts/PLANNING-VALIDATION.json) describes the earlier checkpoint before this amendment.

## Start from the red controls

The first implementation commit establishes RC5's distinct development identity in the existing version owner, planned reader/version compatibility and a recovery checkpoint. Identify all consumers before changing the version. Do not create a publication branch/tag at this point. Then add small independent red regressions for F01–F04 (WP01, R5-002–R5-005):

| Reproduced condition at intake | First correction and independent acceptance |
| --- | --- |
| File log enabled + debug display jumps over event 8; debug/debug screen omits journal.open | Application parent sequences one journal-open event after writer readiness. Assert same event IDs, exact shared payloads and contiguous full display/file scope. Assert truthful close and separate final delivery status, no duplicate. |
| Valid debug request rejected during preference/control validation writes prose to stdout | Establish typed output contract before those validation layers. Assert strict JSONL stdout on valid explicit event routes or deliberate empty machine output/nonzero diagnostic upon invalid format; retain original error/exit semantics. |
| Human settings editor can turn the live stdout stream into debug without a separate control channel | Freeze transport/representation when the invocation starts; safe human preferences and offered next-invocation machine mode. Assert human prompts remain usable and machine output cannot be polluted. |
| `--doctor-json` + verbose emits prose mixed into JSON; debug selects different output; complete named log lacks doctor.report; internal `readable` default fails | One typed report event, explicit document vs event stream and no contradictory routing. Assert single valid document across compatible human levels and file levels; structured report retained in complete logs and error before work on conflicting choices. |

Use real protected isolated-file journals and real subprocesses for these controls, with synthetic target fixtures. Keep prior lifecycle, stop/custody, log-backing, exact argv/byte accounting, typed assessment and effect/admission tests. The exploratory audit reports findings; it is **not** a regression pass. The new regression asserts the corrected behavior.

## Reproduction commands

From the trusted repository root, use a fresh disposable output directory. These existing commands are source/static/target-free/synthetic/ordinary-file only; inspect their `--help` if a later implementation legitimately changes a tool's interface.

```sh
evidence_dir="$(mktemp -d)"
python3 -B docs/0.9.0/rc5/audit_baseline.py --root . --output "$evidence_dir/baseline"
python3 -B tools/validate_cli08.py --output-dir "$evidence_dir/cli"
python3 -B -m unittest discover -s tests -p 'test_rc4_contracts.py' -v
python3 -B -m unittest discover -s tests -p 'test_logging_policy_rc3.py' -v
python3 -B -m unittest discover -s tests -p 'test_launcher_090.py' -v
python3 -B -m unittest discover -s tests -p 'test_install_090.py' -v
python3 -B tests/run_suite_08.py --report-json "$evidence_dir/suite.json"
```

For full software qualification, provision the actual interpreter and required native **regular-file** tools (including the real Flexible I/O Tester and working venv/ensurepip). Use the suite receipt for the exact same source, then the native/traceability/paired performance, CLI, full capture and build verification harnesses. Do not run a physical target. A known missing prerequisite generates an explicit failing/unavailable result, not a passing required gate. The current dev `tools/verify_release08.py` check fails its exact-runtime binding because the canonical gallery predates four changed modules. The proper RC5 fix is to regenerate the complete verified gallery from the frozen source, not loosen its hash check.

To reproduce the separate actual-published-asset intake audit, download the six exact RC3/RC4 files named in [audit_delivery.py](audit_delivery.py) and verify their original public release checksums. Run under an ordinary account with venv support:

```sh
python3 -B docs/0.9.0/rc5/audit_delivery.py --assets /path/to/verified/downloads --output "$evidence_dir/actual-delivery.json"
```

This exercises disposable user/custom/portable/venv install, update, rollback, removal and target-free synthetic inspection, not physical devices or system package changes. The exact intake command receipts, original source binding and intentionally mislabelled capture are retained in [receipts](receipts/INTAKE.json).

## Development, closure and release discipline

Follow WP01 through WP10 in dependency order; provision host/interpreter jobs early. On each coherent increment, make a detailed dev commit describing the behavior and why, changed owner/map, migration, red and positive results, exact source, failed/skipped/unavailable checks and next action in the live checkpoint. Advance a work item only with a named acceptance result tied to the relevant source; historical pass evidence is not a new test. Add focused controls at the actual boundary rather than inflate test counts with aliases of the same assertion.

Prefer simple cohesive typed ownership over a framework. Preserve active-device, parent/container/holder, unknown-backing, identity, range and effect checks, the local lease interoperability, actual worker settlement, independent evidence and limited cause-specific recovery. Keep native effects fixed unless the reviewed procedure and separate effect/physical evidence authorize a change. Prefer existing standard-library implementation; no default network, auto-setup or new native backend promises.

Use the final all-interpreter/named-host matrix, real extracted RC4-to-RC5 delivery controls, applied paired performance and long-run stress measurements, registered actual terminal captures and updated start guide. Validate all planned RC5 gates R5-G1–R5-G9 before freezing the distinct exact-source candidate; publish via the actual prerelease route and independently verify all public downloads (R5-G10). RC5's publication may retain explicit external and conditional limitations. Stable 0.9 and 1.0 require R5-G11, including the historical external G5. Do not merge to main to trigger stable publication before those requirements are met. Preserve the 1.0 unset verbose file-log default and all explicit preferences; no new architectural overhaul should be needed merely to change that default.

**First action next session:** recover current dev, establish RC5 version/migrations, reproduce and fix F01–F04, commit and verify the fixes. Then advance the design, not a parallel legacy implementation.
