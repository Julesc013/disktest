# DiskTest 0.8.3 qualification and workshop acceptance

**Historical baseline:** the results and HP/HPE restrictions described here belong to 0.8.3. The operator's corrected HP/HPE workshop policy in 0.8.5 uses a default full read within the common procedure and does not impose a brand-only payload-write/discard ban. Use the [current support matrix](SUPPORT_MATRIX.md), [physical procedure](PHYSICAL_QUALIFICATION.md) and [0.8.5 work record](WORK_0.8.5.md) for the revised contract; this baseline is not evidence that the later source passed its release gates.

DiskTest distinguishes **software release validation**, **physical qualification of a named bench**, and **company acceptance of a unit**. The published release records the first. The supplied physical checklist begins with the other two pending. An executed simulation can prove how the program handles a condition; it cannot measure a drive, controller, cable, cache, protection-tag path or destination array.

This guide explains the evidence available before the first workshop run, how to reproduce it, and the shortest useful path to a qualified deployment. The [support matrix](SUPPORT_MATRIX.md) defines the implemented scope. The [physical procedure](PHYSICAL_QUALIFICATION.md) supplies the full acceptance method, and the [release notes](RELEASE_0.8.3.md) record the actual release results.

## Evidence layers

| Evidence | What actually runs | What a passing result establishes | What it leaves open |
| --- | --- | --- | --- |
| Unit and property tests | Real Python functions, generated inputs and independent invariants | Parsing, exact range arithmetic, restrictions, approval binding and assessment behave as asserted | Unrepresented inputs and actual hardware behavior |
| Closed workflow simulations | Production planning, preflight, dispatch, gates, recovery and conclusion with `SimRunner`/`SimProbe` | Selected effects and outcomes follow the tested observations, including faulty and incomplete cases | Whether a real device produces those observations or honors commands |
| Captured-response replay | Anonymized native responses with recorded provenance, passed through current parsing/planning | Current software interprets those particular captured bytes consistently | The original drive's current condition or missing historical failure reports |
| Process and terminal tests | Real workers, private process groups, pipes, PTYs and isolated filesystem failures | Tested supervision, cancellation, ownership inheritance, output and log behavior work in the test OS | Kernel D-state recovery, hardware queues, all terminals and workshop wiring |
| Native regular-file integration | Installed `dd`, `fio`, filesystem and related utilities against disposable bounded files | Actual userspace syntax, exact byte accounting, tails, corruption detection and file synchronization work in the recorded environment | Raw block-device ioctl behavior, drive cache durability, physical discard, PI or power-loss recovery |
| Terminal captures | Actual synthetic CLI sessions at recorded sizes and settings | The committed buffers and images show the executable's real output at those settings | Human acceptance of every workflow or unrecorded terminal variation |
| Physical qualification | The installed release on authorized expendable workshop drives and the named bench | Recorded device/controller cases satisfy their required observations | Other bench configurations, untested classes or future reliability |

Tests are neither counted as physical cases nor added to a percentage of hardware readiness. Different layers support different claims.

## Machine-checked traceability for all physical checklist items

The physical template contains 19 cases, each with 10 checks. The 0.8.3 software map covers all **190 checklist items** and preserves their `physical_status: not_run`.

[qualification_catalog.py](../tools/qualification_catalog.py) defines the common invariant tests, relevant case regressions and the remaining physical observation for every item. [qualify_software083.py](../tools/qualify_software083.py) verifies those links against a fresh suite receipt. It does not execute hardware commands or edit the physical template.

The verifier requires:

1. A successful schema-2 suite receipt containing the outcome of every executed test method. A failed or skipped subtest cannot turn its parent method into a passing result.
2. Exact matching hashes for the runtime, complete test source tree, complete tool source tree, fixtures, example configuration and physical template.
3. Every referenced test to exist and to have an actual `passed` outcome. A missing, skipped, expected-failure or stale result cannot support the map.
4. Exactly the reviewed physical case/check IDs, with pending approval and every physical result still `not_run`.

The generated report binds the exact input receipt bytes and reports the number of distinct supporting test methods. A test referenced by many checklist items is counted once. Its final fields retain `physical_checks_executed: 0`, pending physical qualification and pending company acceptance.

The validator has its own adversarial tests for stale source, missing or duplicate outcomes, skipped evidence, unbound tools/fixtures, changed templates and attempts to mix physical passes into software evidence. Their miniature receipts are explicit parser fixtures, never published as real execution records.

## New systematic workflow checks

[test_qualification_083.py](../tests/test_qualification_083.py) exercises the production executor across ATA HDD, SCSI HDD, SATA SSD, NVMe SSD, HPE-restricted and protected SCSI cases. These checks supplement the retained regression corpus:

- Change each material setting after approval and confirm that no metadata, payload, deallocation or detach operation starts under that old approval.
- Omit each user-disableable required stage and confirm that the stage remains an acceptance gap and cannot produce PASS.
- Remove individual executable dependencies and confirm that original requirements remain intact and the missing executable is never dispatched. A validated substitute may still satisfy the same requirement.
- Force operation selections on restricted, encrypted, unknown-media, locked and specialist cases and confirm that prohibited effects remain unavailable.
- Inject truncated, timed-out, interrupted, skipped and nonzero completion records into full workloads and confirm that they cannot establish complete coverage or cause an ambiguous writer to be retried.
- Change identity, geometry, protection, policy or signatures after review and confirm that old approval cannot authorize the altered target or effects.

The original tests continue to cover other necessary dimensions: exact tails and interval unions, fresh self-tests, recorded health faults, missing counters, target replacement, same-target contention, child survival, pause/resume, log loss and preservation contracts. The new matrix provides systematic combinations, not a proof of every possible input or interleaving.

## Reproduce the software evidence

Use a development checkout with the documented dependencies. These commands run software, synthetic and disposable-file checks; they do not accept a physical target.

```sh
python3 -B tests/run_suite_08.py --report-json evidence/suite.json
python3 -B tools/qualify_software083.py \
  --suite-report evidence/suite.json \
  --output-json evidence/qualification.json
python3 -B tools/validate_cli08.py --output-dir evidence/cli
```

Run the native regular-file integration using its [documented harness](../tests/native_08/README.md), and reproduce terminal screenshots using [the capture tool](../tools/capture_startup.py). The [terminal gallery](https://github.com/Julesc013/disktest/blob/7404865745692b8fdfa843cf026d56844852dd09/docs/images/index.html) and [source-bound capture manifest](https://github.com/Julesc013/disktest/blob/7404865745692b8fdfa843cf026d56844852dd09/docs/images/startup-manifest.json) include HDD/SSD startup, settings and submenus, work-order/command/help views, restricted and fault conclusions, plain/no-color/dumb output and resize cases at recorded dimensions. An authentic 0.8.1 runtime comparison is labelled separately from current-source captures. The release workflow tests the packaged contents as well as source. Its permanent `VALIDATION.json` asset retains the recorded interpreter versions and executed receipts. Package checksums bind the delivered bytes; a newer source tree must obtain new receipts.

Do not edit the runtime, test, tool, fixture or bound template between the suite run and qualification report generation. The verifier rejects that reuse. Documentation-only changes outside the bound template still need normal link and package checks.

## First workshop session

The first session should answer specific deployment questions before expanding to more devices. Record results against the **installed 0.8.3 package and its SHA-256**, not a nearby development checkout.

| Order | Action | Evidence to retain | Acceptance or next action |
| --- | --- | --- | --- |
| 1 | Identify the bench, kernel, Python, utilities, controller firmware and intended transport | Target-free `--doctor` output and the release checksum | Resolve missing mandatory dependencies; declare the exact bench scope |
| 2 | Choose one authorized expendable ordinary HDD and independently verify its label/native identity | Model, serial/WWN, exact capacity, logical/physical geometry and known protection/security state | Stop if observations conflict or erasure authority is absent |
| 3 | Review the device card, work order, settings and exact commands in the real terminal | Operator notes or approved screenshots; relevant planned omissions | Confirm readable identity/effects/defaults. Enter/0 returns from settings; Start remains deliberate |
| 4 | Complete the ordinary HDD procedure | Native baseline/final evidence, exact written/persisted ranges, self-test completion and final state | One full persisted zero write is not full independent readback; record any additional requirement separately |
| 5 | Complete an eligible SSD procedure | Exact full read and bounded sample evidence; final signatures and any limitations | No unintended full write or discard; keep required gaps visible |
| 6 | Exercise pause/resume and cancel on an expendable target | Same-worker progress, actual pause semantics, final worker exit and incomplete coverage when cancelled | No conflicting follow-on work while a worker remains; no destructive resume from a saved log |
| 7 | Run two independent eligible targets, then try an alias of an already owned target | Separate target-specific histories and refusal of conflicting ownership | Record actual HBA load/temperature/rates; do not infer unlimited parallelism |
| 8 | Exercise a requested log on a separate physical device | Complete file, final synchronization and a clearly bounded isolated failure test | Logging remains optional; a requested failed audit sink must not claim a complete record |
| 9 | Add the protocol/OEM/security/PI classes actually needed by this workshop | Each corresponding physical template row and supporting native evidence | Keep unavailable classes outside the qualified bench scope |
| 10 | Have the engineering and company owners review the retained cases | Named review/reference, supported scope, unresolved limitations and acceptance criteria | Record approvals only when performed; retain 0.8.2 for software rollback |

Temperature safeguards remain **off by default**. Health temperatures are still observations. If the bench chooses enabled safeguards, test their configuration and supervised behavior separately without deliberately overheating hardware.

Use the [JSON template](PHYSICAL_QUALIFICATION_TEMPLATE.json) for the actual record. Fill unknown values with `null`, not zero. `not_applicable` needs a reason. A synthetic result can be linked as software support but must not be entered as an actual drive observation.

## Limits that alternative testing cannot close

The following items have software checks or documented restrictions, but require evidence outside a simulation:

| Remaining item | Why simulation is insufficient | Concrete way to close or limit it |
| --- | --- | --- |
| Drive/controller/bridge compatibility | A model cannot establish the behavior of a particular firmware or connection | Qualify the named bench and representative models; publish that scope |
| Hardware persistence and power loss | A successful userspace flush or regular-file `fsync` does not measure a physical cache | Follow an independently reviewed hardware durability procedure if that claim is required |
| End-to-end PI and broader TCG/Opal state | The current runtime preserves reported fields; it does not implement full tag/key-path verification | Keep those claims excluded until dedicated protocol support and physical validation exist |
| Unusual-format active I/O and native UNMAP/DSM | The needed backends and completion/partial-effect contracts are not implemented | Keep diagnostics/handoff or the existing qualified block route; develop new backends as separately reviewed changes |
| Shared HBA resource limits and cross-host ownership | Cooperative local leases cannot measure load limits or reserve another host's target | Establish bench concurrency limits; use the storage system's own reservation/administration controls |
| Company acceptance criteria and work-order authority | Code cannot decide whether an external business or customer approval exists | Record the authorized owner's criteria and signoff |
| Project license and missing historical originals | Tests cannot choose a legal grant or recreate absent authentic releases | The maintainer chooses the license; [nine historical runtimes are recoverable](HISTORY.md), while original 0.6.0/0.7.0 sources remain absent |

The release's retained partial requirements describe these explicit boundaries and remaining maintenance work. They are not silently converted into passes to make a completion total look better.
