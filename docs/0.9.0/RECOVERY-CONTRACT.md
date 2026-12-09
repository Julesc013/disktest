# Optional recovery contract in 0.9

The controller owns optional recovery for one invocation. A route is bound to the original command observation and target epoch. Failed alternatives carry that original route identity; changing adapters cannot obtain a fresh allowance. A foreign invocation cannot reuse the decision or route.

`retries` means additional native attempts, not total attempts. Its range remains 0–5. Each route is capped by this preference and its code-owned maximum below. All routes share `min(16, 8 * retries)` additional commands. The original attempt, already selected ordinary work, containment, target identity/current-use observations and required completion polling are distinct from optional recovery. An optional health recheck during cooling, investigation or waiting is charged; multiple protocol queries in one investigation are separate attempts.

| Route | Additional command cap | Time bound | Scope |
| --- | --- | --- | --- |
| Optional command syntax | 2 | 90 seconds | Supported read-only equivalent argv, unchanged endpoint |
| Async read initialization | 1 | Existing approved workload deadline | Same exact read range, psync/depth 1, only proven pre-transfer engine rejection |
| SMART optional page/core/trace | 2 | 90 seconds | Same endpoint/type, complete required core evidence retained |
| Inventory optional column | 1 | 30 seconds | Same selected target, optional output column removed |
| Kernel cursor syntax | 1 | 45 seconds | Same journal observation scope |
| Exact failing diagnostic range | 2 | 120 seconds | Aligned window (normally at most 4 MiB) at a validated address or candidate request boundary; no qualification coverage |
| Settled surface resume | retries preference | Existing approved workload deadline per attempt | Same exact original range or admitted overlap; no unproved in-flight credit |
| Deterministic zero retest | 2 | 120 seconds per attempt | Exact bounded window of the failed authorized zero write, with fresh effect admission and required barriers; no qualification coverage |
| Cooling | retries preference | Existing cumulative cooldown ceiling | Bounded health recheck; threshold and target gates remain mandatory |
| Previously active firmware test | retries preference | Existing firmware wait deadline | Observe prior activity; never credit it as this invocation's requested test |
| Post-stop or setup investigation | retries preference | 225 seconds | Read-only observations; no state-changing repair, reset or installation |
| Independent continuation | retries preference admission | Fresh admission before continued work | No additional native command is spent merely selecting an unattempted, already approved independent step; failed requirement stays open |

Optional routes have three policies. Auto admits an eligible bounded route without prompting. Ask requires an explicit interactive decision, defaults to No and records one decision for that route. An unattended Ask invocation does not become Auto. Stop, zero allowance, exhaustion, output/evidence failure and unresolved native custody admit no optional command. Cooling retains the existing route-specific confirmed-quit behavior; declining a syntax or investigation alternative retains the original result and leaves its requirement unresolved.

A reservation is made immediately before dispatch. A refusal before any launch is refunded. An attempted launch, including failure, consumes the allowance. Absolute monotonic route deadlines limit both admission and native command timeout, so selecting another syntax cannot restart the clock. The event stream records proposal, decision, reservation, release and attempted command with route/shared counts. It is available as `Outcome.recovery_events` and on `Runner.recovery_controller.events` before an Execution exists.

The generic recovery grammar admits only built-in read-only adapters. The separately guarded surface-resume and surface-retest routes require the original owned terminal observation, exact command scope, target epoch, settled worker and a fresh effect gate; they can repeat the original deterministic data operation or exact sample, never invent or widen its approved effect. Other metadata/data writes, deallocation, firmware starts, cache/state changes and arbitrary executables remain rejected. Initial approved firmware starts and their normal completion polling are ordinary selected work; they remain available with Stop or retries=0. Optional recovery of an earlier busy state is a separate route. No recovery path installs tools, unlocks or reformats drives, resets a controller, or replays an ambiguous write.

## Evidence and interpretation

Every material active command cause remains present. Known structured identity, explicit history/example text, zero counters and the SCSI cumulative Non-medium error counter do not become fresh path errors through substring matching. The normal health-delta assessor still interprets changes in cumulative fields. Actual simultaneous transport, connection, medium and unrecovered-read errors forbid a capability-only alternative. A later successful diagnostic cannot erase a path/media finding or satisfy omitted host coverage.

Mandatory safety observations occur under the controller's explicit safety context. This is narrowly used for identity, geometry, current consumers and autonomous activity needed to admit or contain work. An optional replacement of a failed safety query still creates a recovery route and is charged. The code does not treat a missing observation as proof of idle or stable state.

## Requirement mapping and qualification boundary

This increment implements the shared route policy/accounting in **AM090-011, AM090-012, DT090-007, DT090-022, DT090-025, DT090-026, DT090-027 and DT090-028**, together with the existing common effect/target gates and the preceding mixed-cause increment. **DT090-005** is exercised by the positive same-range read fallback. These are implementation mappings, not a statement that all cross-cutting acceptance requirements are closed: strict completion provenance is the following R3-07 increment; procedure defaults/conditional capabilities and approved-plan fingerprints remain the R3-08/09/10 audit boundary.

The focused receipt exercises each actual implemented route, including accepted/declined and unattended Ask, Auto, Stop, zero and shared exhaustion. It also covers malformed/partial/mixed causes, exact cause-specific closure, native worker integration, captured field replay and existing default procedure gates. It does not qualify a physical device, a new native NVMe self-test status adapter, a new HBA pass-through route or novice interaction. Those conditional adapters are not silently enabled by this controller.
