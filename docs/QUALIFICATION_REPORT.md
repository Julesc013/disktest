# Optional qualification reports

**Historical reference for earlier releases.** For DiskTest 0.9 RC14, see [save and verify a record](../source/disktest/README.md#keep-and-verify-an-offline-record).

`--report PATH` requests a new JSON qualification file after an executed procedure. It is independent of the optional text/native evidence log. The example uses a synthetic target. `--no-log` disables the optional operator file. The private Debug journal, job history and decision record remain separate from the requested report.

```sh
python3 run.py --simulate nvme-4kn --job-checked --allow-destructive --yes \
  --no-log --report /safe/output/synthetic.qualification.json
```

For an interactive run, Options → Display and recording → Qualification report selects the destination before testing. After an ordinary completed interactive run, the visible Save report action can export the retained result. Done is the safe default at that completed view; Details shows the retained summary and never issues a new device query. A session already closing after a signal or confirmed quit does not open another optional prompt.

**Firmware warnings.** A drive can acknowledge a self-test while reporting a current health or threshold failure. DiskTest keeps the initial observation, waits for the existing test when safe and seeks fresh final evidence. An unresolved conflict blocks qualification and any later writes or automatic removal. A successful test result alone cannot settle that conflict.

**Reading a partial result.** A completed final health observation can coexist with an incomplete read. Count the union of the current verified intervals. A later checkpoint, the number of bytes attempted and a clean final health summary cannot fill a [gap in coverage](RUN_RECOVERY.md#when-a-read-leaves-a-gap).

**Decision boundary.** The [earlier delivery failure](0.9.0/rc10/CONTINUATION-AUDIT.md#publication-before-mandatory-close) could leave a passing schema-1 export after failed Debug closure. Keep historical records unchanged. For a current qualification, closing the job file prepares a result. The operator file and private Debug journal must also close successfully. A separate private `job-ID.job.decision.json` beside `job-ID.job.jsonl` binds the job chain, synchronized journal hashes, approved procedure, target epoch, evidence digest and result. The CLI verifies this record before showing the result or writing the optional export. Decision files and journals can contain sensitive metadata. Protect them together.

**Reopening the result in the same session.** DiskTest freezes the result, stage and health records, command observations, warnings and detailed display before closing the job. The prepared evidence digest includes this snapshot. Details and Save report use the original decision ID. Each copy gets its own export time, source check and delivery status. The display and the optional JSON document are separate projections. If the report exceeds 16 MiB, the save fails independently and the recorded drive decision remains available. Job inspection after restart cannot reconstruct an unsaved optional export.

**Before publication.** The supervised writer reopens the original private history and journals, checks their recorded identities, sizes, permissions and SHA-256 digests, and verifies any earlier linked segments. It also checks the inputs when reconciling a lost publisher reply. A missing, changed or substituted file at this boundary prevents a successful acknowledgement. Keep every file after the run. The check cannot guarantee future availability or protection against later edits.

**Reading the two parts.** The closed logs finish at the last synchronized event that each level retained. The Result after close field names the decision file. Each approved procedure, including restricted diagnostics, records the original target, job and plan at approval. The decision includes the exact result card and the hashes and lengths of the closed streams. A matching display shows that prefix followed by the committed card and its decision ID. A silent run can retrieve the same card by inspecting the job. A target replacement can change the last observed context, while the decision stays bound to the original target and records why final health was prohibited.

Use `disktest job inspect /absolute/path/job-ID.job.jsonl --json` on the original job path. A missing current decision leaves the job incomplete. A changed digest or a mismatched identity prevents verification. Inspection of the decision checks its relationship to the job chain. It does not reread every external journal or authenticate records against deliberate rewriting by their owner. Never use a pending file to issue another operation or decide that a drive can be removed.

**Independent checks.** A job marked `decision_binding=prepared-v1` stores a digest of the proposed result, evidence, guidance, post and expected journal roles in its closing record. The final decision also covers the closed job hash and synchronized journal receipts. The reader checks the role order, positive lengths and sequences, digest format, exit mapping, displayed verdict, final observation and matching post proof. Earlier jobs may lack the prepared digest. Preserve that distinction when reviewing their evidence.

If the publisher exits without delivering its acknowledgement, DiskTest can verify the existing decision through a second supervised inspection. The files must still be in the verified directory and the result must match exactly. A recovered acknowledgement appears in the post-close receipt. A pending sibling, wrong permissions, conflicting evidence or missing decision prevents this recovery. Keep the full job and original journals for investigation. This check cannot authenticate a fully rewritten set of files or establish physical power-loss durability.

### Keeping a long job together

Inspect the original `job-ID.job.jsonl` even when the directory also contains `job-ID.job.part-00000001.jsonl` and later parts. Copy the entire set, including the matching decision and the original journals. Keep private ownership, filenames and permissions unchanged. An individual part is never a standalone result. Automatic suggestions use a bounded scan, so explicit inspection can be necessary.

The writer changes files before 100,000 records or 128 MiB per file. A record remains limited to 512 KiB. The synchronized `job.segment` record identifies the next part by number. The next record continues the same sequence and digest chain. The inspector derives each sibling name from the root, verifies its identity and content, and carries outstanding actors and interval evidence across the boundary. `segments_verified` counts the files inspected. Missing or substituted parts prevent acceptance. A torn final record can yield an incomplete verified prefix without authority to repeat an effect.

Before publishing, DiskTest checks that the active job still belongs to the same boot and that the mandatory logs and every history part are still present with the verified file identity. Keep these files in place until finalization finishes. The part identities use one rolling digest. Command references, observations and intervals still consume memory as history grows. An older job remains available for inspection after a reboot. It cannot authorize another operation.

Each live job reserves 4,195,328 bytes for closure before admitting work. The job directory needs a verified local filesystem supporting Linux anonymous files (`O_TMPFILE`) and real allocation (`posix_fallocate`). DiskTest checks allocated blocks, keeps the unnamed file open across segments and releases it as closing starts. If the reserve cannot be established, use a suitable persistent off-target job directory. Simulations do not reserve those blocks.

Each intent also checks current space for pending bytes, active actors, new work, closure and the decision, plus available inodes where the filesystem reports a finite count. Other writers can consume space after release. The reserve covers neither the separate activity and Debug streams nor arbitrary record growth.

### Checking a batch handover

From a development checkout, run the following offline check as the ordinary owner of the retained job files. Supply a previously collected roster and an independent account of custody. The tool opens only job histories and their associated decisions. It sends no device commands.

```sh
python3 -I -S -B tools/verify/handover.py /absolute/private/jobs < handover.json
```

The input is a UTF-8 JSON object up to 2 MiB. The three fields are required. The example shows one externally reported loss before a receipt could be collected. Use actual request and job identities from the original roster. Changing the example to a real job ID does not establish a loss.

```json
{
  "requests": [{"id": "first"}],
  "observations": [
    {"id": "first", "job_id": "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa", "custody": "lost", "witness": "exercise-1"}
  ],
  "investigations": {
    "first": {
      "incident": "exercise-1", "first_divergence": "process disappeared",
      "containment": "isolate work", "owner": "exercise reviewer", "next": "reconcile process custody"
    }
  }
}
```

Each request has a unique `id`. A new attempt adds a row with `retry_of` referencing an earlier request and a distinct job. Give each observed request one 32-character lowercase hexadecimal `job_id`, one `witness` and a `custody` of `settled`, `active`, `lost` or `unknown`. Active work needs a supervisor, a `next_check` and an incomplete job. A STOP needs a verified decision and an independent `restriction` of `authority`, `procedure` or `safety`. The observer supplies these assertions. This offline reader cannot establish their truth or freshness.

Missing or unknown custody stays unaccounted. Conflicts or invalid job evidence are disputed. A witnessed loss with no decision counts once as an automation error. Missing investigation fields appear in `investigation_gaps`. Each error stays in `open_errors` until the five investigation fields in the example plus `cause`, `prevention` and `retest` are populated. Check those references independently. A valid audit prints a JSON report and exits 1 for gaps or open errors, otherwise 0. A rejected input fails without a report. No exit, report or historical coverage authorizes operations, clears a batch for stock or approves release.

**Interruption evidence.** A command with recorded intent stays outstanding until a matching settlement proves its state. A successful historical observation needs an ordered admission and launch, matching arguments, one target epoch and matching terminal status. An explicit refusal before launch is distinct from an uncertain spawn. An unrecognized local worker terminal state cannot clear custody. A partial history remains historical even when some of its individual observations were successful.

### Repeating an elapsed software check

Use an ordinary Linux account in a development checkout. Choose a new private output directory on a filesystem with room for every simulated job, console, export and journal. A zero-second request runs one complete wave. The second command rechecks the retained files without launching another simulation.

```sh
python3 -I -S -B tools/verify/shift.py ../shift-proof --width 8 --seconds 0
python3 -I -S -B tools/verify/shift.py ../shift-proof --inspect
```

Use separate new directories and `--seconds 43200` or `--seconds 226800` for a 12-hour or 63-hour elapsed run. The default interval between completed waves is 1,800 seconds. Use `--interval SECONDS` to change it. A final wave may run past the requested minimum. Start with one wave to measure storage use on the host. Keep incomplete directories for diagnosis. Never reuse them for a new run.

The runner fixes the simulator choices and expected results before launch. Each wave has a synchronized roster. An independent observer records child start and exit, checks the displayed decision and delivered digest, verifies current final health against the history and checks the Debug journal. A fresh inspection rejects missing work, duplicate identities, source changes and disagreement between these files. The ATA pending-sector control is expected to fail drive qualification. All other controls must pass. Elapsed time runs from the first roster registration to the last observed worker exit on the monotonic clock. It includes the intervals between waves. Each new roster must follow settlement of the preceding wave. A delayed directory close cannot extend the observed run. The recorded RSS is the largest individual child observation. The byte count includes job histories and Debug journals only.

This check measures repeated software jobs under host load. It does not establish continuous physical transfer, firmware or controller recovery, live production custody, resilience to deliberate rewriting of every receipt or approval for release.

### Measuring controller queue pressure

Run the following commands from a Linux source checkout. The first exercises all nine combinations of 1, 2, 8 and 16 workers sharing one, two or separate queues. The second selects the single most contended configuration. Each line of output is an independent JSON result.

```sh
python3 -I -S -B tools/verify/probe_pressure.py
python3 -I -S -B tools/verify/probe_pressure.py --width 16 --groups 1
```

The [experiment](../tools/verify/probe_pressure.py) runs separate Linux processes with private host files. It connects the production controller queue to simulated HPE recovery. It times admission, deliberate pauses of 75 ms for the first worker and 7 ms for the others, six diagnostic turns per job, and the next ticket after settlement. The first wait starts at the synchronised barrier. The report includes the runtime hash, raw monotonic times, poll count, median, nearest-rank p95, maximum delay, longest revisit interval, process CPU, peak memory and terminal size. Group numbers are synthetic.

The verifier rejects an overlapping same-controller interval, a missing or crossed worker, incorrect ticket order, incomplete read coverage or missing current post. Different groups can overlap. The times depend on the host. They establish neither a hardware performance threshold nor physical controller behaviour. For controlled scheduling and mutation checks use `PYTHONPATH=source:tests:tools:. python3 -B -m unittest test_controller_pacing test_shift_clock`.

## Format and authority

The format is `document_type: disktest-qualification`, `schema_version: 2`. Consumers must check both fields. This is separate from the existing doctor JSON stream and the private settings-recovery format. A report cannot be used to restore approval, resume workers, grant coverage or authorize another target. No new JSON stream is emitted on standard output. Help, doctor, plan-only and other information-only calls do not become qualification runs. A plan-only or unstarted target session has no procedure assessment to export and creates no qualification file.

The `assessment` object is the same immutable assessment used by terminal results and the existing exit mapping. It includes a stable disposition code, exit code, friendly verdict, missing required work and open finding identifiers. The report also contains the selected profile and approved-plan digest, target identity and geometry, observed utility identities, actual observation IDs and capture times, recovery events, stage results, causes, final layout and native activity state. Coverage counts and interval endpoints are exact integer bytes in the exposed logical address space; a reported transfer percentage is not substituted for accepted coverage.

Runtime file bytes are hashed before execution when a destination is selected, and again at export. A changed hash is explicitly disclosed. A late save has no invented pre-execution source observation. These file observations do not claim resistance to a privileged actor changing an already running process.

Schema 2 includes `decision_id` for an executed qualification, `final_observation`, `temperature_events`, `surface_request`, `surface` and `previous_decision`. Use the requested controls and the effective minimum together. A sample or time limit never proves full coverage. Read `assessment.public_verdict` and the disposition before interpreting an exit code. The vocabulary includes PASS, PASS · FAST, HOLD, FAIL, STOP, BLOCKED, INCOMPLETE, DIAGNOSTICS COMPLETE and DISKTEST ERROR. A nonempty `assessment.read_dispute` explains the outstanding read question. A clean later health check cannot restore a disputed interval. A safety stop and a confirmed drive failure can both exit 2. Separate site approval still applies.

## Canonical dispositions and exit mapping

The engine's `DISPOSITION_EXITS`, `OutcomeAssessment` and `outcome_exit` define the stable mapping below. Friendly Result / Why / Next text is a presentation of that assessment and may be more specific to the target or missing evidence. Editing a displayed heading cannot change an executed result. The ordinary assessor gives live safety stops precedence, then device failure, thermal and connection conditions, diagnostic-only scope, missing evidence and finally PASS.

| Canonical disposition | Exit | Meaning and result guidance |
| --- | --- | --- |
| `pass` | 0 | The approved requirements passed. Check the recorded action and coverage. |
| `pass-fast` | 5 | The approved shorter procedure passed. No claim of a complete host traversal. |
| `hold` | 6 | Evidence is outstanding or in conflict. Keep the drive aside for review. |
| `fail-drive` | 2 | Attributable device/media evidence fails required checks; preserve the findings for the workshop's failure disposition. |
| `stopped-unsafe` | 2 | A current safety/identity/use condition stopped work; establish current target and activity before reviewing a fresh plan. |
| `error-thermal` | 3 | Thermal qualification remains incomplete; obtain the required fresh clear evidence. |
| `blocked-requirements` | 3 | A required check cannot currently be satisfied. Review the recorded restriction and outstanding steps. |
| `error-connection` | 3 | Relevant path/transport evidence prevents qualification; inspect the named connection and repeat affected checks on an approved path. |
| `error-diagnostics` | 3 | Local observations/access permit diagnostic collection but not active qualification; resolve the stated condition or review an offered eligible scope. |
| `error-incomplete` | 3 | Required work or evidence is absent or unresolved; completed partial work stays recorded. |
| `diagnostics-complete` | 4 | The requested diagnostics completed. This result provides no active drive qualification. |
| `stop-diagnostics` | 4 | An established specialist route or unsupported native format needs a compatible system; preserve the current format/protection configuration. |
| `stop-local` | 4 | Local checks completed and the intended system still requires separate acceptance. |
| `interrupted` | 130 | The procedure was interrupted with incomplete coverage; review effects and current activity before another approved run. |
| `inventory` | 4 | Retained compatibility code for an inventory-only historical `Outcome`; it supplies no active-test qualification. |
| `limited` | 3 | Retained compatibility code for a historical limited result; it does not imply complete required evidence. |
| `incomplete` | 130 | Retained unassessed/historical incomplete result; it supplies no PASS or permission to continue. |
| `failure` | 2 | Retained compatibility/default failure classification when no more specific assessment applies. |

The last four compatibility codes support existing callers; executed procedures save their canonical assessment rather than parsing friendly text back into a decision. Initial argument/setup errors and informational invocations can return an exit status without an executed procedure report. In particular, help or plan-only exit 0 does not mean that a drive passed. Parse the explicit command purpose, report type, schema and assessment together. The mapping is exercised by [assessment tests](../tests/test_assessment_09.py) and [qualification-report tests](../tests/test_qualification_09.py); current-source pass evidence belongs to the candidate validation receipt.

## Retention and privacy

The qualification file exports retained structured evidence. It does not embed or reconstruct every native stdout/stderr body. An observation's raw-reference hash identifies its original captured bytes; the hash is not the bytes. Where a debug log was enabled, the report references that separate log and states whether its final synchronization is still pending. If earlier native detail was not recorded or was discarded, the retention section says so. Saving later does not turn a partial native history into a complete audit log.

The file includes the selected device's identifiers, recorded work-order reference, tool paths and diagnostic findings. Review and sanitize those values before sharing outside the workshop. Synthetic reports explicitly say `simulated: true`; they do not qualify physical media or an operator workflow.

## Destinations and delivery failure

A destination must be outside the target storage and use a new private regular file. The same target-backing, no-follow path, verified owner, inode, link-count and mode checks used by the evidence logger protect creation and writing. Existing files, symlinks and hard-linked names are never overwritten. A preselected parent that is replaced before export is refused. Change drive clears the report destination and the previous export context; the next target needs a fresh explicit selection.

The actual write runs in a supervised local worker after native target-worker settlement. An unknown active worker prevents export. The file and containing directory are synchronized before a successful delivery is announced. This is not a universal power-loss or storage-device durability guarantee. Volatile storage is identified when the backing check reports it.

A failed write, collision or failed synchronization has a separate Report delivery status. The assessed drive result and its exit code are retained. This optional export introduces no job-required-report policy: an external work order may still require evidence delivery or other acceptance checks. Keep a partial file after failure, choose a fresh destination and use Save again if the session is still available; a retry never overwrites the failed attempt. An invalid preselected destination is rejected before procedure execution.
