# Independent review of DiskTest 0.9.0-rc.14 delivery

Independent subagent `/root/delivery_gate` tested [6eec429867701b895c68e83aa5ffdd29d694f916](https://github.com/Julesc013/disktest/commit/6eec429867701b895c68e83aa5ffdd29d694f916), tree `323c274f243fdad12ff683da49fa0ce3858d100d`, runtime SHA-256 `04e78c973a37da3ba66155edd3823a00b4872df808a831b2489200c23710e593`, on 28 December 2026 UTC.

## Decisions

| Gate | Independent decision | Scope |
| --- | --- | --- |
| R5-G6 | Passed | Four delivery formats and managed installation, upgrade, rollback, recovery and removal |
| R5-G7 | Passed | Eight stable interpreter versions, separate experimental preview and twelve Linux userspaces |
| R5-G9 | Passed | Packaged instructions, bounded support claims, operator terminals and report handling |

These decisions cover the reviewed software, private files and disposable virtual controllers. Physical hardware, operator certification, non-Linux behavior, public download verification and stable release approval remain outside scope.

## Review inputs and reproduction

I reviewed both attempts of [application run 52322560958](https://github.com/Julesc013/disktest/actions/runs/52322560958) against the committed [workflow](https://github.com/Julesc013/disktest/blob/6eec429867701b895c68e83aa5ffdd29d694f916/.github/workflows/workshop.yml) and its validators. The [source job](https://github.com/Julesc013/disktest/actions/runs/52322560958/job/161820940376) reported 3,687 inputs with fingerprint `d4aaa07d0213d03b29fbd080c55f8ce168748880ca97d342cfd68841389ebf07`, excluding only the readiness register. I excluded the archived controller job.

The local environment was Debian 13 x86-64, CPython 3.12.16 and zstd 1.5.7. All 33 local command batches met their expected outcomes, including deliberate failures. The checkout stayed clean. After the workspace disconnected I reconstructed this local summary from completed observations. The original local logs are unavailable.

`BUILD` and `OUT` designate fresh destinations. `DIST` contains the supplied six-file build of the reviewed commit. For local checks I used a private temporary directory, home and XDG directories, ordinary files and simulated controllers, without elevation, network calls or physical devices.

```sh
python3 -B tools/build_formats.py --output-dir "$BUILD"
python3 -IB tests/engine/measure_delivery.py --downloads "$DIST"
for previous in 0.9.0-rc.4 0.9.0-rc.13
do
    python3 -IB tests/engine/measure_install.py --predecessor "$previous" --downloaded "$DIST/DiskTest-0.9.0-rc.14-python.zip"
done
python3 -B -m tests.engine.measure_install
python3 -IB tools/qualify_application_cli.py --expected-python 3.12.16 --output "$OUT"
```

## R5-G6 delivery and lifecycle

All six local rebuild outputs matched the supplied local files byte for byte. SHA-256 was `7b839762487cf8d72c6accf87b25470a333ef622b18699b9b4aa4957f20cde91` for `DELIVERY_MANIFEST.json` and `fea1b977b558551a8a10874ff61a668bd41a89bb13f0777284e19b68f1aa9dda` for the ZIP. ZIP, pyz, wheel and source measured 6,520,956, 332,824, 338,654 and 237,827 bytes respectively. I compared 1,339 authored ZIP files with Git blobs and modes, matched 78 runtime sources totaling 1,068,805 bytes across formats and checked the wheel’s `RECORD`. Every format rejected a changed byte, a symlink substitution and a missing file. The source rebuilt a wheel offline. Each format produced two PASS results and one expected STOP, exercised SSD, PI2 and support-copy paths and refused nine adverse cases.

I recomputed the manifest and runtime digests from each of the 12 Linux build logs. All gave hosted manifest SHA-256 `df446ae78da9bebbc52f0fed7dcd32148495b61feb28948706d9edc299f20243`. Substituting only the local source encoder version 1.5.7 for 1.6.0 in that JSON reproduced the local manifest digest exactly. All four payload hashes and lengths agree across builds.

RC4 and RC13 user installs and RC13 custom installs each completed 13 transitions including rollback, re-upgrade, removal and repeated removal. Eight reports per route verified. Wrong digests and swapped reports failed. External provider files and 30 companion members survived. Bash, Zsh, dash, command shadowing and portable relocation checks covered settings, journals and reports. I injected `os._exit(37)` after the third replacement in `Transaction.apply` during install and removal. Recovery refused a mismatched transaction and protected a later edit. A live process blocked uninstall. Moving that edit aside allowed restoration of 87 files totaling 1,214,701 bytes with their modes. The installed doctor check passed.

The [custom-prefix result](https://github.com/Julesc013/disktest/actions/runs/52322560958/job/161821044514) used the ZIP digest above and RC13 `f57a36cc15bc15c604267685e5ee5c15dfbd0603`. It matched all eight reports, 13 transitions, both wrong-input refusals, shell coverage and preference retention. The [matrix check](https://github.com/Julesc013/disktest/actions/runs/52322560958/job/161861889224) rebuilt and checked four formats and both user upgrades. In the [transport console](https://github.com/Julesc013/disktest/actions/runs/52322560958/job/161820940599), virtio and SAS rejected a group-writable installer, ran the installed metadata command and retained technician files after removal. SAS restored the exact launcher after interrupted removal and verified the RC13 system upgrade, rollback and re-upgrade in Bash, dash, Zsh and fish.

## R5-G7 Linux and interpreter behavior

The earlier [3.8.20 job](https://github.com/Julesc013/disktest/actions/runs/52315166490/job/161795739320) on `69d6783933419a785f536e3cba035105654e6289` recorded one error in 1,322 methods. I reviewed its receipt and removed `fcntl.F_GETPIPE_SZ` in an isolated 3.12.16 process. That reproduced the `AttributeError` before the fourth child in the full stderr pipe test. The only change between that commit and this input was `tests/engine/test_delivery_result.py`. I checked the regenerated package metadata and unchanged runtime. The corrected test passed with a 65,536-byte pipe on 3.12.16 and a pipe reduced to 4,096 bytes using `F_SETPIPE_SZ` on 3.13.5. Writes of 4,096 bytes and one byte both encountered EAGAIN before blocking mode was restored for child handoff. Exit codes were 0, 3, 3, 3. I checked native 3.8.20 separately in the hosted logs.

CLI qualification covered seven orders, seven refusals of edited reports and six invalid invocations. I replayed `check_application_matrix.validate_cli_lane` with fresh references and the rebuilt pyz. It rejected 14 altered records including a rehashed false sample count, a swapped journal, missing or truncated replies, changed provenance, invocation and exit status, and duplicates. A wrong interpreter requirement failed without writing a receipt.

I compared the ordered, fully qualified method names and individual success markers in all nine logs. Each had 1,322 distinct methods, the same sequence and unchanged inputs. SHA-256 of the method names with one LF after each was `03d3c88cbb636a20b8ae8c166f43bb943d61131a56501888cf9460a2f8b9012d`. CPython 3.8.20, 3.9.25, 3.10.22, 3.11.18, 3.12.16, 3.13.18, 3.14.10 and 3.15.2 passed. Experimental 3.16.0a2 passed separately. Each CLI job verified seven orders and refused seven edited reports and six invalid requests. The [corrected 3.8.20 job](https://github.com/Julesc013/disktest/actions/runs/52322560958/job/161821044708) lacked a hosted binary, checked the pinned source archive and built CPython. It explicitly passed the previously failing pipe test. The suite took 2,466.260 seconds.

All 12 Linux userspace jobs matched the [configured set](https://github.com/Julesc013/disktest/blob/6eec429867701b895c68e83aa5ffdd29d694f916/tools/validation_lanes.py). I checked 11 distinct base image digests and the separate SystemRescue 13.03 ISO verification path. The [offline script](https://github.com/Julesc013/disktest/blob/6eec429867701b895c68e83aa5ffdd29d694f916/tools/qualify_workshop.py) and matrix checker covered 144 reports and 144 edited-grade refusals across source, pyz and installed entries, plus 36 invalid-target refusals. UBI 8, 9 and 10 lacked both `fio` and `e2fsprogs` in the enabled repositories. These are offline application checks in userspaces sharing the host kernel. SystemRescue was extracted from an ISO. No UBI result qualifies RHEL.

## R5-G9 instructions, terminal and evidence

From the verified ZIP I ran `python3 -IBS run.py --scripted read --keep-evidence "$TMPDIR/record" --report --save-report` and exercised the installed command. On `fa2c7fd1` closed managed streams could lose both reports with exit 1. A full warning pipe and mode-0500 home blocked for over five seconds after 4,850 bytes or returned 120 on disconnection. With malformed preferences and `2>&-`, exit 0 accompanied 4,982 bytes of stdout contaminated by a warning. A private trace claimed successful close on stdout loss. I rechecked the `56dabee7` fixes and subsequent missing-stdin correction on the final commit.

Healthy copies matched at 4,850 bytes. Closed, full and disconnected stdout each gave exit 3, one matching trace loss and a saved copy accepted by `--verify-report`. Closed stderr alone gave 0. With the unwritable home and undrained full stderr the command returned 3 in 0.944 seconds and stdout verified. Malformed preferences no longer contaminated stdout. With `0<&-` each of `--verify-report`, `--verify-incomplete` and `--verify-diagnostic` returned 3 without a traceback.

I checked 20 packaged pages, 168 links, four tag paths against local targets and 44 anchors. The [corrected station instructions](https://github.com/Julesc013/disktest/blob/6eec429867701b895c68e83aa5ffdd29d694f916/docs/INSTALLATION.md#workshop-station-checklist) cover initial PID, user and cgroup namespaces, procfs and external provider privilege limits. I exercised three retained walkthroughs, interrupted diagnostics, eight PTYs from 40 to 160 columns totaling 60,608 bytes, 27 UI tests, 13 focused checks and 22 offline controls.

I compared actual `os.pwritev` sizes with reports in 11 simulated held-file cases. Completed zero recorded 16,384 principal bytes plus 512 sample bytes. Skipped zero could give a sample-only PASS with surface and persistence work outstanding. Skip and End recorded 8,192 principal bytes against Finish at 16,384. Rehashed false totals and false completions failed, including six edits to those three outcomes. Six simulated SAS second-log transport failures each issued one firmware start. Contradictions prevented PASS, uncertainty verified as incomplete and rehashed false PASS failed.

I checked the [terminal JSON](https://github.com/Julesc013/disktest/actions/runs/52322560958/job/161820939956) against the ordered gallery and concurrency schedule. Eight screen and report pairs were distinct across SAS and SAT from 40 to 160 columns. The seven batches at 1, 8, 12 and 16 pairs totaled 73 pairs, 70 reports and one expected isolation in each adverse batch. Maximum observed PSS was 546,794 KiB. In the installed guest PTY, Verify accepted the original PASS, rejected a changed grade, denied competing readers and matched operator files with the administrator-owned job.

## Guest retry and archive replay

[Orders](https://github.com/Julesc013/disktest/actions/runs/52322560958/job/161820940600) failed while Debian configured `linux-image-6.12.122+deb13-amd64`. The post-install script could not replace `/initrd.img`. The image build failed before copying the program, and Actions skipped the orders exercise and final rehearsal. The [second attempt](https://github.com/Julesc013/disktest/actions/runs/52322560958/job/161863400751) passed all ten orders on the same source. Seven managed orders accepted their original grades, including one fault result, and rejected the opposite grade. Inconsistent ATA registers, an earlier writer and a second quiet port prevented admission in the other three cases.

I independently checked ten orders, 11 [recovery](https://github.com/Julesc013/disktest/actions/runs/52322560958/job/161820940398) and 17 transport consoles against the [boot schedule](https://github.com/Julesc013/disktest/blob/6eec429867701b895c68e83aa5ffdd29d694f916/tools/guest/boot.sh). For each I checked the PASS and lifecycle markers and recomputed SHA-256 over the LF-terminated lines between BEGIN and END from the timestamp-stripped job log. Each digest matched its corresponding VERIFIED line. An edited first console failed the digest check in each batch.

I matched all 38 uploads totaling 2,651,888 bytes to GitHub artifact IDs, names, lengths, source and logged SHA-256 values. The [rehearsal](https://github.com/Julesc013/disktest/actions/runs/52322560958/job/161881496541) reported seven files and six supplied-file checks. I reproduced the SHA-256 of `SHA256SUMS` from the other six digests and filenames in sorted order. The result was `c7d7d879181ec2c64a5ea603ca0bb48c773b90564fada9f2ed53549a93c37412`.

I read the [separate replay workflow](https://github.com/Julesc013/disktest/blob/7f64b8361baab691c9db1ff7fb9e4afcbfaa1cab/.github/workflows/measurement-review.yml). Its [successful job](https://github.com/Julesc013/disktest/actions/runs/52340853941/job/161883522216) checked out the frozen application commit, compared every raw artifact ZIP with API metadata and every file with the extracted copy, and reran `tools/check_application_matrix.py` and `tools/qualify_candidate.py`. The matrix, validation and checksums matched byte for byte. The raw downloads and rebuild ran on the hosted worker. I independently checked the emitted evidence against the application logs and API metadata.

I concatenated all 28 numbered `RC14_PACKET_` frames in order and decoded 36,916 bytes of JSON with SHA-256 `ded862c8e15d1c524c4afc172905643876a468cf8cdb1ee567fa745d197c4eea`. I checked the 38 archive identities, 50 member names, output hashes, 78 runtime entries, five named test results per interpreter, 12 Linux records, gallery and terminal counts, and 38 boot records. The replay rejected 14 malformed inputs, including a synthetic skip on Python 3.8, a rehashed grade change, a truncated journal and duplicate boots. My independent comparisons detected all six further edits to archive length, report count, skip count, runtime hash, boot order and Linux grade rejection.

I reproduced all three archived guest JSON hashes using sorted keys and a final LF. The merged job output also contains ten controller counter lines explicitly routed to stderr by the boot script. Separating those lines reproduced the archived stdout hashes for orders, recovery and transport at 6,432, 9,140 and 14,325 bytes respectively.

## Measured local cost

Single observations on a shared host used monotonic wall time and `os.wait4` resource accounting. Peak RSS refers to the measured process or largest child.

| Check | Wall s | User s | System s | Peak KiB |
| --- | ---: | ---: | ---: | ---: |
| Four formats | 177.690 | 73.136 | 8.884 | 51,492 |
| RC4 user | 90.126 | 32.344 | 7.199 | 56,960 |
| RC13 user | 81.000 | 30.823 | 6.528 | 57,084 |
| RC13 custom | 85.288 | 32.423 | 7.400 | 57,208 |
| CLI replay | 29.614 | 13.620 | 1.755 | 26,956 |
| Gallery and UI tests | 61.837 | 40.031 | 5.407 | 35,040 |
| SAS histories | 15.592 | 12.777 | 2.469 | 39,860 |

I approve R5-G6, R5-G7 and R5-G9 for the frozen revision above. No unresolved objection remains in these three software gates.

Signed by independent subagent `/root/delivery_gate` on 28 December 2026 UTC.
