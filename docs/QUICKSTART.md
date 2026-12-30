# DiskTest quick start

[Installation and station setup](INSTALLATION.md) · [Supported connections](SUPPORT_MATRIX.md) · [Order controls](../source/disktest/README.md#dedicated-workshop-entry) · [Reports](QUALIFICATION_REPORT.md)

DiskTest checks the condition of an eligible drive and records which work it completed. A report covers one order and one observed device.

**Every qualification order can overwrite data, including Read and Extended SMART.** Both can include a separate functional write. For a disk whose data must survive, use metadata inventory only and leave the order screen. Do not approve an alternative workload to get past a refusal.

## Open DiskTest

From an ordinary Linux terminal use `python3 -IBS DiskTest-0.9.0-rc.21.pyz` or run `python3 -IBS run.py` inside a checkout, extracted installer or source folder. Use 2 for a fictional drive, 3 for inventory, 4 for settings, 5 for user setup or 6 for system setup. System setup and temporary physical selection verify the local program online and ask for sudo. See [installation](INSTALLATION.md) for offline use.

## Choose a real drive

A terminal at least 60 columns wide and 24 rows high makes the plan easier to read. Below 40 columns, when the settings panel is too tall or when cursor control is unavailable, type the setting and value, for example `save log verbose`, then `apply` or `cancel`. After a resize, follow the visible prompt. Enlarge the window if you cannot identify the drive and the full overwrite scope.

On a [configured system](INSTALLATION.md#workshop-station-checklist), choose 1 for a temporary session or run `sudo /usr/local/bin/disktest` from your normal account for a system installation. If the drive selector offers `setup`, check the local adapters against the approved dedicated connections for this boot. Enter only their numbers. Press Enter on an empty reply to cancel adapter setup. Setup itself never approves a test.

Only eligible drives are numbered. Check the drive label first. The first eligible drive has focus when present. Down from Refresh reaches it. A unique number can select immediately on an interactive terminal. With 1 and 10 both listed, use 1 then Enter for the first drive. Use arrows then Enter, an exact listed name or an unambiguous prefix as alternatives. Refresh replaces the numbers. Recheck the identity before approving any work. If you see **OFFLINE** or a fictional drive, exit and check the installed version and command.

### If the picker stops

| What you see | What it means and what to keep |
| --- | --- |
| Station check incomplete or Inventory incomplete | DiskTest cannot establish a safe list. Passive names remain in the private diagnostic. Keep the full reason above the prompt. Enter refreshes when there are no choices. Typing a device path cannot override the check. |
| Different mount namespace followed by incomplete namespace listing | The kernel list did not match the reported count. Keep the Linux version and message. Leave system mounts and services intact. This is a station observation issue, before any SMART command. |
| No eligible drive, with a completed scan | Check for the per-boot adapter setup prompt. Type `hidden` for grouped exclusions and compare the [supported connections](SUPPORT_MATRIX.md). A disk visible in Inventory may have no supported test path. |
| Selection changed or inspection refused | The choice or live device checks failed. Preserve the exact reason and check the current identity again. The previous number is no longer reliable. |

Use `refresh` to repeat the scan and `exit` to leave. Normal and Concise can redraw the current panel. Verbose retains scan history. Exit leaves the final panel for printing. Preserve the original private diagnostic locally. It can contain device identifiers. Share only the required, redacted details. See [station evidence](0.9.0/rc14/receipts/publication-52d5859a/README.md).

### During an order

For independent orders use one terminal per eligible disk. Ctrl-C opens the controls. If Skip is available, use `s` and let the closing checks finish. A sample-based PASS explicitly leaves the full pass incomplete. Read and Extended SMART can overwrite samples. Verify needs its comparison. A submitted I/O error, missing final observation or incomplete layout can still prevent a pass.

## Correct a plan before starting

In Change, Ctrl+C discards uncommitted edits. Check the workload, drive and overwrite warning again before choosing Yes. If Save log or Report cannot open a folder, repair the folder and Retry. Change lets you deliberately turn that copy off. Exit leaves the order unapproved. An unavailable private diagnostic channel still prevents a new effect.

While work is running, Ctrl+C opens the controls. An in-flight operation can finish while you type. If the step changes, DiskTest rejects a late Skip and shows the current choices. Read the new step before deciding again. End can still request a stop while earlier effects settle.

During a wait, use Ctrl+C to see the reason. A missing capability can return on an automatic check after Resume. An exhausted sample write allowance cannot grow with time. End run lets you review incomplete work. A missing final health check prevents a pass.

## Try a fictional drive

Use an ordinary Linux account in the directory containing `run.py` from the verified, extracted installer ZIP. These examples use no target device. The first two commands identify the application and its available options.

```sh
python3 -IBS run.py --version
python3 -IBS run.py --help
```

Run `python3 -IBS run.py --demo` for the guided rehearsal. Choose the fictional drive, enter the job reference and check the brand. You can edit the prefilled `QO`. Read the list of effects and output locations. The starting choice is No. Choose Change to revise the order, Exit to leave or deliberately select Yes and press Enter to approve the rehearsal.

For a repeatable fictional Read with a report that can be checked later, copy this whole block into a shell in the same directory. It creates a fresh private directory and prints its name. Keep both the journal directory and the original text file.

```sh
(
    set -eu
    umask 077
    trial=$(mktemp -d)
    printf 'Private rehearsal directory  %s\n' "$trial"
    python3 -IBS run.py --scripted read --keep-evidence "$trial/journal" --report > "$trial/report.txt"
    python3 -IBS run.py --verify-report "$trial/journal" < "$trial/report.txt"
)
```

Expect a message confirming that the report matches the closed offline journal. A rehearsal PASS describes fictional evidence. A failed command can leave a partial file, so check verification before relying on it. For a fixture that records native SAS replies, also request `--keep-native` when creating the retained evidence.

## Choose the job

| Choice | What it checks | What to watch |
| --- | --- | --- |
| Inventory | `python3 -IBS run.py --inventory` lists Linux metadata. Add `--json` for structured output. | Check for warnings and refresh after hardware changes. A listed device may be ineligible. |
| Auto | Chooses the eligible profile's long operation. | Ordinary hard disks, including HP/HPE, default to a full zero write. The eligible SSD profile defaults to Read. Always inspect the preview. |
| Read | Reads the requested logical surface. | Other approved samples can overwrite data. A read does not clear a partition map. |
| Write | Zeros the requested surface and checks persistence. | Check full coverage and persistence. An ordinary zero pass does not compare every byte. |
| Extended SMART | Runs the drive's extended self-test where offered for a supported SAS hard disk. | This gives a firmware result. It supplies no host read or zero coverage. A short test is separate. |
| Verify | Writes a known pattern, flushes it and reads it back for comparison. | A confirmed local mismatch may use one approved block for a fresh write, flush and comparison. A read error alone cannot trigger that correction. |

## Before the workshop

1. Ask the station administrator to confirm the verified temporary or permanent **system** installation, the active launcher, private off-target storage and the station designation for this boot. Use the installer's `doctor` action with the matching scope and `--smoke` for an installation check. A successful installation check says nothing about an attached drive.
2. Use the [station checklist](INSTALLATION.md#workshop-station-checklist). Check for the required host device controls, including the full cgroup v2 hierarchy and `libbpf.so.1`, and a current private `/run/disktest/initiators` designation. The installer cannot establish exclusive physical access. Another initiator or management writer must not be able to change the disk during the order.
3. The managed route targets single-path SAS hard disks, specific SATA hard disks presented through a direct SAS adapter and SAS SSDs with the required wear and spare information. Inventory can show other devices. Never infer write support from a model name, Linux node or sector size.
4. Only an ordinary technician in a foreground terminal can use the installed system launcher through sudo without arguments or with the equivalent `--workshop` option alone. Use the approved launcher path. The source, portable program, wheel and ordinary custom installation are for other tasks. There is no raw target argument.
5. Use Hidden to inspect exclusions. Check designation, attachment, identity, mounted filesystems, other users and evidence storage with the administrator. Refresh after a change. If the station cannot establish safety, leave the order unapproved.

## At the bench

1. Match the physical label to model, capacity, serial and attachment. Review the order and its brand separately from the detected maker. EMC, SUN and 3PAR orders transfer out of this procedure. A Dell order with a Dell EMC maker string alone does not trigger that transfer. Independent restrictions still apply.
2. Inspect the exact disk, long operation, other diagnostics, write allowance, existing layout, proposed end state and output paths. A recognised partition map requires separate authority for complete replacement. Back out if the preview is wrong. A previous order or saved preference never authorises the work.
3. Use Ctrl+C for progress and controls. A requested pause may take time while an active operation settles. Resume continues approved work. Skip leaves the named work outstanding. Finish and End request closeout while preserving unfinished work. Wait for active operations and cleanup to settle.
4. At review, inspect Details and the report. Check the requested operations individually, especially after a Skip or interruption. If offered, Retry or Reopen shows what is proposed and what approval remains necessary. Never repeat a firmware start to resolve a missing result. Use Exit or Ctrl+D at settled review to close the order.

Change edits a draft. Apply returns to approval with the new settings. Cancel keeps the previous plan. Check the workload, permitted writes and output choices again. The plan may replace the previous panel on a capable screen. Verbose retains more history. No human log opens until you approve. Normal recording includes applied changes. Verbose also includes selections, cancellations and refusals. If more than 64 choice events preceded approval, an omission count appears in Normal and Verbose recordings.

## Decide what you can sign off

Check **Bytes to test** for the extent of the long pass. Verify writes that extent and reads it back. **Write and read back** includes both transfers. Compare **Approved work** with **Confirmed bytes** at review. The four counters apply to the long pass alone. A block can appear under written, persisted and compared, so never add those columns together.

**Samples verified** counts the approved sample locations that passed comparison and gives their size. They can overlap a long pass. The report also lists charged writes, which can include an unsuccessful attempt. A Read result with 512 verified sample bytes and zero long-pass bytes written still involved a write. See the [recorded example](TERMINAL_GALLERY.md#rc18-read-and-verify).

**Sample + health only** leaves the long pass unfinished. Check **Long pass left** for each outstanding operation. After declining Retry, read the restored result. If you see **Final health** marked **Unconfirmed**, the current evidence cannot establish the final health change.

| Question | Evidence to check |
| --- | --- |
| What is the drive condition? | PASS applies to the evidence named. FAIL requires an attributed reason. No grade means the available evidence cannot justify a decision. Temperature alone is advisory under the defaults. |
| What work finished? | Look for confirmed ranges, missing samples, skipped tests, write persistence, comparison, end layout and fresh final health. A sample-based PASS cannot certify a whole-disk operation. A FAIL may have no outstanding work. |
| What is still happening? | Check for an active worker, firmware activity, retry time or a missing observation. Preserve custody until the order settles. A quiet display cannot establish completion. |
| Was the record delivered? | Keep the private job ID with the report. Check any output warning and the actual file. Scripted delivery failure returns status 3. A successful exit alone cannot certify full zero coverage. |

## Keep the right evidence

A scripted `--save-report` requests a text copy. If a requested export fails, check standard error for the delivery warning and any retained journal path. For later independent checking, also retain the matching journal with `--keep-state` or a fresh `--keep-evidence` directory as shown above. The default disposable order expires. A private diagnostic archive or operator log serves a different purpose from the journal.

Ordinary diagnostics default to `~/.local/state/disktest/logs` unless settings or XDG paths change the location. The workshop owner keeps the private job and raw device replies under `/var/lib/disktest/jobs`. Output can contain identifiers, job details and native responses. Keep it private and off the target. If delivery fails, preserve the surviving evidence, record the warning and job ID and check with the station administrator before starting another order.
