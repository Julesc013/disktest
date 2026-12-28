# DiskTest 0.9 RC14

These [engineering cases](../../TODO.md) cover a single procedure and multiple test providers. The launcher and managed builds use this package directly. Only the isolated virtual station has been exercised through the managed launcher. The development tree is not a physical test release. The rehearsal accepts only fictional inputs. The [four traces](../../tests/engine/test_journeys.py) describe externally observable choices. The bench models tiny durable samples in memory and larger transfers symbolically. The synthetic [trial data](simulation/trial.json) exercises the confirmed 50% used warning and 100% rejection. Recovery exposure remains editable. The fixture spare value, write allowances and mocked provider identities remain specific to the tests.

From the repository root run the following command with a standard Python interpreter.

```sh
python3 -IB -m unittest discover -s tests/engine -t . -v
```

The [earlier design examples](../../docs/0.9.0/rc14/ACCEPTANCE.md) remain independent. A01 compares an approved sample before the zero. A02 is the regression with a temporary label. It must reach an independent raw read once safe. A03 separately exercises an eight-block gap in a full zero and a one-block read incident at 11 TB. A04 loses the original permission and only monitors the returning drive. Both a mid-run change of identity and a missing write barrier must prevent PASS.

## Passive discovery

From a Linux checkout, `python3 -IBS run.py --inventory` reports observed metadata. Add `--json` to get the UTC start time in `observed_at`, list-level `warnings` and a `devices` array. Each row includes the relative class path in `source`, the raw `sectors_512` count when available, byte size and logical and physical block sizes. A SCSI device can appear without a block queue. Incomplete enumeration and an observed absence are separate cases. A row that changed while being read asks for a rescan.

Check the exit status before using a listing. Status 0 means the listing was delivered. Check `warnings` for partial discovery. Status 2 can indicate that neither inventory source was available. Status 3 means the listing could not be delivered, for example when the reader closed its pipe or stopped reading. Discard partial output in that case. A launcher can pass a working pipe to the operator even when the operator cannot open it a second time. DiskTest can use that existing writer without altering the launcher's blocking mode. Plain output escapes characters the console cannot encode. Decoding JSON restores the original text. Optional diagnostic warnings go only to standard error.

On SCSI, `device_pi` and `class_pi` are separate numeric observations. An invalid, inaccessible or contradictory source prevents a confirmed `pi`. A changed association with the SCSI unit invalidates the protection readings and mode together. On NVMe, `namespace_parent` and `namespace_id` describe the observed controller or subsystem and namespace. Equal IDs on different parents do not merge rows. An unknown ID stays unknown. [Internal selection](../../docs/0.9.0/rc14/PROCEDURE.md#current-direct-sas-development-route) requires additional evidence before any order. Inventory cannot start a test.

## Try the disposable rehearsal

From a Linux checkout run `python3 -IBS run.py` for the guided terminal or `python3 -IBS run.py --scripted verify` for one complete fictional order. The scripted choices are `auto`, `read`, `write`, `verify` and `smart`. The rehearsal accepts no target path. By default the disposable medium and journal expire at exit. A separate private diagnostic is retained. Only an explicit request retains the journal. Health, firmware and inventory are injected. Intake and closure inspect bytes in the temporary file. A simulated PASS has no hardware meaning.

For the guided example press Enter to select the sole fictional drive. At Quality Order, Enter keeps the reference empty if allowed. At Brand, Enter accepts the displayed observation when available. A supplied order brand and the observed maker remain separate. Review the effects, requested checks and output destinations. The [keyboard guide](#scrolling-console-and-automatic-diagnostics) describes changes and approval.

The cyan label stays fixed while the white text is editable. The saved prefix is a literal string, initially `"QO"`. Type after it, press Backspace to remove individual characters, or use Ctrl+U to clear the field before entering a complete replacement. Left, Right, Home, End and Delete work in the same editor. A single-line paste still requires Enter. A second pasted line cannot approve the order. See [Order and brand defaults](#order-and-brand-defaults).

Ctrl+C opens the control panel between steps and during a supervised transfer. An unsubmitted elective effect can be cancelled. A running worker stays owned until settlement. The panel distinguishes a pause request from a confirmed pause. An empty answer keeps the panel open. Resume continues the order. Finish and End preserve outstanding work through closeout. Further interrupts during closeout offer Details and End. Skip defers the displayed method when eligible. At review use `details`, `report`, `retry METHOD`, `reopen` or `exit`. After deferring the write sample, for example, use `retry write` and check the remaining allowance. Declining the proposed continuation leaves the previous review intact.

To print just the private text report, run this from the checkout.

```sh
python3 -IBS run.py --scripted verify --report
```

The report includes the order, workload, intent and effect history, elapsed seconds, selected health evidence, content digests, outstanding work, charges and last witnessed assessment. It excludes unacknowledged records. The final SHA-256 covers all preceding bytes in the UTF-8 report with LF endings. This detects a changed copy if you have the original digest. It does not authenticate the author. The journal digest refers separately to the original acknowledged frames. The report cannot grant approval or resume an order.

### HPE SAS SSD example

```sh
python3 -IBS run.py --fixture hpe-ssd --scripted read --report
```

This checks the reported post-label sequence in one session. The example reserves a fictional child, creates a paired GPT in a private 65,536-byte file, injects confirmed idle and a non-medium count change from 10 to 11, investigates the path, reads the whole file under child supervision and removes only the witnessed metadata. The final steps exercise a 512-byte sample, wear, independent layout and fresh health. The hardware identity, child notifications, counter values and path explanation are simulated. The 68,608 metadata bytes include creation and removal. No sample or metadata allowance from this example applies to a real SSD.

Use `--fixture hpe-ssd` on its own for the terminal. Auto and Read are eligible on this test profile. SMART, Verify and Write conflict with the fixture's permitted scope. A blocked optional screen can degrade independently of the session. If a requested report cannot be delivered, the scripted interface reports incomplete output and exits with status 3.

Open Details with Ctrl+C or at review. After a non-medium change, read the previous and latest counter values alongside the path evidence. An unresolved interval counts as one open issue. The drive can continue other permitted work. A matching event explains only its own interval and still needs a fresh final health check. Neither an idle reading nor zero reported link errors explains the change.

### Direct SAS examples

These profiles send real aligned transfers to newly created regular files. The host inventory, command responses, controller observations and drive are fictional. None of the commands takes a device path.

The direct fixture tests one nonzero logical offset on a new, immediately unlinked file in private temporary storage. If the filesystem rejects that alignment or direct I/O, it can try a private directory under `/dev/shm` before constructing the fictional host. A short transfer, capacity problem or I/O failure propagates. The probe never changes the simulated sector size or repeats a running order. A tmpfs result says nothing about persistence on physical media.

| Fixture | Auto | Other permitted long steps | Optional short test |
|---|---|---|---|
| `sas-direct` | Write | Read, Write, Verify, Extended SMART | Yes |
| `sas-direct-pi2` | Write | Read, Write, Verify, Extended SMART | Yes |
| `sas-direct-ssd` | Read | Read | No |
| `sas-direct-ssd-extended` | Read | Read, Write, Verify, Extended SMART | Yes |

```sh
python3 -IBS run.py --fixture sas-direct-ssd-extended --scripted verify --short-test --tail-sample --report
python3 -IBS run.py --fixture sas-direct --scripted smart --short-test --report
python3 -IBS run.py --fixture sas-direct-pi2 --scripted verify --tail-sample --report
python3 -IB tests/engine/measure_direct.py
python3 -IB tests/engine/measure_diagnostic.py
```

The [drive examples](simulation/drives.json) supply independent simulated device and provider protection settings. The Type 2 example retains the archived model and firmware, uses a fictional identity and scales the drive to 128 logical blocks of 512 bytes on a 4096-byte physical queue. Verify transfers 131,072 principal bytes. The decoder cross-checks INQUIRY and READ CAPACITY(16) before awarding identity credit. File I/O does not generate protection tuples on an HBA.

The expanded SSD example allows one 524,288-byte principal write, 8,192 bytes for samples and zero retry writes. Its Verify step transfers 1,048,576 bytes including readback. A Read or SMART order still writes and checks its approved samples. The 2-second recovery observation and these byte limits are test inputs. The narrower SSD example refuses Verify before creating an evidence directory.

Choose a new directory and both `--keep-evidence` and `--keep-native` to retain a direct order. The initial or revised preview separates principal write allowance, sample allowance, retry allowance and recovery observation. A failed screen prevents guided approval. Missing acknowledgement after a write blocks further effects. An incomplete report names the operation and possible byte interval and retains any independently established failure.

## Settings and private output

Run `disktest --settings` for the active scope, settings file, choices and resolved directories. Use `--settings --help` for all fields or `--settings --json` for machine output. The same arguments follow `python3 -IBS run.py` in a source checkout. No settings command selects a device, opens a target or approves an order.

| Purpose | Ordinary user, including a system installation | Managed portable copy | Direct administrator |
|---|---|---|---|
| Preferences | `~/.config/disktest/preferences.json` | `config/disktest/preferences.json` | Account configuration under the administrator home |
| Operator file | `~/` | `logs/` | Administrator home |
| Automatic diagnostics | `~/.local/state/disktest/logs/` | `state/disktest/logs/` | `/var/log/disktest/` |
| Optional report | `~/` | `reports/` | Administrator home |
| Retained job evidence | `~/.local/state/disktest/jobs/` | `state/disktest/jobs/` | `/var/lib/disktest/jobs/` |

An ordinary account can set absolute `XDG_CONFIG_HOME` and `XDG_STATE_HOME` to replace the two base directories. See the [XDG specification](https://specifications.freedesktop.org/basedir/latest/). A system installation shares the executable. Each operator keeps separate settings. Direct administrator runs use the administrator column. The trusted offline launcher under sudo checks the invoking account, discards administrator and supplementary groups, restores the account home and clears inherited XDG and temporary directory overrides before reading settings. Use ordinary invocation for custom XDG roots. A partial or conflicting identity stops startup. The wheel refuses elevation. The [Debian guest](https://github.com/Julesc013/disktest/blob/dev/tools/guest/installed.py) checks a real sudo transition, file ownership and retention across uninstall using an offline order. The dedicated command keeps the device owner separate from that account.

Use `install.py setup --scope portable --prefix PATH` for a self-contained managed folder. Portable paths in the table follow that prefix even after relocation. An explicitly saved absolute path stays fixed. User and custom prefixes, loose source, wheel and standalone pyz use account storage. This lets a read-only application directory work. Older installers did not retain scope. Use the current installer with explicit `--scope portable` on the first upgrade of an old portable tree. Check `--settings` after changing installation type. No existing profile or log is automatically copied between scopes.

The shipping defaults are Normal display, no elected recording, order prefix QO, Auto workload and automatic private diagnostics. An interactive operator chooses the recording level and explicitly approves a plan. The suggested Debian workshop profile uses the same automatic workload and Verbose recording. Inspect the current profile first. The preview changes no files. Omit `--preview` to save the selections.

```sh
disktest --settings
disktest --settings --edit --preview
disktest --settings --edit
disktest --settings --preview --display normal --record verbose --log-directory "$HOME"
disktest --settings --display normal --record verbose --log-directory "$HOME"
disktest --settings --json
```

In the interactive editor use Up or Down to select a row, Left or Right to change a choice, and Enter to edit the order prefix or a directory. An empty prefix starts the next order with an empty buffer. Leave a path blank to keep it or enter `-` to restore that installation's default. Reset all edits the draft. Apply accepts it. Cancel or Escape discards it. With `--preview` you can inspect the result without saving. If a second terminal saves preferences while the draft is open, reload the settings before trying again.

Change only the fields you name. `--settings --reset debug-directory` restores the current installation default. Repeat `--reset FIELD` to reset several fields or use `--reset all` for every preference. An edit can specify an absolute path or a literal `~/path`. Save uses a locked revision check and atomic replacement. Existing folders are checked on selection. New folders are created on use. Storage on a reviewed direct route must still pass the live backing check. A one-off `--log-directory` requires an explicit recording level and an existing suitable folder.

Text files are created with mode 0600 and exclusive names. An owner-controlled home can be listable if neither group nor other users can write to it. Names include order and drive identifiers, so use a private log subdirectory if other accounts can list the home. Other destinations require owner-only directories. DiskTest never changes home permissions. `--report` emits an independently verifiable transcript on standard output. `--save-report` creates a private copy. Keep the matching evidence to verify it later.

RC14 reads schemas 1 and 2 and saves schema 3 on an explicit edit. A schema 4 RC13 profile supplies only its two human levels and four folder choices. The old Debug selection becomes Verbose. First edit preserves the original RC13 file as `preferences.rc13.json` beside the profile. An existing different backup blocks the edit. Unknown profiles remain untouched. A rehearsal warns and uses built-in defaults. No identity, procedure authority, retry policy or previous consent transfers. Existing archives in older directories stay where they are. Managed upgrade, rollback and uninstall leave preferences and outputs outside the owned application files.

### Order and brand defaults

Use `disktest --settings --edit` to change these without editing JSON. At a source checkout substitute `python3 -IBS run.py` for `disktest`. Use the operator account that owns the preferences. The installed executable and its updates can be system-wide. An administrator invocation has a different storage scope.

| Choice | Default | Effect |
| --- | --- | --- |
| `--prefix TEXT` | `QO` | Start with any single line of printable text, including spaces, punctuation or Unicode. `--prefix ''` starts empty. Use `--prefix=-job` for a leading dash. |
| `--order-format` | `text` | Preserve the exact entered reference and leading zeroes. Choose `qo` to accept six ASCII digits with an optional QO and save the canonical QO plus those digits. |
| `--order-empty` | `blank` | An empty or unchanged prefix omits the reference if allowed. `required` waits for a different nonblank value. `prefill` uses the complete saved value after the selected validation. |
| `--brand-prefill` | `inventory` | Suggest a known observed maker. Start typing to replace it or use the cursor to edit. Choose `blank` for an initially empty field. |
| `--brand-empty` | `inventory` | Use the known maker on empty input, or wait for a brand if unknown. `required` needs a nonblank value. `blank` leaves the order brand absent. |

For a shared batch reference, use the first example. To type each reference and brand from scratch, use the second. The third restores only these fields.

```sh
disktest --settings --prefix 'Rack [B]/零-007' --order-format text --order-empty prefill
disktest --settings --prefix '' --order-empty required --brand-prefill blank --brand-empty required
disktest --settings --reset prefix --reset order-format --reset order-empty --reset brand-prefill --reset brand-empty
```

A missing reference or brand uses `ORDER` or `BRAND` in filenames only. The evidence retains the original text. Filename components are escaped independently and never select an output path. A typed brand, an accepted suggestion and an omitted brand are distinct. None replaces observed device identity or grants permission to start a test.

### Collect one session

Keep the session ID shown in the run. The private trace, elected text log, requested report and retained job use that same 32-character ID. For a new local support ZIP, use the ordinary account that owns the files. Set `SESSION` to the ID you want.

```sh
disktest --collect --help
disktest --collect "$SESSION"
```

The default output is `~/DiskTest-SESSION.zip` with owner-only permissions. The command copies the matching private trace and any matching log and report in the configured folders. It lists any missing text files. It excludes the job directory and never uploads anything. Inspect the contents before sharing. A trace can include real serial numbers, order details and command responses. Collection checks the copied files. Use the separate [report verification procedure](#keep-and-verify-an-offline-record) to establish correspondence with retained evidence.

If a run used a one-off log directory, supply `--log-directory` on collection. Use `--report-directory` and `--debug-directory` for other previous locations. Each explicitly supplied folder must contain its matching file. Provide all three to recover those files when saved preferences are unreadable. To keep an earlier ZIP, use `--destination` with a different existing private directory. For example, use these commands when the original log is in `~/testing` and the other destinations still match.

```sh
copy=$(mktemp -d "$HOME/disktest-copy.XXXXXXXX") &&
disktest --collect "$SESSION" --log-directory "$HOME/testing" --destination "$copy"
```

## Concurrent orders and optional challenges

Run these from the repository root. They use new private files only.

```sh
python3 -IBS run.py --scripted smart --short-test --report
python3 -IBS run.py --fixture hpe-ssd --scripted read --short-test --tail-sample --report
python3 -IB tests/engine/measure_orders.py
```

The short diagnostic is separate from Extended SMART. The last-block challenge requires a second funded block. The ordinary HDD trial has an allowance of one, so a request for both ends stops at admission. The concurrency test runs two start orders at widths of 1, 8, 12 and 16. The mixed batch deliberately refuses one order in every eight. The second batch requires every session to reach approval together. See the [operation review](../../docs/0.9.0/rc14/ENGINE.md#what-happened-to-the-fourteen-inherited-operations) for scope and exclusions.

Run `python3 -IB tests/engine/measure_terminals.py` on Linux for a separate interactive check. At 8, 12 and 16 foreground terminals in both launch orders, half pause with Ctrl+C while the others finish. The test resizes the paused terminals, resumes half of them and ends the rest. It checks the order number, session ID, approval, final health, report checksum, outcome, exit status and cleanup. Each terminal uses a new temporary file. This exercise cannot establish hardware throughput.

## Keep and verify an offline record

Run as an ordinary user in a Linux checkout. Choose a new private directory for each journal. The report in this example is a separate text file.

```sh
umask 077
folder=$(mktemp -d)
python3 -IBS run.py --fixture hpe-ssd --scripted read --short-test --tail-sample --keep-evidence "$folder/record" --report > "$folder/report.txt"
python3 -IBS run.py --verify-report "$folder/record" < "$folder/report.txt"
```

The first command with `run.py` checks the planned space before approval. An ineligible order creates no retained directory. The second reads the closed journal and compares the report without appending or authorising work. A swapped report or truncated stream must fail. Keep an independent copy if you need to detect replacement of both files. Agreement checks consistency only. Protect the retained directory and exported text after the trial.

### Scrolling console and automatic diagnostics

Normal is the default screen. Run `python3 -IBS run.py --display normal --record verbose` for normal scrollback and a separate verbose activity log. Choose None, Concise, Normal or Verbose independently for each output. The guided preview needs a visible screen. Old human Debug preferences load as Verbose. Automatic diagnostics remain machine-readable.

| At the preview | Action |
| --- | --- |
| `Yes │ [No] │ Change │ Exit` | Enter, `n` or `no` on the default stays put. Arrow keys move focus one position. Left or Up followed by Enter approves this plan. Right or Down followed by Enter opens the editor. |
| Typed input | Type `yes`, `no`, `change` or `exit`, or their first letters, then Enter. Numeric choices and `start` cannot approve. An interrupted line or redraw cannot supply fresh approval. |
| Change | Up and Down select a row. Left and Right change a value. Use Apply to review changes or Cancel to discard them. On a plain terminal type `workload verify` or `recording verbose`, then `apply`. Review returns to No. |
| Output | Recording opens for the accepted session. The file begins with the intake and reviewed order. Navigation and discarded drafts stay out of the human log. The log and optional report share the full session suffix. `ORDER` in the filename denotes a missing reference. |
| Review | Reopen and retry are separate from the first approval. Type `approve` only at the fresh continuation prompt. |

| In the terminal | Meaning |
| --- | --- |
| Bright white headings and values | Order, test plan, execution, assessment and the selected workload |
| Cyan labels and progress | Aligned facts and one replaceable row. The bar counts confirmed surface bytes. A worker report and an estimate confer no credit. |
| Magenta | Input choices and control events. Ctrl+C requests status. Read the actor state before treating a worker as paused. |
| Green | Successful operations and PASS. Read Procedure separately to see any remaining work. |
| Amber and red | Warnings, required approval and missing evidence appear in amber. Failures and stopped orders use red and include words explaining the cause. |
| Grey | Session detail, policy references, routes, timing and retained paths |

At the controls type `r`, `d`, `f`, `e` or `s` for resume, details, finish unit, end or an eligible skip. At review use `d`, `p` or `x` for details, report or exit. Arrow keys move the visible focus on capable terminals. Typing a recognised choice also moves focus. Press Enter to submit. Full commands still work. A short navigation prompt may clear after input. Approval and permanent results remain in scrollback. Set `NO_COLOR=1` to disable colour. Use `TERM=dumb` or redirect output to avoid cursor moves. The application uses the current terminal width and falls back to ASCII where necessary.

Read the same aligned rows at all three levels. Concise preserves identity, approval, action results, exceptions and the grade. Normal adds grouped check names, transfer and persistence details. Verbose adds SCSI command counts, payload bytes, elapsed command time and technical references. A new observation can confirm unchanged counters. A change still prints the values. A required check list describes scope. The execution section shows the actual order.

Read action, leg and percentage on the left. At the tested widths from 60 to 160 columns the bar begins in column 25, aligned with the field values, menu selections and editable text. Verify writes the pattern from 0 to 100% on Write 1/2. Compare 2/2 starts its own count at zero. Each action measures its own confirmed bytes and time from its first dispatch. The ETA applies to the current action. At 60 columns use Details for elapsed time. Unknown estimates show `--:--:--`.

Only settled coverage fills the bar. Pending activity before the first settlement can show a worker count. After the first settlement, `I/O` marks outstanding activity without displacing the bar or the estimated rate. Open the panel to compare reported and confirmed counts. A complete write alone earns no comparison credit. Reopening Details leaves the last completed bar in place.

The first unchanged observation appears immediately. Further identical consecutive observations without command batches are counted until the next change, snapshot or review. The summary gives the additional count and elapsed interval. The private diagnostic keeps its independent records. Unfinished checks appear under Outstanding, independently of the cause of a failure.

The progress row can change several times per second on a terminal. Only a pause or a settled transfer boundary freezes a bar in the text file. Adjacent successful intervals and command totals share a summary. Failures, gaps, changed approval and controls split it. Read the worker state separately from reported and confirmed bytes. Ctrl+C can request a pause while an owned command is still active. The panel refreshes as custody changes. The assessment appears when execution returns to review. A drive grade and procedure completion are distinct.

Automatic diagnostics begin before drive selection or metadata discovery, even with both human levels set to None. They include device metadata, native SAS replies and accepted journal events, with frame numbers, counters, decisions, intents and effect settlements. An application diagnostic has no artificial file-size limit. Treat these files as private. Each invocation has its own private source in the configured debug directory. Normal close retains one `session-….debug.jsonl.zst` at Zstandard level 3, or `.gz` at gzip level 6 if the system libzstd API is unavailable. Read all frames with `zstd -dc` or `gzip -dc`. The optional operator file remains uncompressed UTF-8 text ending in `.log.txt`. No diagnostic or saved preference can approve work.

For fixture reconstruction read the `data` object in each JSON line. Verify `seq`, `crc32` over the encoded object and the final `prefix_sha256` over all preceding lines including newlines. Use `inspection` for the drive and geometry, `sas` and `sas-confirm` for native SAS batches, and `preview`, `intent`, `settlement` and `review` for the actual journal inputs. Consecutive `activity-repeat` rows point to one full idle observation via `source`. Each advances the previous ordinal by `additional` to `last_ordinal`. A flush preserves that reference. A matching `sas-confirm` may intervene between repeats. Other events end the reference. The optional `timings_ms` entries give an ordinal followed by the changed group of durations. Dense `durations_ms` stores all durations in order. Schema 3 covers the original two-command SATA and three-command SAS polls and adds a five-command SAS poll when a physical observation and a closing port log are needed. For SAS dispatch, schema 4 appends five live identity commands, giving eight or ten durations. The page 83h allocation can vary with the observed identification length. After checking integrity, pass decoded rows to `disktest.diagnostics.expand_activity` to restore the original observations and station digests. For schema 5, a `sas-confirm` identifies the preceding idle dispatch by `source` and `ordinal`, keeps three or five separate command durations and retains any additional replies in `batch`. Pass the same verified rows to `disktest.diagnostics.expand_sas` to recover all original SAS batches in order. Busy responses and changes to payloads, tickets or the observed attachment start a new row. A `snapshot` records the worker and confirmed coverage separately. See the [reconstruction and interruption tests](../../tests/engine/test_output_contract.py). The archive may contain serials, order details and native responses. Share privately.

Direct image orders pin selected diagnostic, activity and report folders before preview. The same graph resolver checks their mounted roots against the selected target and rechecks identities at custody boundaries. The test host supplies simulated mounts. The installed tests also exercise a virtual controller and real Linux driver in an isolated guest.

If compression or verification fails, keep the raw `.debug.jsonl` source. A later order or inventory using the same directory attempts recovery at close. It ignores live owners and leaves a newer diagnostic schema and its partial archive for a compatible reader. Opening an unsupported format for replay still fails. Earlier installations can warn repeatedly when using the same folder as a newer version. Use separate debug folders when comparing builds. A recovered interrupted stream ends with an interruption event and preserves any partial final bytes in hex. Damaged complete records stay in their original file for inspection. Storage failure can prevent recording at all. An abrupt power loss can still lose recent events. Help, version, preference management and report verification do not start automatic recording.

Check the [fault model and limits](../../docs/0.9.0/rc14/WORKSHOP.md#automatic-diagnostics-and-compression) before relying on diagnostics. Independent report verification still needs the retained private evidence.

### Inspect the SAS responses and operator log

The optional operator log and the private evidence have separate jobs. The operator log follows the selected detail level. The report checks each retained acquisition against the journal. Use a fresh directory. These commands use a private regular file and fictional drive replies.

```sh
umask 077
trial=$(mktemp -d)
mkdir "$trial/logs"
python3 -IBS run.py --scripted smart --short-test --report --record verbose --log-directory "$trial/logs" --keep-evidence "$trial/record" --keep-native > "$trial/report.txt"
python3 -IBS run.py --verify-report "$trial/record" < "$trial/report.txt"
```

The `sas.jsonl` file contains command bytes, returned bodies, sense, transport status and timing. Each hex field is encoded in the order declared by [Reply](sas_wire.py). A separate digest in the report covers the file. Keep that report independently. Consistency checking cannot detect coordinated replacement of every copy. The base native reservation is 8 MiB. Each permitted diagnostic adds 20 KiB per budgeted poll. An ordinary response group is bounded at 64 KiB. Before opening the target, the direct owner checks available space for the combined journal segments and native responses, rounded by file. It then requires actual allocations. Allow separate room for temporary report staging, optional logs and filesystem overhead. The estimate provides no retention guarantee. A live site still needs to decide which bodies to keep, how much storage to reserve and when to dispose of them.

If a write or firmware command has an uncertain outcome, exclusive use is unconfirmed, an attachment disappears or the fixed fixture cannot compare newly changed counters, the command exits with status 3. A verified incomplete review honours both `--report` and `--save-report`. The elected log shows the actual assessment and any unresolved operation. The saved report and operator log share the session identifier. Use `--verify-incomplete` in place of `--verify-report` only for that case. Each verifier rejects the opposite state. Neither can resume work. A storage failure can prevent a complete report. Preserve the earlier evidence for investigation.

### Recover an interrupted direct SAS write or self-test

A retained direct SAS rehearsal with native evidence starts a separate observer. If the issuing process disappears during a write, flush or self-test, leave its private directory intact. Use the original directory containing `rc14-evidence.dtf`, `sas.jsonl` and `diagnostic.checkpoint`. The example assumes `records` names that directory and writes a new private copy outside it.

```sh
copy=$(mktemp -d) || exit 1
python3 -IBS run.py --recover-diagnostic "$records" > "$copy/interrupted.txt" &&
python3 -IBS run.py --verify-diagnostic "$records" < "$copy/interrupted.txt"
```

A successful comparison confirms only the recorded observations. An accepted self-test can still be running. Even a command with unknown submission may have reached the disk. A returned write does not establish persistence or removal of an old partition. Do not repeat or resume work from this report.

The observer synchronises one receipt and reads it back before acknowledging each update. If both processes stop after that acknowledgement, the report can still be checked against the intact original files. A missing or damaged receipt, another active reader, a longer source or changed files prevent confirmation. Preserve the originals if the command exits with status 3. A closed report still needs `--verify-report`.

### Guided controls

For the guided interface, run `python3 -IBS run.py` at a terminal. Ctrl+C opens the controls. Confirm a revised order after seeing its new preview. Pasted answers from an earlier prompt cannot approve the revision. Select `--display` and `--record` independently from `none`, `concise`, `normal` and `verbose`. An explicit `--log-directory` must be a private existing directory. A silent screen requires scripted operation.

## Check the four delivery formats

From a clean checkout with Git, zstd and Python packaging utilities, run `python3 -B -m tests.engine.measure_delivery`. This builds the tracked source twice and tests the actual ZIP, source archive, pyz and wheel away from the checkout.

### Check a managed upgrade

Run `python3 -B -m tests.engine.measure_install` as an ordinary user. The probe uses an isolated temporary prefix, obtains the predecessor from the pinned Git revision and checks the real new installer, rollback and re-upgrade. The exercise requires Bash, Dash and Zsh. No existing installation is changed.

## Provider experiments

- [Capacity and settlement](../../docs/0.9.0/rc14/BENCH.md#capacity-and-settlement) keep normal buffers independent of target size. Small files use their actual length. The evidence interval grows above 128 TiB without increasing the data call size. A human row shows drive size or total transfer in decimal units alongside exact bytes. Unconfirmed bytes are the active worker's report and earn no progress or grade until settlement.
- [Direct transfers](direct_io.py) use the same held descriptor through an order. The [class data](workshop.json) resolves the normal request size and a separate zero-write preference. See [the worker and recovery contract](../../docs/0.9.0/rc14/ENGINE.md#calls-checkpoints-and-worker-lifetime). Reproduce a failed first GiB or short final range with `python3 -B -m tests.engine.measure_repair --large` on disposable files.
- [Supervised regular-file transfers](supervision.py) use fixed Linux helpers for principal reads and the sample, zero and pattern writes. Each helper receives an already leased private file and one approved interval. It streams requests through a 1 MiB buffer. Default HDD Verify uses one helper for the sample, one for the pattern and one for comparison. Use `--fixture hdd-segmented` for the four-block checkpoint stress case. A read uses a separate read-only descriptor. A write requires a matching intent, staged payload and digest. The helper checks file identity before writing and confirms synchronisation. The session waits for the entire process family. See [reader custody](../../tests/engine/test_supervision.py), [writer custody](../../tests/engine/test_writer_custody.py) and the [final gate](../../tests/engine/test_writer_gate.py). GPT transitions use the separate two-region provider.
- [Approval](../../tests/engine/test_approval_gate.py) consumes the latest intact preview once. The media protection type must match the declared I/O type. Required discard needs independent support. The [file receipt](../../tests/engine/test_receipt_custody.py) binds the outcome to the actual submission. An [unavailable private intent](../../tests/engine/test_intent_gate.py) before launch can be refunded after exact recovery. Confirmed earlier writes survive a later failure. A [revised report](../../tests/engine/test_revised_report.py) retains the original work and details the newly approved workload.
- Run `python3 -IB tests/engine/measure_sessions.py` with and without `--supervised` to compare delayed receipts, lost storage and duplicate leases. The [measurements](../../docs/0.9.0/rc14/BENCH.md#supervised-file-comparison) include the cost of starting one interpreter per tiny transfer. These helpers establish no production size or timing defaults. An active file rehearsal snapshots the worker code when its module loads. Each helper receives a read-only descriptor for that code. A new installation cannot silently replace a running order’s worker protocol.
- [SAS activity](sas_activity.py) accepts supplied current-value transfers and independent command confirmation. The [health adapter](health_provider.py) takes fixture ATA, SAT, SAS, SCSI, FC or namespace-scoped NVMe observations. No physical profile is enabled. Identity, scope and the non-page fields must be independently supplied.
- The [guarded temporary filesystem trial](../../tests/engine/test_ext4_order.py) uses only new private regular files, synthetic mapping observations and an explicit 12 MiB child. A missing checker verdict can be revisited with a fresh read-only extraction. The [ordered cases](../../docs/0.9.0/rc14/PROCEDURE.md#the-partition-example) separate project test coverage from the still unavailable hardware route.
- [Layout inspection](layout.py) checks a narrowly defined pair of GPT headers and arrays. The [paired cases](../../tests/engine/test_layout_bytes.py) include damaged metadata and a stale kernel child. Blank only describes the known test image at the locations examined. No ownership, erase or filesystem guarantee follows.

## Reproducing the reviewed inputs

See [the root work queue](../../TODO.md), [recovery commands](../../docs/0.9.0/rc14/HANDOFF.md) and [source-bound review](../../docs/0.9.0/rc14/REVIEW.md). The dated counts below describe their respective inputs. Each claimed outcome needs its own independent evidence.

## What runs

The [foreground workflow](workflow.py) owns interaction from inspection to the saved assessment. The [fixture launcher](simulation/rehearse.py) supplies fictional selection, a temporary file and optional fixed input. The [held order](sas_order.py) takes observed identity, activity and health from [SAS](sas_capture.py) or [SAT](sat_capture.py) before using the same transfer, settlement and report code. See the [scope and exclusions](../../docs/0.9.0/rc14/PROCEDURE.md#current-direct-sas-development-route).

## Dedicated workshop entry

**The managed command can erase the selected drive.** Keep development builds on a disposable virtual station. Only the isolated system launcher recognises `--workshop` on its own. The [installed guest checks](https://github.com/Julesc013/disktest/blob/dev/tools/guest/terminal.py) use an ordinary technician invoking that launcher through sudo in a foreground terminal. A device path, scripted consent, an administrator login without an invoking technician or mixed options cannot start an order. The source, portable installation, wheel, inventory and fictional examples do not start a device order.

1. **Select a drive.** Read the warning, inspect the model, capacity, serial and connection, then choose a listed number. Use Hidden for exclusions, Refresh after a change or Exit to leave. A disk appearing in inventory does not make it eligible. A missing station designation, another writer or an unsupported connection can prevent selection or approval.
2. **Check the proposed work.** Enter the order and brand. Check the exact target, applicable limits, samples, long operation, existing partition map, proposed end state and output locations. Confirm Start deliberately. A saved setting never grants approval. A recognised partition map requires an authorised complete replacement. Back out if data must survive.
3. **Watch the order.** Use Ctrl+C for controls. A request to stop can leave an operation draining until its result is known. A skipped range remains missing. A lost controller, uncertain write or lost evidence can leave the order without a grade. A clean later status alone cannot authorise a repeated effect.
4. **Review the evidence.** Read the result, outstanding work and final health together. Keep the private job ID with the selected report. Ctrl+D at settled review closes the order and preserves a requested file. The [operator process](operator_files.py) owns settings, automatic diagnostics and optional log and report files. The [foreground owner](workshop.py) keeps the journal and raw device replies in a private job directory under `/var/lib/disktest/jobs`. A warning about a failed optional file does not certify the disk or erase the private job.

| Long operation | What the operator needs to know |
| --- | --- |
| Read | Reads the logical address space. A separate approved functional sample can overwrite data. Read does not remove a partition table. |
| Write | Writes the approved zero pass, checks persistence and confirms the required end state. A failed barrier can require a fresh flush and a full comparison. |
| Extended SMART | Offered on a supported SAS HDD after live capability checks. A separate short self-test may be available. Check the preview for any additional writes. Both diagnostics require an observed start, a matching result and independent quiescence. |
| Verify | Writes a pattern and reads it back. A first local discrepancy can use one approved block rewrite, flush and independent read. Only a matching comparison clears that discrepancy. If the corrected bytes still disagree, or another block changes, the remaining readable ranges finish before review. The report shows the gap and withholds PASS. A host read error alone never authorises that rewrite. |

**On a discrepancy.** For a changed sample the first block can be written and compared again only if a block remains available after reserving any requested tail sample. A second discrepancy remains visible. A missed read alone earns a read retry. The same one-block correction rule used for Verify applies to a required comparison of a disputed zero pass. A diagnostic probe after a failed flush reads one block and earns no persistence or comparison credit.

**When a check is delayed.** The owner keeps trying eligible work without a fixed retry count. A missing health page can be read again while the device, history and counter checks still agree. After End, requesting End again between attempts can give an already failing final observation or flush one last try. An unresolved obligation remains in the report. This does not release an active worker, waive cleanup or create a PASS. Use Reopen, when offered, to inspect a fresh preview before continuing.

**Reading the result.** PASS describes the drive condition on the evidence shown. Check procedure completion and omitted ranges separately, especially after Skip. FAIL requires attributed evidence. No grade means the retained observations cannot justify either verdict. An inconclusive idle SMART test reaches review after the final checks. A new approval is required to run it again.

The [station requirements](../../docs/0.9.0/rc14/PROCEDURE.md#current-direct-sas-development-route) cover direct single-port SAS, specific SATA paths through a SAS adapter and a limited SAS SSD telemetry profile. No physical controller, firmware family or individual disk has been qualified by these checks.

[Terminal interruption checks](../../tests/engine/test_held_terminals.py) cover a paused or lost display. A scripted command can save its file with standard output closed. If a requested standard output report cannot be delivered, the command returns status 3 and the independent file remains available.

[Admission](intake.py) turns the inspection and order into a [validated preview](policy.py). A deliberate start creates one [session](session.py). Each choice names the work, reason, range and earliest eligible time where applicable. The session correlates a report with its active ticket and binding. [Surface work](surface.py) preserves the completed prefix, defers disputed ranges and schedules challenges. [Coverage](coverage.py) keeps historical reads, writes, persistence and comparisons distinct. The [recording bench](../../tests/engine/bench.py) simulates actions. The [ordinary-file adapter](../../tests/engine/test_disposable_sessions.py) checks a subset with real file bytes. Neither proves device access.

## Guarded intake and evidence

At [531c276f](https://github.com/Julesc013/disktest/commit/531c276fd5e22836d81026225cfa2c4882f3444f), [intake](intake.py) requires a new private journal and a held [binding](binding.py) even when optional recording is off. The original paper journeys opt into simulation explicitly. The supplied snapshots, cooperative regular-file locks and [segmented evidence](evidence.py) do not establish a safe production host or device route. The [engineering record](../../docs/WORK_0.9.0.md) gives the commands, inputs, failure cases and measurements.

## Measured 20 December 2026

The [model input](https://github.com/Julesc013/disktest/commit/c37106051737ce361e3b08b0190ca5e49b8194f3) has 77 test methods. Each passed on CPython 3.12.16 and 3.13.5. Monotonic elapsed seconds were 1.1543 and 1.0560 including process startup, with Linux wait4 CPU seconds 1.1450 and 1.0554, maximum RSS 16,640 and 17,976 KiB, zero filesystem output blocks and 11,307 captured bytes each. These are single local suite observations. They cannot estimate device throughput, product RAM or reliability.

| Evidence | What was observed |
| --- | --- |
| [First two-gap failure](https://github.com/Julesc013/disktest/commit/5edd5952ca1e38bfb769a91c207a6ac265424790) and [paired recovery tests](../../tests/engine/test_progress.py) | All 435 pairs of interior blocks on a 32-block target, on each medium, in two conditions. Initially a persistent lower fault prevented service of the second region in 870 of 870 cases. All 29 adjacent persistent HDD cases also repeated the same request at least ten times at one virtual instant. The corrected model served the recoverable block in all 870, retained the bad region and kept all 870 both-clear controls. These are 32-choice witnesses, never a product retry limit. |
| [Range refinement](https://github.com/Julesc013/disktest/commit/0c1dc3f5936b67524674f1bec9ab4fdbbe7e2723) | A three-block read problem narrowing to any single block previously orphaned the original stability obligation. The model now challenges every part with exact coverage. A larger unfunded challenge stays visible. Independent, already-read sample and stability work can run during read backoff. A later clean recovery completes the case without duplicate writes. Empty zero prefixes no longer create phantom writes. |
| [Long step](../../tests/engine/test_long_step.py) | Both media exercise Auto, Read, Write and Verify. Pattern comparison catches swapped adjacent blocks. A zero needs persistence. A read cannot pretend a residual label disappeared. The 64-block whole-write retry quota and 32-block SSD full-write example are artificial. Exhaustion shifts the zero fault to observation. Only the first 64 blocks are materialised in this toy bench. |
| [Health](../../tests/engine/test_uncertainty.py) and [wear](../../tests/engine/test_wear.py) | A regressing counter, partial initial report or doubtful adverse value cannot disappear on a subsequent clean reading. Early uncertain wear suppresses discard. The trial compares 30, 50, 80 and a maximum of 79, plus contradictory and saturated readings. It accepts only already-calibrated fields. |
| [Dispatch grid](../../tests/engine/test_dispatch_grid.py) | Nine defined clean paths have 80 dispatch positions. Four binding changes before and during each give 640 adverse controls. Eighty temporary-busy cases introduce a second final health fault. Seventeen possible mutations remain protected through five virtual observations up to 63 hours. The earliest expectation wrongly required discard when a health delay had already exposed a failure. Corrected twins require suppression. |
| [Independent sessions](../../tests/engine/test_fairness.py) | The selector works with 8, 12 and 16 interleaved jobs in both arrival orders and a held completion. The [separate process reference](../../docs/0.9.0/rc14/BENCH.md) uses actual ordinary files and no model imports. Neither establishes real HBA fairness. |

The [twelve new control traces](../../docs/0.9.0/rc14/cases/check_controls.py) cover 68 rows and reject 204 alterations in the design checker. They are outside the 77 model methods. See the later replay results above.

## Measured 19 December 2026

Input [4730a00d](https://github.com/Julesc013/disktest/commit/4730a00d49b0d3cede8946ea4f0849474ab08cba) contains the tested model. [Original tests](https://github.com/Julesc013/disktest/commit/12dfd9a4370c5380ee9663e0553b639a65499107) came first. The checks below use artificial facts. They do not determine whether a real drive or controller works.

| Exercise | Observation |
| --- | --- |
| [A01–A04 timed comparison](../../tests/engine/test_timed.py) | All 137 rows from 12 independently specified examples matched. A row is an observable response and can include several lower-level actions. The checks compare the first differing response and constrain actual methods, targets and extents. They do not render a UI. |
| [A02 HPE SSD](../../tests/engine/test_journeys.py) | A non-medium increase after an approved label led to investigation and a full read. A busy actor prevented conflicting I/O. A separate confirmed media fault remained visible through later clean health. |
| [A03 range evidence](../../tests/engine/test_ranges.py) | 20 toy examples and 2,160 seeded proof comparisons matched the independent set model. At 14 TB decimal, an isolated read error at 11 TB left a 512-byte hole. A separate full zero revisited eight 512-byte blocks. The simulated worker never requested the completed prefix again. |
| [A04 loss of custody](../../tests/engine/test_timed.py) | The replacement received no inherited test. After the original returned and the old worker settled, the model requested fresh approval. This prefix ends before any destructive resumption. |
| [A12 and A21–A23](../../tests/engine/test_fairness.py) | One unsupported page switched routes. Two unsupported routes still permitted independent work. Eight virtual sessions ran under six schedules in both arrival orders. With one long actor, seven siblings completed before it. [Host tests](../../docs/0.9.0/rc14/BENCH.md) remain open. |
| [Late evidence](../../tests/engine/test_recovery.py) | At virtual second 50,403 the path had been checked 845 times. One full read and one sample write had run. There was no grade or discard. With the next successful observation the deferred discard ran once, then fresh layout and health checks produced PASS. |
| [Grading](../../tests/engine/test_decisions.py) | Full readback changes the HDD obligations. Growth survives a later clean summary. Unknown wear never supplies a missing value. All grading thresholds belong to this test profile only. |

One local process per interpreter ran 46 methods. Linux wait4 measured 0.211 seconds elapsed, 0.209 CPU seconds and 16,256 KiB peak RSS on CPython 3.12.16. CPython 3.13.5 measured 0.220 seconds elapsed, 0.220 CPU seconds and 17,408 KiB peak RSS. Both processes reported zero filesystem output blocks. These are single test-suite observations including imports, test data and the slow independent oracle. They do not estimate production memory, actual device bandwidth, permanent log size or overnight duration.

## Integrated engineering checkpoint at f82e9306 · 20 December 2026

The session now tracks typed operator requests, owned worker transitions, settled partial effects, revised approval and fresh health through interrupted and resumed work. The pure [remap assessor](assessment.py) covers attributable recovery evidence. Its provider receipts and scheduler connection remain open. The [disposable-file tests](../../tests/engine/test_disposable_sessions.py) connect Session to owned fresh file extents and independently check bytes. Their health and layout reports are fixtures.

The [journal tests](../../tests/engine/test_recorded_dispatch.py) cover optional injection of [the prototype evidence store](evidence.py) into the session. Intent is synced before dispatch and an attributable effect is recorded before credit. The prototype keeps an outstanding receipt when its store cannot settle. The work branch demonstrates in-run recovery from specific storage failures. Durable resolution, observations and decisions, realistic workload measurements and an equivalent SQLite comparison remain open.

There are 178 passing model methods on CPython 3.12.16 and 3.13.5, including independent file and journal checks. [Five independently authored control journeys](../../tests/engine/test_control_traces.py) now replay 35 rows against Session. All effects match. Three responses remain under investigation. The [later work branch](../../docs/0.9.0/rc14/REVIEW.md) extends this coverage. [Linux snapshot rules](topology.py) and [two SAS log decoders](sas_logs.py) supply early typed boundaries using fixtures. The [engineering record](../../docs/WORK_0.9.0.md) preserves the original results.
