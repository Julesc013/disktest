# Offline RC14 development

These [engineering cases](../TODO.md) cover a single procedure and multiple test providers. The launcher still selects RC13. No station is enabled for physical work. The rehearsal accepts only fictional inputs. The [four traces](checks/test_journeys.py) describe externally observable choices. The bench models tiny durable samples in memory and larger transfers symbolically. The synthetic [trial data](checks/trial.json) exercises the confirmed 50% used warning and 100% rejection. Recovery exposure remains editable. The fixture spare value, write allowances and mocked provider identities remain specific to the tests.

From the repository root run the following command with a standard Python interpreter.

```sh
python3 -IB -m unittest discover -s rc14/checks -t . -v
```

The [earlier design examples](../docs/0.9.0/rc14/ACCEPTANCE.md) remain independent. A01 compares an approved sample before the zero. A02 is the regression with a temporary label. It must reach an independent raw read once safe. A03 separately exercises an eight-block gap in a full zero and a one-block read incident at 11 TB. A04 loses the original permission and only monitors the returning drive. Both a mid-run change of identity and a missing write barrier must prevent PASS.

## Try the disposable rehearsal

From a Linux checkout run `python3 -IB rc14/checks/rehearse.py` for the guided terminal or `python3 -IB rc14/checks/rehearse.py --scripted verify` for one complete fictional order. The scripted choices are `auto`, `read`, `write`, `verify` and `smart`. The rehearsal accepts no target path. By default the private test files expire at exit. Only an explicit request retains the journal. Health, firmware and inventory are injected. Intake and closure inspect bytes in the temporary file. A simulated PASS has no hardware meaning.

For a guided example select 1, enter a fictional six-digit order and its brand, choose a recording level, change the long step if desired and type `start` at the current preview. Ctrl+C opens the control panel between steps and while a supervised helper is active. An unsubmitted elective effect can be cancelled. A running helper stays owned until settlement. The panel distinguishes a pause request from a confirmed pause. Resume continues the current order. Finish or End preserves outstanding claims and enters review after safe settlement. If the panel offers a method, `skip` defers that method. At review use `details`, `report`, `retry METHOD`, `reopen` or `exit`. For example, after deferring the write sample, type `retry write` and review the remaining allowance. Only `approve` accepts the retry. Declining leaves the prior review intact. The installed launcher is unchanged.

To print just the private text report, run this from the checkout.

```sh
python3 -IB rc14/checks/rehearse.py --scripted verify --report
```

The report includes the order, workload, intent and effect history, elapsed seconds, selected health evidence, content digests, outstanding work, charges and last witnessed assessment. It excludes unacknowledged records. The final SHA-256 covers all preceding bytes in the UTF-8 report with LF endings. This detects a changed copy if you have the original digest. It does not authenticate the author. The journal digest refers separately to the original acknowledged frames. The report cannot grant approval or resume an order.

### HPE SAS SSD example

```sh
python3 -IB rc14/checks/rehearse.py --fixture hpe-ssd --scripted read --report
```

This checks the reported post-label sequence in one session. The example reserves a fictional child, creates a paired GPT in a private 65,536-byte file, injects confirmed idle and a non-medium count change from 10 to 11, investigates the path, reads the whole file under child supervision and removes only the witnessed metadata. The final steps exercise a 512-byte sample, wear, independent layout and fresh health. The hardware identity, child notifications, counter values and path explanation are simulated. The 68,608 metadata bytes include creation and removal. No sample or metadata allowance from this example applies to a real SSD.

Use `--fixture hpe-ssd` on its own for the terminal. Auto and Read are eligible on this test profile. SMART, Verify and Write conflict with the fixture's permitted scope. A blocked optional screen can degrade independently of the session. If a requested report cannot be delivered, the scripted interface reports incomplete output and exits with status 3.

### Direct SAS examples

These profiles send real aligned transfers to newly created regular files. The host inventory, command responses, controller observations and drive are fictional. None of the commands takes a device path.

| Fixture | Auto | Other permitted long steps | Optional short test |
|---|---|---|---|
| `sas-direct` | Write | Read, Write, Verify, Extended SMART | Yes |
| `sas-direct-ssd` | Read | Read | No |
| `sas-direct-ssd-extended` | Read | Read, Write, Verify, Extended SMART | Yes |

```sh
python3 -IB rc14/checks/rehearse.py --fixture sas-direct-ssd-extended --scripted verify --short-test --tail-sample --report
python3 -IB rc14/checks/rehearse.py --fixture sas-direct --scripted smart --short-test --report
python3 -IB rc14/checks/measure_direct.py
python3 -IB rc14/checks/measure_diagnostic.py
```

The expanded SSD example allows one 524,288-byte principal write, 8,192 bytes for samples and zero retry writes. Its Verify step transfers 1,048,576 bytes including readback. A Read or SMART order still writes and checks its approved samples. The 2-second recovery observation and these byte limits are test inputs. The narrower SSD example refuses Verify before creating an evidence directory.

Choose a new directory and both `--keep-evidence` and `--keep-native` to retain a direct order. The initial or revised preview separates principal write allowance, sample allowance, retry allowance and recovery observation. A failed screen prevents guided approval. Missing acknowledgement after a write blocks further effects. An incomplete report names the operation and possible byte interval and retains any independently established failure.

## Concurrent orders and optional challenges

Run these from the repository root. They use new private files only.

```sh
python3 -IB rc14/checks/rehearse.py --scripted smart --short-test --report
python3 -IB rc14/checks/rehearse.py --fixture hpe-ssd --scripted read --short-test --tail-sample --report
python3 -IB rc14/checks/measure_orders.py
```

The short diagnostic is separate from Extended SMART. The last-block challenge requires a second funded block. The ordinary HDD trial has an allowance of one, so a request for both ends stops at admission. The concurrency test runs two start orders at widths of 1, 8, 12 and 16. The mixed batch deliberately refuses one order in every eight. The second batch requires every session to reach approval together. See the [operation review](../docs/0.9.0/rc14/ENGINE.md#what-happened-to-the-fourteen-inherited-operations) for scope and exclusions.

Run `python3 -IB rc14/checks/measure_terminals.py` on Linux for a separate interactive check. At 8, 12 and 16 foreground terminals in both launch orders, half pause with Ctrl+C while the others finish. The test resizes the paused terminals, resumes half of them and ends the rest. It checks the order number, session ID, approval, final health, report checksum, outcome, exit status and cleanup. Each terminal uses a new temporary file. This exercise cannot establish hardware throughput.

## Keep and verify an offline record

Run as an ordinary user in a Linux checkout. Choose a new private directory for each journal. The report in this example is a separate text file.

```sh
umask 077
folder=$(mktemp -d)
python3 -IB rc14/checks/rehearse.py --fixture hpe-ssd --scripted read --short-test --tail-sample --keep-evidence "$folder/record" --report > "$folder/report.txt"
python3 -IB rc14/checks/rehearse.py --verify-report "$folder/record" < "$folder/report.txt"
```

The first command with `rehearse.py` checks the planned space before approval. An ineligible order creates no retained directory. The second reads the closed journal and compares the report without appending or authorising work. A swapped report or truncated stream must fail. Keep an independent copy if you need to detect replacement of both files. Agreement checks consistency only. Protect the retained directory and exported text after the trial.

### Inspect the SAS responses and operator log

The optional operator log and the private evidence have separate jobs. The operator log follows the selected detail level. The report checks each retained acquisition against the journal. Use a fresh directory. These commands use a private regular file and fictional drive replies.

```sh
umask 077
trial=$(mktemp -d)
mkdir "$trial/logs"
python3 -IB rc14/checks/rehearse.py --scripted smart --short-test --report --record debug --log-directory "$trial/logs" --keep-evidence "$trial/record" --keep-native > "$trial/report.txt"
python3 -IB rc14/checks/rehearse.py --verify-report "$trial/record" < "$trial/report.txt"
```

The `sas.jsonl` file contains command bytes, returned bodies, sense, transport status and timing. Each hex field is encoded in the order declared by [Reply](sas_wire.py). A separate digest in the report covers the file. Keep that report independently. Consistency checking cannot detect coordinated replacement of every copy. The base native reservation is 8 MiB. Each permitted diagnostic adds 20 KiB per budgeted poll. An ordinary response group is bounded at 64 KiB. Before opening the target, the direct owner checks available space for the combined journal segments and native responses, rounded by file. It then requires actual allocations. Allow separate room for temporary report staging, optional logs and filesystem overhead. The estimate provides no retention guarantee. A live site still needs to decide which bodies to keep, how much storage to reserve and when to dispose of them.

If a write or firmware command has an uncertain outcome, exclusive use is unconfirmed, an attachment disappears or the fixed fixture cannot compare newly changed counters, the command exits with status 3 and a witnessed incomplete report. Use `--verify-incomplete` in place of `--verify-report` only for that case. Each verifier rejects the opposite state. Neither can resume work. A storage failure can prevent a complete report. Preserve the earlier evidence for investigation.

For the guided interface, run `python3 -IB rc14/checks/rehearse.py` at a terminal. Ctrl+C opens the controls. Confirm a revised order after seeing its new preview. Pasted answers from an earlier prompt cannot approve the revision. Select `--display` and `--record` independently from `none`, `concise`, `normal`, `verbose` and `debug`. A persistent recording requires an existing private `--log-directory`. A silent screen requires scripted operation.

## Check the four delivery formats

Run `python3 -IB rc14/checks/measure_delivery.py` from a clean checkout as an ordinary user with Git, zstd, venv and a local pip supporting `--python`. It stages the tracked offline modules, a temporary version and a fixture entry point. It builds the Python ZIP, portable pyz, wheel and source archive twice, compares bytes and runs each away from the build tree. Only a disposable environment receives the local wheel. No network installation is needed.

Each format must complete HDD Verify and SSD Read and refuse an ineligible SSD Verify. The public entry point and release artifacts still require equivalent checks on the actual cutover revision.

### Check a managed upgrade

Run `python3 -IB rc14/checks/measure_install.py` from a clean checkout as an ordinary user with Git, Bash, Zsh and dash. It creates a temporary home, shell profiles and an installation prefix containing a space. The real installer observes the RC13 version, rejects a wrong archive digest, upgrades to the private trial, rolls back, upgrades again and verifies the active entry. The test removes the trial source and archive, exercises real shell forwarding, runs eight overlapping orders, checks their logs and reports, refuses a cross-session report and uninstalls twice. The test does not install the new engine for everyday use.

## Provider experiments

- [Supervised transfers](supervision.py) use fixed Linux helpers for principal reads and the sample, zero and pattern writes. Each helper receives an already leased private file and one interval up to 1 MiB. A read uses a separate read-only descriptor. A write requires a matching intent, staged payload and digest. The helper checks file identity before writing and confirms synchronisation. The session waits for the entire process family. See [reader custody](checks/test_supervision.py), [writer custody](checks/test_writer_custody.py) and the [final gate](checks/test_writer_gate.py). GPT transitions use the separate two-region provider.
- [Approval](checks/test_approval_gate.py) consumes the latest intact preview once. The media protection type must match the declared I/O type. Required discard needs independent support. The [file receipt](checks/test_receipt_custody.py) binds the outcome to the actual submission. An [unavailable private intent](checks/test_intent_gate.py) before launch can be refunded after exact recovery. Confirmed earlier writes survive a later failure. A [revised report](checks/test_revised_report.py) retains the original work and details the newly approved workload.
- Run `python3 -IB rc14/checks/measure_sessions.py` with and without `--supervised` to compare delayed receipts, lost storage and duplicate leases. The [measurements](../docs/0.9.0/rc14/BENCH.md#supervised-file-comparison) include the cost of starting one interpreter per tiny transfer. These helpers establish no production size or timing defaults.
- [SAS activity](sas_activity.py) accepts supplied current-value transfers and independent command confirmation. The [health adapter](health_provider.py) takes fixture ATA, SAT, SAS, SCSI, FC or namespace-scoped NVMe observations. No physical profile is enabled. Identity, scope and the non-page fields must be independently supplied.
- [Layout inspection](layout.py) checks a narrowly defined pair of GPT headers and arrays. The [paired cases](checks/test_layout_bytes.py) include damaged metadata and a stale kernel child. Blank only describes the known test image at the locations examined. No ownership, erase or filesystem guarantee follows.

## Reproducing the reviewed inputs

See [the root work queue](../TODO.md), [recovery commands](../docs/0.9.0/rc14/HANDOFF.md) and [source-bound review](../docs/0.9.0/rc14/REVIEW.md). The dated counts below describe their respective inputs. Each claimed outcome needs its own independent evidence.

## What runs

[Admission](intake.py) turns the inspection and order into a [validated preview](policy.py). A deliberate start creates one [session](session.py). Each choice names the work, reason, range and earliest eligible time where applicable. The session correlates a report with its active ticket and binding. [Surface work](surface.py) preserves the completed prefix, defers disputed ranges and schedules challenges. [Coverage](coverage.py) keeps historical reads, writes, persistence and comparisons distinct. The [recording bench](checks/bench.py) simulates actions. The [ordinary-file adapter](checks/test_disposable_sessions.py) checks a subset with real file bytes. Neither proves device access.

## Guarded intake and evidence

At [531c276f](https://github.com/Julesc013/disktest/commit/531c276fd5e22836d81026225cfa2c4882f3444f), [intake](intake.py) requires a new private journal and a held [binding](binding.py) even when optional recording is off. The original paper journeys opt into simulation explicitly. The supplied snapshots, cooperative regular-file locks and [segmented evidence](evidence.py) do not establish a safe production host or device route. The [engineering record](../docs/WORK_0.9.0.md) gives the commands, inputs, failure cases and measurements.

## Measured 20 December 2026

The [model input](https://github.com/Julesc013/disktest/commit/c37106051737ce361e3b08b0190ca5e49b8194f3) has 77 test methods. Each passed on CPython 3.12.16 and 3.13.5. Monotonic elapsed seconds were 1.1543 and 1.0560 including process startup, with Linux wait4 CPU seconds 1.1450 and 1.0554, maximum RSS 16,640 and 17,976 KiB, zero filesystem output blocks and 11,307 captured bytes each. These are single local suite observations. They cannot estimate device throughput, product RAM or reliability.

| Evidence | What was observed |
| --- | --- |
| [First two-gap failure](https://github.com/Julesc013/disktest/commit/5edd5952ca1e38bfb769a91c207a6ac265424790) and [paired recovery tests](checks/test_progress.py) | All 435 pairs of interior blocks on a 32-block target, on each medium, in two conditions. Initially a persistent lower fault prevented service of the second region in 870 of 870 cases. All 29 adjacent persistent HDD cases also repeated the same request at least ten times at one virtual instant. The corrected model served the recoverable block in all 870, retained the bad region and kept all 870 both-clear controls. These are 32-choice witnesses, never a product retry limit. |
| [Range refinement](https://github.com/Julesc013/disktest/commit/0c1dc3f5936b67524674f1bec9ab4fdbbe7e2723) | A three-block read problem narrowing to any single block previously orphaned the original stability obligation. The model now challenges every part with exact coverage. A larger unfunded challenge stays visible. Independent, already-read sample and stability work can run during read backoff. A later clean recovery completes the case without duplicate writes. Empty zero prefixes no longer create phantom writes. |
| [Long step](checks/test_long_step.py) | Both media exercise Auto, Read, Write and Verify. Pattern comparison catches swapped adjacent blocks. A zero needs persistence. A read cannot pretend a residual label disappeared. The 64-block whole-write retry quota and 32-block SSD full-write example are artificial. Exhaustion shifts the zero fault to observation. Only the first 64 blocks are materialised in this toy bench. |
| [Health](checks/test_uncertainty.py) and [wear](checks/test_wear.py) | A regressing counter, partial initial report or doubtful adverse value cannot disappear on a subsequent clean reading. Early uncertain wear suppresses discard. The trial compares 30, 50, 80 and a maximum of 79, plus contradictory and saturated readings. It accepts only already-calibrated fields. |
| [Dispatch grid](checks/test_dispatch_grid.py) | Nine defined clean paths have 80 dispatch positions. Four binding changes before and during each give 640 adverse controls. Eighty temporary-busy cases introduce a second final health fault. Seventeen possible mutations remain protected through five virtual observations up to 63 hours. The earliest expectation wrongly required discard when a health delay had already exposed a failure. Corrected twins require suppression. |
| [Independent sessions](checks/test_fairness.py) | The selector works with 8, 12 and 16 interleaved jobs in both arrival orders and a held completion. The [separate process reference](../docs/0.9.0/rc14/BENCH.md) uses actual ordinary files and no model imports. Neither establishes real HBA fairness. |

The [twelve new control traces](../docs/0.9.0/rc14/cases/check_controls.py) cover 68 rows and reject 204 alterations in the design checker. They are outside the 77 model methods. See the later replay results above.

## Measured 19 December 2026

Input [4730a00d](https://github.com/Julesc013/disktest/commit/4730a00d49b0d3cede8946ea4f0849474ab08cba) contains the tested model. [Original tests](https://github.com/Julesc013/disktest/commit/12dfd9a4370c5380ee9663e0553b639a65499107) came first. The checks below use artificial facts. They do not determine whether a real drive or controller works.

| Exercise | Observation |
| --- | --- |
| [A01–A04 timed comparison](checks/test_timed.py) | All 137 rows from 12 independently specified examples matched. A row is an observable response and can include several lower-level actions. The checks compare the first differing response and constrain actual methods, targets and extents. They do not render a UI. |
| [A02 HPE SSD](checks/test_journeys.py) | A non-medium increase after an approved label led to investigation and a full read. A busy actor prevented conflicting I/O. A separate confirmed media fault remained visible through later clean health. |
| [A03 range evidence](checks/test_ranges.py) | 20 toy examples and 2,160 seeded proof comparisons matched the independent set model. At 14 TB decimal, an isolated read error at 11 TB left a 512-byte hole. A separate full zero revisited eight 512-byte blocks. The simulated worker never requested the completed prefix again. |
| [A04 loss of custody](checks/test_timed.py) | The replacement received no inherited test. After the original returned and the old worker settled, the model requested fresh approval. This prefix ends before any destructive resumption. |
| [A12 and A21–A23](checks/test_fairness.py) | One unsupported page switched routes. Two unsupported routes still permitted independent work. Eight virtual sessions ran under six schedules in both arrival orders. With one long actor, seven siblings completed before it. [Host tests](../docs/0.9.0/rc14/BENCH.md) remain open. |
| [Late evidence](checks/test_recovery.py) | At virtual second 50,403 the path had been checked 845 times. One full read and one sample write had run. There was no grade or discard. With the next successful observation the deferred discard ran once, then fresh layout and health checks produced PASS. |
| [Grading](checks/test_decisions.py) | Full readback changes the HDD obligations. Growth survives a later clean summary. Unknown wear never supplies a missing value. All grading thresholds belong to this test profile only. |

One local process per interpreter ran 46 methods. Linux wait4 measured 0.211 seconds elapsed, 0.209 CPU seconds and 16,256 KiB peak RSS on CPython 3.12.16. CPython 3.13.5 measured 0.220 seconds elapsed, 0.220 CPU seconds and 17,408 KiB peak RSS. Both processes reported zero filesystem output blocks. These are single test-suite observations including imports, test data and the slow independent oracle. They do not estimate production memory, actual device bandwidth, permanent log size or overnight duration.

## Integrated engineering checkpoint at f82e9306 · 20 December 2026

The session now tracks typed operator requests, owned worker transitions, settled partial effects, revised approval and fresh health through interrupted and resumed work. The pure [remap assessor](assessment.py) covers attributable recovery evidence. Its provider receipts and scheduler connection remain open. The [disposable-file tests](checks/test_disposable_sessions.py) connect Session to owned fresh file extents and independently check bytes. Their health and layout reports are fixtures.

The [journal tests](checks/test_recorded_dispatch.py) cover optional injection of [the prototype evidence store](evidence.py) into the session. Intent is synced before dispatch and an attributable effect is recorded before credit. The prototype keeps an outstanding receipt when its store cannot settle. The work branch demonstrates in-run recovery from specific storage failures. Durable resolution, observations and decisions, realistic workload measurements and an equivalent SQLite comparison remain open.

There are 178 passing model methods on CPython 3.12.16 and 3.13.5, including independent file and journal checks. [Five independently authored control journeys](checks/test_control_traces.py) now replay 35 rows against Session. All effects match. Three responses remain under investigation. The [later work branch](../docs/0.9.0/rc14/REVIEW.md) extends this coverage. [Linux snapshot rules](topology.py) and [two SAS log decoders](sas_logs.py) supply early typed boundaries using fixtures. The [engineering record](../docs/WORK_0.9.0.md) preserves the original results.
