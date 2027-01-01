# DiskTwin 0.5

DiskTwin records Linux drive identity, geometry, command replies and missing evidence for offline tests. An inventory can be usable even when the firmware health verdict is unknown. The capture describes zero-filled test media. It includes no disk image, partition contents or filesystem scan. A consumer supplies the virtual media and any behavioural model.

## Run from one file

Use the release asset `disktwin.py` on Linux with Python 3.10–3.14. No pip install or checkout is needed. Start with `doctor` to see the tools this account can find. Use a private output directory on independent storage. Create it first as the account that will read the files.

```sh
python3 -IBS disktwin.py --version
python3 -IBS disktwin.py doctor
mkdir -p -m 700 "$HOME/twins"
python3 -IBS disktwin.py -o "$HOME/twins"
```

The picker shows whole disks in discovery order. Use a leading equals sign for a single literal path containing a comma, for example `=/dev/disk/by-id/example,part`. Enter numbers, inclusive ranges or device paths separated by commas. `H` toggles partitions, loops and other hidden rows. `R` refreshes identities and numbering. `Q` quits. Expanded rows have their own numbers. Check the model and serial on the displayed list. A partition selects its verified parent disk for drive queries. If the parent is unavailable the partition receives no protocol probes. The system marker is advisory. Persistent paths, SCSI generic nodes and NVMe controllers can also be named directly.

For example, to capture two known targets with a privileged account where authorised, use the following command after confirming both paths and the output filesystem. Use trusted program files and a trusted interpreter when elevated.

```sh
sudo python3 -IBS disktwin.py -o "$HOME/twins" /dev/sdb /dev/nvme0n1
```

An output location sharing known target storage is refused. The check cannot identify every remote export, bridge, shared LUN or controller arrangement. Keep the topology and destination stable throughout. Select only authorised devices. Information queries can wake a device, affect counters, acknowledge events or encounter firmware faults. On some ATA devices smartctl can send a diagnostic payload to request a temperature table. READ CAPACITY(16) can upset incompatible bridges. Explicit binary NVMe log reads request event retention where available. Other utilities and JSON requests may still acknowledge notifications. This program never requests a media copy, write test, self-test, mount, format, reset or configuration change. `--linux-only` omits protocol probes. `--station` separately records host topology and tool versions.

### Station tools

| Evidence | System utilities |
|---|---|
| Discovery, geometry, transport | util-linux including lsblk, blockdev and blkzone, udevadm and lsscsi |
| SMART, ATA and SAT | smartmontools and hdparm |
| SCSI, SAS and FC | sg3-utils and sdparm |
| NVMe | nvme-cli and smartmontools |
| Station snapshot | Also pciutils and kmod |
| Sealing and offline verification | zstd or libzstd.so.1 |

Use the station package manager for missing utilities. Setup installs only DiskTwin. The collector checks standard Linux executable directories even when sbin is missing from PATH. Elevated discovery uses only standard system locations. Availability cannot establish device permissions or support. Missing tools, failed commands, exclusions and partial outputs stay visible. If compression or validation fails, keep the private staging path printed by the collector.

The defaults are eight simultaneous helpers, a one-second gap between live commands per target and a 60-second deadline per attempt. `--jobs`, `--gap` and `--timeout` change these. A timeout can be retried once after recovery if the process and identity have settled. Shared routes are serialised. Local decoding, compression and shared version checks are separate. Allow roughly 1–15 minutes for a routine batch as a planning target. The previous mixed 20-device virtual runs took about 90 seconds. Physical timing depends on the controller, recovery and the exposed logs. There is no batch cut-off. You can select all 16 attached drives together. The one-second waits overlap. More jobs cannot split one controller into independent routes. The software schedules at most 20 target workers and two packers. A slow bridge or a command blocked in the kernel can take longer. Ctrl+C asks workers to stop and retain completed work. Review incomplete captures before use.

Use `--smart-type` only with a confirmed backend such as `sat`, `scsi`, `megaraid,N` or `cciss,N`. The override applies to the entire invocation. Unknown USB bridges receive restricted queries. Raw NVMe diagnostic bodies require explicit `--diagnostics` and may contain sensitive information. No exhaustive vendor sweep is attempted.

## Save and read the evidence

On an interactive terminal the bottom line shows elapsed time, terminal outcomes for admitted unique targets and the oldest active command. For a single drive the meter can switch to a named page, namespace or diagnostic chunk group. Each group starts its own count. A rotating marker indicates activity when the remaining work is unknown. No ETA is implied. A completed drive may still need review. Check the final table for aliases and blocked selections outside that count. A final batch index is reported separately.

Use `--plain` to keep only permanent lines. Redirecting standard error or setting `TERM=dumb` also selects plain output. `NO_COLOR=1` disables colours while keeping the terminal meter. Repeated unavailable tools are grouped on screen. The archive keeps the individual requests.

Progress is line-oriented on standard error. Command lines, attempts, results, elapsed time, output lengths, selected diagnostics, omissions and final hashes stay in scrollback. Standard output lists published archive paths. Keep both streams private. To retain a complete transcript in Bash, run this from independent storage with a unique log name.

```bash
set -o pipefail
python3 -IBS disktwin.py -o "$HOME/twins" /dev/sdb 2>&1 | tee "$HOME/twins/session-$(date +%s).log"
```

The transcript summarises actions. The exact binary and text streams live in the archive. Treat logs, archives and indexes as private. They can expose device identifiers, station paths, controller state and vendor information. Keep them out of public issues and repositories.

Each verified target produces one `.tar.zst`. Keep the batch JSON beside its archives when moving them. Duplicate target references share evidence. A station snapshot is separate. Supply the actual filenames to check either a batch or a single archive without accessing a drive.

```sh
python3 -IBS disktwin.py --verify DiskTwin-BATCH.json
python3 -IBS disktwin.py --verify CAPTURE.tar.zst --json
```

- `manifest.json` records the capture identity, source, schema, timing, flags, helpers, attempts, selected outputs, exclusions, warnings and payload SHA-256 values. `attempts.jsonl` records the command history, including skipped helpers. The index binds each 0.4 and 0.5 capture to its final size, digest and sibling name.
- `fixture.json` records device identity, geometry, observations, namespaces and the zero-fill contract. Use `geometry.size_bytes` and `geometry.logical_sector_bytes` only when present and consistent. Use the recorded namespace ID. Capacity conflicts and uncertain identity can withhold geometry. Never substitute a default sector size or treat unavailable replies as zero.
- `readiness.inventory` describes identity and geometry. Native SAS metrics, NVMe controller and namespace coverage, and `overall_smart` describe different things. Check each fact required by a test. A historical counter or a command exit of zero cannot establish overall health. A missing Boolean SMART result means unknown.
- The offline check accepts supported 0.2, 0.3 and 0.4 evidence without rewriting it. Their older summaries retain the original limitations. For 0.5 the reader also re-derives geometry and health from the recorded replies and checks the attempt journal and index counts. Invalid aliases are reported separately in JSON so you can still inspect verified primary archives. Older indexes may lack digests. Integrity checks detect inconsistent bytes and records. They cannot authenticate an unknown producer or recover observations that were never made.

### Before returning a drive

1. Check the archive and the batch index on independent storage. A sync error can leave a visible file of uncertain durability. Keep the staging directory and verify the candidate independently. A failed index publish can leave a private `.unpublished` copy.
2. Check the actual fixture scope. A controller has separate `namespaces` with LBA format, protection and metadata sizes. Use a confirmed namespace for zero-filled media. The reader never silently turns a missing second namespace into controller-wide capacity. Inspect `missing_namespaces` and the recorded sector size before replay.
3. Look at coverage. `pages` counts framed binary VPD and LOG SENSE replies from eligible advertised lists. Missing directories give unknown coverage. A short successful binary reply can use one remaining attempt for a hexadecimal alternative. That text is preserved separately and never counted as a complete binary page. A timeout, rejection or failed decoder cannot silently become a valid reply.
4. Check `smart/basic-json.out` for the baseline `smartctl -a -j` request on eligible paths. Text, extended JSON, native logs and original error streams are preserved independently. A failing SMART report can be a successful capture. Missing tools, unsupported paths and disputed observations can leave health unknown. If a required utility was absent, fix the station and take a fresh capture while the drive is still available.

Capture exit 0 means the selected work finished without a blocking capture error. Read the coverage even then. Nonzero can indicate an unresolved target, conflicting evidence, exhausted retries, missing publication or interruption. Offline verification returns nonzero for incomplete or invalid input. CLI usage errors return 2 and an interrupted capture normally returns 130.

## Optional managed setup

The setup ZIP runs directly. The source ZIP is a self-contained product tree to extract and run, test or rebuild. All three formats use the same portable program. Choose one method.

```sh
python3 -IBS DiskTwin-0.5.0-setup.zip --user
python3 -IBS disktwin.py setup --user
python3 -IBS source/disktwin/disktwin.py setup --user
```

Interactive setup previews changes and defaults to No. Without a terminal or with `--json`, changes require `--apply`. Use `--dry-run` for a preview. The ZIP supports `--scratch DIR` for temporary files. Creating or removing an installation never starts the collector or modifies shell startup files.

| Selection | Command | Software state |
|---|---|---|
| `--user` | `~/.local/bin/disktwin` | `~/.local/share/disktwin` |
| `--system` | `/usr/local/bin/disktwin` | `/usr/local/share/disktwin` |
| `--portable DIR` or `--prefix DIR` | `DIR/bin/disktwin` | `DIR/share/disktwin` |

Use an explicit scope when elevated. Use a local filesystem supporting permissions, advisory locks, atomic no-replace rename and directory sync. A moved installation still needs the recorded Python interpreter. Run the loose file when these features are unavailable. Use the full command path if another copy wins on PATH.

```sh
~/.local/bin/disktwin status
~/.local/bin/disktwin doctor --smoke
~/.local/bin/disktwin versions --json
~/.local/bin/disktwin verify
~/.local/bin/disktwin compare ./disktwin.py
~/.local/bin/disktwin update ./disktwin.py --offline --dry-run
```

`verify` checks software. `--verify ARCHIVE` checks evidence. Local maintenance works offline. `--online` explicitly requests GitHub access. For example, `update --online --channel stable --dry-run` considers only eligible DiskTwin releases. Specify `--tag disktwin-v0.5.0` for an exact release. Candidate releases need `--channel candidate`. Check the selected version and origin before applying. Use trusted media. A package manifest or adjacent checksum list alone cannot establish its publisher.

For a pinned installation use `setup --user --verify required --expected-sha256 HEX` with the trusted digest of the supplied file, including the outer ZIP when using one. Installed `verify --expected-sha256 HEX` checks the portable payload. A pin supplied again for an unchanged copy proves this invocation only. It does not rewrite the retained origin receipt. Default `auto` allows a structurally valid unverified local copy. `required` needs an independent reference. `off` skips optional comparisons. An explicit conflicting digest blocks normal setup. Inspect unexpected bytes before proceeding.

### Recovery and removal

Use `doctor --smoke` to run the installed launcher as well as the selected payloads. With a missing lock, stop other instances and use `repair` from a fresh trusted file. If both roles are damaged and have different bytes, use the original application as repair media first. A partial repair exits 3 and names the remaining role and digest. Run `repair --setup-only` with the exact provider media, then repeat `doctor --smoke`. Review each preview before adding `--apply`.

- `rollback` selects a retained intact application. `update --setup-only` and `rollback --setup-only` manage the setup provider independently. `versions --pin ID` protects a copy until `versions --unpin ID`. `cleanup` lists unprotected intact software eligible for removal.
- If a command is missing or damaged, start a separate trusted copy with `python3 -IBS disktwin.py repair --user`. Supply the exact original media as an additional argument for missing or damaged payloads. Preserve modified files. If the launcher itself was modified, check the path and ownership, then move the changed file aside for review before repairing from fresh media. If a change was interrupted, first run `python3 -IBS disktwin.py recover --user` from fresh media. Use the original prefix. Repeating recovery is safe.
- `uninstall` retires the command and removes eligible owned software. Changed files, unknown files, pins, captures, logs and staging evidence are preserved. Empty store directories and a lock can remain. Never put workshop evidence inside the installation.
- Maintenance JSON schema 1 includes outcome, scope, source, active and proposed selections, changes and blockers. Exit 0 includes previews and cancellations. Check the outcome before assuming a change. Exit 1 indicates an operational error, 2 usage or missing selection, 3 validation or drift, 4 ownership or contention, 5 pending recovery and 130 interruption.

## Build from the source ZIP

From the extracted root, run these commands on Linux. Use an empty build directory. The local tests use disposable files and scripted device responses.

```sh
python3 -IBS tests/disktwin.py
python3 -IBS -m unittest discover -s tests/delivery/disktwin -v
python3 -IBS tools/disktwin/build.py dist
(cd dist && sha256sum -c SHA256SUMS)
```

Compare rebuilt digests to the release. The published checksum list additionally covers the separate validation record. See the source notice in `docs/disktwin/NOTICE.md`. Virtual devices and synthetic probes exercise software behaviour. They do not qualify physical drives, adapters or controllers.
