# RC10 planning experiments on the preserved RC9 runtime

12 December 2026 AEDT. Run from the root of `d0d1adc26eb9e39e5e621148d67807e6aa526911` with Python 3.12.16. Both commands finished with process status 0. The probes print the observed behavior, including defects. No target, privileged action, native workload or RC10 code was used. These probes do not replace the independent W2 cases. All identities in the commands are invented.

## Selection, causes, settings and release policy

```sh
PYTHONPATH=tests python3 -B - <<'PY'
from pathlib import Path
from disktest_core import disk_health as dh, models, operator_review, runtime_errors
from disktest_core import command_contracts, completion_checks, saved_settings as ss
from tools import validation_lanes as lanes, delivery_formats, source_metadata

def check(label, function, *args):
    try:
        print(label, "accepted", function(*args))
    except runtime_errors.CheckError as exc:
        print(label, type(exc).__name__, str(exc))

dev = models.Device("/dev/synthetic", model="A"*16, serial="TEST-123")
dh.reconcile_native_identity(dev, {"device":{"protocol":"ATA","type":"sat"},
    "serial_number":dev.serial,"model_name":"A"*16+"-FULL"})
print("reconciliation", dev.model, dev.reasons)
check("same", operator_review.check_target_selection, dev, {"model":"A"*16, "serial":dev.serial})
check("wrong", operator_review.check_target_selection, dev, {"model":dev.model, "serial":"OTHER"})
check("health", completion_checks.validate_stage_completion, "baseline", [], {"health_available":True}, None)
for err in ("No data available", "Input/output error"):
    print(err, command_contracts.command_failure_causes(models.CommandResult(["dd"],1,stderr=err)))
prev, rc = "0.9.0-rc.9", "0.9.0-rc.10"
for v in (prev,rc):
    print(v, lanes.baseline_reference(v), lanes.baseline_commit(v), delivery_formats.format_schema(v))
    check("read RC9", ss.recovery_settings_semantics, prev, v)
    check("self read", ss.recovery_settings_semantics, v, v)
print("current runtime", source_metadata.runtime_binding(Path("."))["runtime_tree_sha256"])
PY
```

Observed output

```text
reconciliation AAAAAAAAAAAAAAAA-FULL []
same IdentityConflict Selected inventory row changed (model). No work approved; refresh and select the physical drive again.
wrong IdentityConflict Selected inventory row changed (serial). No work approved; refresh and select the physical drive again.
health CheckError Health assessment has no captured SMART observation
No data available ('command',)
Input/output error ('path-or-media',)
0.9.0-rc.9 v0.9.0-rc.8 840b189a5555903ac989dfbb03f5909ce1127898 2
read RC9 accepted settings-rc3
self read accepted settings-rc3
0.9.0-rc.10 v0.9.0-rc.7 002ef53ffe07167a6334713125ac702bafb2b03f 2
read RC9 CheckError Recovery settings from DiskTest 0.9.0-rc.9 are not supported by 0.9.0-rc.10; keep the old evidence and select settings afresh
self read CheckError Recovery settings from DiskTest 0.9.0-rc.10 are not supported by 0.9.0-rc.10; keep the old evidence and select settings afresh
current runtime 2b21f4a48d8d2d7328773d2b7bcd5a95f6e985e97ccd4cf8506890b676eb6c83
```

The full model reconciles before the selector rejects it. Retain the genuine mismatch and missing-source refusals. An actual read command still needs contextual attribution. The prospective RC10 argument demonstrates a fallback to RC7 and missing explicit settings contracts. Delivery schema 2 alone covers neither.

## Stage, generation and pattern counterexamples

```sh
PYTHONPATH=tests python3 -B - <<'PY'
from test_completion_09 import CompletionContractTests
from disktest_core import command_builders as cb, runtime_errors
import json

case = CompletionContractTests()
case.setUp()
try:
    dev, ledger, scope = case.device, case.ledger, case.scope
    def sample(offset, size):
        cmd = cb.fio_commands(dev, dev.path, offset, size, "sample")[0][0]
        data = {"jobs":[{"read":{"io_bytes":size},"write":{"io_bytes":size},"error":0}]}
        return case.source(cmd, stdout=json.dumps(data), stderr="")
    def barriers():
        return [case.source(argv,stderr="") for argv in cb.flush_commands(dev,dev.path)]
    def record(kind, source, step="tail", **extra):
        return ledger.record_range(kind,0,4096,source,step=step,scope=scope,**extra)
    def observe(label, fn):
        try:
            fn()
            print(label, "ACCEPTED")
        except runtime_errors.CheckError as exc:
            print(label, "REJECTED", str(exc))
    first = sample(0,4096)
    for kind in ("compare","read","write"):
        proof = record(kind,first)
    pair = barriers()
    observe("reversed barriers",lambda:record("persist",pair[::-1],dependencies=[proof["id"]]))
    observe("other stage barriers",lambda:record("persist",pair,"zero",dependencies=[proof["id"]]))
    pair = barriers()
    record("persist",pair,dependencies=[proof["id"]])
    second = sample(0,4096)
    record("write",second)
    observe("tail with stale proof and wrong half", lambda:ledger.record_stage(
        "tail","sample-integrity",[first]+pair+[second],{}))
    print("tail sample coverage",case.outcome.coverage)
    crc = sample(0,8192)
    ledger.record_range("compare",0,8192,crc,step="compare",scope=scope)
    observe("CRC as zero compare stage",lambda:ledger.record_stage("compare","full-expected-data-comparison",[crc],{}))
    print("compare-only assessment", ledger.assess(["compare"],"ordinary").verdict)
    observe("duplicate source",lambda:record("read",first))
finally:
    case.doCleanups()
PY
```

Observed output

```text
reversed barriers REJECTED Completion commands were not captured in their required sequence
other stage barriers ACCEPTED
tail with stale proof and wrong half ACCEPTED
tail sample coverage {'compare': [(0, 4096)], 'read': [(0, 4096)], 'write': [(0, 4096)], 'persist': [(0, 4096)]}
CRC as zero compare stage ACCEPTED
compare-only assessment PASS — PROCEDURE COMPLETED
duplicate source REJECTED This command already supplied that completion kind
```

This directly exercises the bound ledger with the existing synthetic runner and its blocked subprocess fixture. It deliberately supplies inconsistent stage associations. The endpoint has 8,192 bytes. A 4,096-byte tail should start at 4,096. Only the lower half has evidence, and a later write there has no new barriers. The earlier write also supports a persist claim in a different stage. Finally the test passes a CRC sample result as full zero comparison evidence and asks the assessor about a deliberately reduced requirement list. That isolated predicate accepts it. No ordinary UI route to a false drive PASS was demonstrated. The existing checks for reversed barriers and duplicate sources still reject both controls.

W2 must split these cases, including separate stale-only and wrong-offset-only controls. Exercise the real generated plan with all requirements, supervised receipts and final projection. Bind the obligation to the plan, stage instance, endpoint, range, expected pattern, ordered effect generation and allowed native verification mode. A command may legitimately prove multiple aspects of one sample. It cannot prove a different pattern, a different stage or multiple independent observations.

## Independent tail variants

The external oracle requires the final 4,096 bytes of an 8,192-byte synthetic endpoint with current proof for the last write. Each trial starts from a new fixture. RC9 has no corresponding planned-range argument on this stage validator. The isolated fourth case records a new write without a new accepted compare or barrier pair. Only the first case should close that obligation.

```sh
PYTHONPATH=tests python3 -B - <<'PY'
from test_completion_09 import CompletionContractTests
from disktest_core import command_builders as cb, runtime_errors
import json

def trial(offset, size, rewritten):
    case = CompletionContractTests()
    case.setUp()
    try:
        dev, ledger = case.device, case.ledger
        def record(kind, source, **extra):
            return ledger.record_range(kind,offset,size,source,step="tail",scope=case.scope,**extra)
        def sample():
            cmd = cb.fio_commands(dev,dev.path,offset,size,"sample")[0][0]
            data = {"jobs":[{"error":0,"read":{"io_bytes":size},"write":{"io_bytes":size}}]}
            return case.source(cmd,stdout=json.dumps(data),stderr="")
        s = sample()
        for kind in ("compare","read","write"):
            w = record(kind,s)
        pair = [case.source(a,stderr="") for a in cb.flush_commands(dev,dev.path)]
        record("persist",pair,dependencies=[w["id"]])
        sources = [s]+pair
        if rewritten:
            later = sample()
            record("write",later)
            sources.append(later)
        ledger.record_stage("tail","sample-integrity",sources,{})
        return "accepted"
    except runtime_errors.CheckError as exc:
        return str(exc)
    finally:
        case.doCleanups()

for row in [(4096,4096,False),(0,4096,False),(6144,2048,False),(4096,4096,True)]:
    print(row, trial(*row))
PY
```

Observed output

```text
(4096, 4096, False) accepted
(0, 4096, False) accepted
(6144, 2048, False) accepted
(4096, 4096, True) accepted
```
