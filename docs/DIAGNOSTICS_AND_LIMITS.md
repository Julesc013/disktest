# Diagnostics, recovery, and evidence limits

**Historical reference for earlier releases.** For DiskTest 0.9 RC14, see [diagnostics](../source/disktest/README.md#scrolling-console-and-automatic-diagnostics) and [fault cases](0.9.0/rc14/FAULTS.md).

**RC10 development behavior and limitations:** The [incident recovery and acceptance contract](0.9.0/rc10/RECOVERY-AND-VERDICTS.md) and [stage audit](0.9.0/rc10/STAGE-RECOVERY-AUDIT.md) distinguish implemented bounded read/compare recovery and the narrowly eligible aligned local correction from unqualified hardware, policy and broader stage-recovery cases. A later successful request alone never resolves a previous medium incident; unproven effects remain incomplete. RC9 failed field acceptance; see [postmortem](0.9.0/rc10/POSTMORTEM-AND-PLAN.md). RC10 is not yet an accepted release.

### Selective SAS SSD diagnostics

On an independently mapped SAS SSD with verified block geometry and native SCSI identity, a supported `sg_logs` listing selects the finite read-only SMART profile before a broad attribute query can perturb error counters. SAS describes transport and can carry ATA. An unknown non-ATA-inquiry endpoint first receives a read-only native identity query, while Linux ATA inquiry hints retain the ordinary autodetect route. DiskTest collects SCSI identity, current health and error/self-test logs without requesting vendor attributes or READ DEFECT DATA. Advertised background and SAS-port pages are requested individually through the supported SMART profile. If an advertised VERIFY counter, non-medium counter or temperature is absent from SMART, the exact selected LOG SENSE page supplies a separately retained, validated observation. Missing, malformed, contradictory or failed required evidence remains restrictive. The intentionally unrequested optional grown-defect count is visibly unknown. Previously observed material history cannot be erased by changing the route. If required current evidence or a current idle witness is still unavailable, no automatic start of an active procedure is authorized. A zero progress field with SKSV remains ambiguous unless an actual independent current-state observation resolves it.

The [smartmontools SCSI source](https://www.smartmontools.org/static/doxygen/scsiprint_8cpp_source.html) separates vendor-attribute requests, error logs and optional log pages. The [sg_logs manual](https://manpages.debian.org/bookworm/sg3-utils/sg_logs.8.en.html) documents the read-only page queries.

DiskTest treats a failed command, a missing observation, a connection fault, and a demonstrated media defect as different findings. It preserves the original command and response while collecting additional permitted evidence. A later healthy response does not automatically erase an earlier problem.


## SCSI diagnostic roles and current activity

The exact native temperature-warning configuration field is descriptive, not a temperature fault. An optional general-statistics page rejection may justify a bounded narrower same-target health query. When a background-scan page has been observed, the narrower query also requests that material history. The selective identity/health/error/self-test route avoids vendor-attribute queries that can request grown-defect data; its actual returned fields and continuity still need validation. A missing grown-defect count is not zero.

A fixed REQUEST SENSE reply can mark the field spanning bytes 15–17 as valid. If the declared data ends inside that field, DiskTest reports unknown activity, even if the output includes trailing zero padding. Discovery records H-IDLE and withholds a new self-test or data workload until current evidence resolves the question. See the [SCSI Commands Reference Manual, section 2.4.1.2, table 27](https://www.seagate.com/content/dam/seagate/migrated-assets/staticfiles/support/docs/manual/Interface%20manuals/100293068m.pdf).

A valid zero progress indication in current REQUEST SENSE does not establish idle. A supported distinct descriptor-format observation can answer that question only when its response actually has complete current framing and no adverse or progress state. A readiness status, old completed self-test or healthy summary cannot substitute. Separate counter increases, missing evidence and actual connection/media problems remain restrictive. Paired recovered-error/defect-list records may explain a diagnostic limitation, but a command interval is not conclusive CDB causality and the finding remains open.

Historical SCSI background-scan records describe a reported parameter, address, lifetime, sense and reassignment state. Recovered rewrites and reassignments are not outstanding write requests; unresolved/unknown historical records require acceptance review. A missing or changed history cannot silently clear an observed finding. Existing protected geometry, access, ownership and work-order gates are unchanged.

## What recovery is allowed to do

Automatic investigation is bounded by question-specific deadlines, distinct supported commands and justified repeat limits. It can repeat read-only observations, use a defined alternative, or perform explicitly admitted bounded data replay within the existing approved procedure. Each alternative uses a defined command contract and the same validated device identity. It does not invent command options, install software, change drive security, or reformat a device.

The controller applies **Auto / Ask / Stop** to every optional route. Distinct useful alternatives are not repeats. The repeat limit (0–5) bounds justified repeats of one command or interrupted extent; zero still permits distinct alternatives, whereas Stop disables optional recovery. Current-state and containment checks stay mandatory. Changing syntax cannot reset the original question or deadline. See the [recovery contract](0.9.0/RECOVERY-CONTRACT.md).

A pure settled native interruption may be recovered by exact checkpoint replay, including deterministic zero writes within the original reviewed scope; see [run recovery](RUN_RECOVERY.md#recover-a-settled-surface-interruption). Unknown mutation effects outside that contract, unresolved firmware starts, surviving workers and changed identities stop progression. A cleanly rejected unavailable prerequisite can leave its requirement open while independent approved steps continue.

An addressable I/O fault is investigated before spending the remaining optional budget on supplementary reports. DiskTest can reread a bounded 4 MiB logical window twice, or retest an affected deterministic zero-write window twice if fresh health and the original write scope permit it; successful write retests require cache/persistence barriers, followed by read-only zero comparison where supported. A fresh ATA error log with a decoded LBA or matching NVMe namespace media/integrity error-log entry can supply a logical address. A failed fio request can identify a byte offset; dd's terminal copied count supplies only a candidate boundary. Changing counters without addresses do not identify a physical platter track or flash cell. Confirmed failing media prevents additional diagnostic writes.

Diagnostic work does not claim full-stage coverage. A transient explained interruption can close after complete validated replay. Unexplained I/O errors remain path/media ambiguity even after successful local retests; worsening attributable media evidence can establish FAIL. The result includes the reason and specific next action; do not replace it with a generic pass simply because a later command succeeded.

For temporary scratch setup, the selected partition notification is followed by two views of the exact target and a fresh identity, use and health check between them. Both views must name the same approved parent and prove the intended child path, device number, byte offset and length. Waiting for the reviewed child uses bounded observations of that target. A missing, conflicting or changed view prevents the filesystem or sample write from starting. Cleanup separately verifies an empty target view, an empty signature listing and a repeated empty view. A global udev queue drain is outside both paths. [Partition convergence and receipt rules](0.9.0/rc13/WORKSHOP-PLAN.md#cleanup)

For an unavailable prerequisite, dependent steps remain unrun. Independent final health and diagnostics can still provide useful evidence. They do not substitute for the missing full read, full write, self-test, or other original requirement.

## Reading a finding

| Finding state | Meaning | Effect on qualification |
| --- | --- | --- |
| Investigating or open | The original issue remains unresolved. | Required or unexplained issues prevent a full PASS. |
| Resolved | A specific issue has an explicit closure reason and retained supporting evidence. | That exact issue can stop blocking; other evidence and requirements still apply. |
| Unsupported optional | A specific supplementary observation is established as unavailable. | It does not establish media failure; mandatory observations still must be present. |
| Not applicable | Evidence belongs to another device/path or does not apply to this requirement. | Preserved for audit without attributing it to this drive. |
| Unknown state | An unrecognized classification is not trusted as a closure. | Remains open. |

Historical readable warnings stay in the transcript. Only an exact matching evidenced closure stops such a warning from affecting disposition. The conclusion and approved removal use this same rule. A resolved notice does not grant hotplug/removal authorization or bypass target, persistence, endpoint, and identity checks.

## SMART return status and alternatives

`smartctl` return status is a bitmask, not a simple healthy/unhealthy boolean. In particular, status 4 can mean that a command failed, and may include a checksum or required-observation problem. DiskTest does not generally ignore it.

Recognized read-only supplementary failures, such as a source-known SCT Get Feature Control, selective-log, or optional SCSI report rejection, can cause one narrower same-endpoint query. Its identity, geometry, previously known security state, current health, and self-test evidence must validate independently. Mixed access, transport, checksum, critical, or unknown errors are not cleared by this path. The original native output remains available in the transcript/log.

The exact SCSI message `Device does not support General statistics and performance logging` is one recognized absent optional page. A complete independent core response can recover the necessary observations. Unchanged, structurally valid historical reserved/abort-type records remain uninterpreted history; they are neither a new test failure nor completion credit for a newly requested short/long test. Current SCSI activity is established separately. Changed, newly introduced, active, failed or malformed history cannot inherit the old recovery.

A narrower query is accepted only for what it actually supplies. An unknown grown-defect element count stays unknown if the drive reports only a byte length in an undecoded format. DiskTest never treats one byte as one defect or missing telemetry as zero defects.

For SCSI flash, wear percentage and pending-defect count are distinct facts. Native non-medium errors are tracked separately from media errors. A stable historical non-medium count alone does not condemn a drive. An increase requires investigation; disappearing or decreasing counters do not silently erase earlier evidence. Undocumented JSON aliases are not interpreted as established metrics.

### Continuing with a missing observation

If supported recovery cannot supply a required health observation, DiskTest first retains any independently safe work already permitted by the plan. The executor evaluates that operation's prerequisites rather than turning every diagnostic failure into a global stop. A useful full read still cannot satisfy an original full-write or missing-health requirement.

An eligible **`H-DIAGNOSTIC-EVIDENCE`** exception can authorize the displayed host workload when identity, geometry, ownership, required security observations and current activity have been established independently and the remaining condition is a bounded missing-health observation. The review names the cause, changes to permitted operations and final qualification limit. One explicit Yes approves and starts that target-bound scope; No, the initial default, grants nothing and opens the quit question. No at that question returns to the pending decision. A blank Enter in line mode uses the default; in keyboard mode Enter selects the currently focused, bracketed choice. Accepting the scope does not require a second approval. The record binds the underlying evidence state; it cannot excuse a later new fault or changed target. Firmware self-tests, discard and removal still require their own applicable observations.

The missing observation remains missing. The original command responses and completed coverage are retained, and a required unresolved health gap keeps the final result at **DISKTEST ERROR**. A real media/path fault, checksum/unreliable observation, unknown identity/geometry/ownership/activity, unresolved required security observation, unsupported backend or ambiguous outstanding mutation is not turned into permission by this exception. See [settings and policy](SETTINGS_AND_POLICY.md#implemented-exceptions) for the complete attestation scope.

**Operator action:** Review an offered eligible exception only for its stated scope, or use the listed supported alternate host/tool path. Preserve the final DISKTEST ERROR and raw responses when required evidence remains missing. Do not reformat, clear protection, reset a counter, or unlock a drive merely to obtain a green result.

Local unresolved access/evidence conditions use **DISKTEST ERROR — DIAGNOSTICS ONLY** and exit 3 when no active procedure is available. **STOP — DIAGNOSTICS ONLY** and exit 4 describe an established specialist route or unsupported native format where only information can be collected. Eligible built-in EMC, Sun and 3PAR preservation routes can instead complete baseline observations, a full logical read and post-checks without writes or firmware-test starts. Exact local completion reports **STOP — LOCAL CHECKS COMPLETED** (`stop-local`, exit 4) while retaining intended-system acceptance. Only those separately sourced system obligations are deferred; another missing requirement, open notice or fault keeps its stronger hold/failure disposition. None of these STOP labels is PASS or intended-system qualification. Identity, ownership, activity, geometry and all other applicable admission gates remain binding.

## Kernel and concurrent-drive evidence

When available, DiskTest captures a journal cursor with the host boot ID and monotonic time before workload. Structured journal messages are processed as separate events; multiline details remain attached to their own message. DiskTest never clears the shared kernel log.

An explicit fault for another disk does not become a fault for the selected drive merely because both share an HBA. An actual shared-controller reset or target-path fault still requires investigation. Unattributed material faults remain unresolved instead of being guessed away. A help message explaining how to suppress hung-task warnings is not itself a fault; a real hung-task event containing the same help text remains a fault.

If a journal cursor is unavailable, the bounded time-window fallback states its limitation. Clock changes, missing permissions, limited retention, and dropped/truncated evidence can limit what was observed. The absence of retained kernel events is not proof that no transport problem occurred.

**Operator action:** For `DISKTEST ERROR — CONNECTION`, inspect the target cable, bay, bridge/HBA, and shared path identified in the evidence. Preserve the failed run before testing again through a known working path. The earlier transfer error remains evidence even if a later run succeeds.

## What a full PASS does and does not establish

A full procedure PASS requires the originally required work and evidence, exact applicable coverage, no unresolved required finding, and no current unsafe, media, thermal, or path disposition. Skipping a step or approving a safe exception does not manufacture its missing evidence.

A successful whole-device zero write establishes accepted and persisted write coverage according to the implemented device-scoped barriers. It is not an independent readback verification. A full read establishes read coverage; it does not prove write behavior. Optional additional comparison must be separately selected and completed if needed.

This software cannot certify every firmware, bridge, HBA, controller, or protection implementation. It preserves uncertainty and directs unsupported cases to a suitable supported machine or specialist procedure. Kernel-blocked I/O cannot be made universally interruptible by a Python process; the supervisor retains containment and ownership when a worker cannot be confirmed exited.

## How the tests are labelled

Recorded field replay uses anonymized derivatives of supplied command responses with the exact captured option set. Identifiers and host details are consistently replaced, and the target endpoint is remapped into a synthetic host. The fixture manifests distinguish original provenance hashes from the distributed transformed bytes. The replay harness rejects a request for an alternate query unless its original response was actually captured. This prevents a response to an expanded SMART query from being falsely presented as a captured narrower-query response.

Synthetic scenarios separately inject documented command shapes, failures, concurrent events, and malformed observations. Their previews are real executions of the software with simulated command results. They demonstrate software flow and formatting; they do not demonstrate performance or physical qualification of real drives.

The release validation report identifies the interpreters and checks actually run. Unit, fixture, subprocess, and preview tests are software evidence. Live hardware acceptance remains a separate bounded rollout, preserving each tested disk's intended sector, PI, security, and encryption configuration.

## Primary references

- [smartmontools SCSI output source](https://www.smartmontools.org/static/doxygen/scsiprint_8cpp_source.html): grown-defect byte/count semantics, pending-defect count, SCSI endurance, and the exact native non-medium counter output.
- [smartmontools ATA output source](https://www.smartmontools.org/static/doxygen/ataprint_8cpp_source.html): read-only SCT Get and selective-log diagnostics.
- [smartctl manual, published by Debian](https://manpages.debian.org/unstable/smartmontools/smartctl.8.en.html): return status bitmask and command definitions.
- [smartmontools releases](https://github.com/smartmontools/smartmontools/releases): version-dependent normalized endurance/spare fields.
- [systemd journal fields](https://www.freedesktop.org/software/systemd/man/253/systemd.journal-fields.html): cursor, monotonic timestamp, and boot identity.
- [journalctl options](https://www.freedesktop.org/software/systemd/man/256/journalctl.html): boot selection, cursor boundaries, and structured output.

## Thermal observations and continuity

The behaviour below describes the integrated runtime. The [RC10 bench rule](0.9.0/rc10/README.md#bench-temperature) removes the isolated thermal veto when safeguards are off. The [fixture comparison](0.9.0/rc10/CONTINUATION-AUDIT.md#thermal-decisions) distinguishes a temperature warning from an independently failed health role.

Temperature safeguards default off. A numeric temperature or exact NVMe temperature-only critical flag does not by itself interrupt otherwise authorized work in off mode. Optional missing/malformed temperature data is retained separately. With safeguards off, an isolated temperature warning remains advisory at final qualification too. Mixed critical bits, other health failures and limits enabled by the operator still apply.

Previously established NVMe `critical_warning`, `available_spare` and `available_spare_threshold` fields must remain comparable before/after observations. Losing them produces an evidence hold even if a generic overall-health Boolean says passed. The program does not replace them with zero. Fields absent at both endpoints create no invented counter history.
