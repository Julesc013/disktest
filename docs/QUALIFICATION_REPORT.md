# Optional qualification reports

`--report PATH` requests a new JSON qualification file after an executed procedure. It is independent of the optional text/native evidence log. For example, this command uses a synthetic target and creates only the explicitly requested report:

```sh
python3 disktest.py --simulate nvme-4kn --job-checked --allow-destructive --yes \
  --no-log --report /safe/output/synthetic.qualification.json
```

For an interactive run, Options → Display and recording → Qualification report selects the destination before testing. After an ordinary completed interactive run, the visible Save report action can export the retained result. Done is the safe default at that completed view; Details shows the retained summary and never issues a new device query. A session already closing after a signal or confirmed quit does not open another optional prompt.

**Known development limitation.** On [8bc8d3f](0.9.0/rc10/CONTINUATION-AUDIT.md#publication-before-mandatory-close), a simulated private Debug close failure left a schema-1 report marked `pass` while the process reported incomplete delivery. Do not use that file alone to authorize release. Verify the mandatory records and actual process outcome. The [single decision contract](0.9.0/rc10/README.md#durable-evidence-and-one-decision) is pending implementation.

## Format and authority

The format is `document_type: disktest-qualification`, `schema_version: 1`. Consumers must check both fields. This is separate from the existing doctor JSON stream and the private settings-recovery format. A report cannot be used to restore approval, resume workers, grant coverage or authorize another target. No new JSON stream is emitted on standard output. Help, doctor, plan-only and other information-only calls do not become qualification runs. A plan-only or unstarted target session has no procedure assessment to export and creates no qualification file.

The `assessment` object is the same immutable assessment used by terminal results and the existing exit mapping. It includes a stable disposition code, exit code, friendly verdict, missing required work and open finding identifiers. The report also contains the selected profile and approved-plan digest, target identity and geometry, observed utility identities, actual observation IDs and capture times, recovery events, stage results, causes, final layout and native activity state. Coverage counts and interval endpoints are exact integer bytes in the exposed logical address space; a reported transfer percentage is not substituted for accepted coverage.

Runtime file bytes are hashed before execution when a destination is selected, and again at export. A changed hash is explicitly disclosed. A late save has no invented pre-execution source observation. These file observations do not claim resistance to a privileged actor changing an already running process.

## Canonical dispositions and exit mapping

The engine's `DISPOSITION_EXITS`, `OutcomeAssessment` and `outcome_exit` define the stable mapping below. Friendly Result / Why / Next text is a presentation of that assessment and may be more specific to the target or missing evidence. Editing a displayed heading cannot change an executed result. The ordinary assessor gives live safety stops precedence, then device failure, thermal and connection conditions, diagnostic-only scope, missing evidence and finally PASS.

| Canonical disposition | Exit | Meaning and result guidance |
| --- | --- | --- |
| `pass` | 0 | Required tests completed; use the recorded work order for separate deployment/company acceptance. |
| `fail-drive` | 2 | Attributable device/media evidence fails required checks; preserve the findings for the workshop's failure disposition. |
| `stopped-unsafe` | 2 | A current safety/identity/use condition stopped work; establish current target and activity before reviewing a fresh plan. |
| `hold-thermal` | 3 | Thermal qualification remains incomplete; obtain the required fresh clear evidence. |
| `hold-connection` | 3 | Relevant path/transport evidence prevents qualification; inspect the named connection and repeat affected checks on an approved path. |
| `hold-diagnostics` | 3 | Local observations/access permit diagnostic collection but not active qualification; resolve the stated condition or review an offered eligible scope. |
| `hold-incomplete` | 3 | Required work or evidence is absent or unresolved; completed partial work stays recorded. |
| `transfer-diagnostics` | 4 | An established specialist route or unsupported native format needs a compatible system; preserve the current format/protection configuration. |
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
