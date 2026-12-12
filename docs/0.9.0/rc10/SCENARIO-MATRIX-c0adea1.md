# DiskTest RC10 exact integrated synthetic outcome matrix

Actual `dev` commit `c0adea1386c3f53f4e4842ea15e864b6b9d86fe1`, tree `06b10ae57744aa9025446f4d113e2157c6add796`, runtime SHA-256 `6fb33538dd4d9f36d0af8f180e4c8bfd330b5f9695f7d39296ac2d35f3421296`, CPython 3.12.16, 12 December 2026 AEDT. The actual command `python3 -B tools/validate_cli08.py --output-dir <audit>/cli` ran all 51 explicit `--simulate` subprocesses with fixed flags, separate synthetic identities, no physical commands. Every expected exit and displayed disposition matched the independent verifier; each exact buffer SHA-256 was recomputed before extracting its visible Result/Why/Full readback. The expected outcome is **not a drive-health claim**: PASS is 22 simulated procedures; 21 held, 3 drive-failed and 5 stopped (including unsafe identity change). The 51/51 is correct software response, not 51 good drives.

Read the [full engineering report](RESUMED-ENGINEERING-REPORT-2026-12-12.md), support matrix and field limits. Some scenario names represent specifically reviewed capability/geometry paths; simulated PASS does not prove a native filesystem/backend/firmware or physical device can implement it. Actual physical and site/operator gates remain explicitly open. “Full readback” below is the product’s actual software assessment, not evidence that the original data were compared or physical capacity tested.

| Scenario | Exit | Actual displayed conclusion | Actual Why | Full readback |
| --- | ---: | --- | --- | --- |
| `sata-hdd` | 0 | PASS — Required tests completed | Every required check in this procedure completed successfully (clean). | not selected; a zero write does not prove readback |
| `sas-hdd` | 0 | PASS — Required tests completed | Every required check in this procedure completed successfully (clean). | not selected; a zero write does not prove readback |
| `sas-short-same-hour` | 0 | PASS — Required tests completed | Every required check in this procedure completed successfully (clean). | not selected; a zero write does not prove readback |
| `ssd-no-discard` | 0 | PASS — Required tests completed | Every required check in this procedure completed successfully (clean). | full logical read complete; original byte values were not compared |
| `sata-ssd` | 0 | PASS — Required tests completed | Every required check in this procedure completed successfully (clean). | full logical read complete; original byte values were not compared |
| `nvme-ssd` | 0 | PASS — Required tests completed | Every required check in this procedure completed successfully (clean). | full logical read complete; original byte values were not compared |
| `nvme-4kn` | 0 | PASS — Required tests completed | Every required check in this procedure completed successfully (clean). | full logical read complete; original byte values were not compared |
| `nvme-legacy-dell` | 0 | PASS — Required tests completed | Every required check in this procedure completed successfully (clean). | full logical read complete; original byte values were not compared |
| `nvme-permission-denied` | 3 | HOLD — Diagnostics collected; testing is still required | Current overall health was not established | not established; no host coverage credited |
| `hpe-hdd` | 0 | PASS — Required tests completed | Every required check in this procedure completed successfully (clean). | full logical read complete; original byte values were not compared |
| `hpe-ssd` | 0 | PASS — Required tests completed | Every required check in this procedure completed successfully (clean). | full logical read complete; original byte values were not compared |
| `missing-host-tools` | 3 | HOLD — Not qualified for release | Front sample write and comparison: missing tools: fio | not established; no host coverage credited |
| `read-backend-unavailable` | 3 | HOLD — Not qualified for release | One full logical read could not start: fio: unrecognized option '--direct=1' [no transfer started] | not established |
| `emc-520` | 4 | STOP — Testing needs a compatible system | Logical data length 520 B is not supported by these ordinary Linux I/O backends; collect native capacity/protection evidence without converting format; Endpoint is generic, not an established ordinary disk data endpoint | not established; no host coverage credited |
| `sun-disk` | 4 | STOP — Full logical read completed; specialist acceptance remains | The permitted local checks completed without host writes. This does not qualify the drive for its intended system. | full logical read complete; original byte values were not compared |
| `usb-limited` | 3 | HOLD — Diagnostics collected; testing is still required | Current overall health was not established | not established; no host coverage credited |
| `medium-error` | 2 | FAIL — Drive failed required checks | Unacceptable current media condition: pending sectors=1 (present before or after testing) | not established |
| `crc-error` | 3 | HOLD — Testing incomplete: connection needs attention | ATA attribute 199 increased: 0 -> 1 | not selected; a zero write does not prove readback |
| `unsupported-selftest` | 0 | PASS — Required tests completed | Every required check in this procedure completed successfully (clean). | not selected; a zero write does not prove readback |
| `identity-change` | 2 | STOP — Testing stopped: target safety needs attention | Synthetic target identity/instance changed; binding invalidated before next operation | not established; no host coverage credited |
| `discard-error` | 3 | HOLD — Not qualified for release | Selected final discard is unsupported or incomplete on this path; no alternate mutation was attempted | full logical read complete; original byte values were not compared |
| `cancel` | 130 | HOLD — Testing interrupted; coverage is incomplete | Command stopped or deadline reached; its stage is incomplete | not established |
| `sata-hdd-1k` | 0 | PASS — Required tests completed | Every required check in this procedure completed successfully (clean). | not selected; a zero write does not prove readback |
| `sata-hdd-2k` | 0 | PASS — Required tests completed | Every required check in this procedure completed successfully (clean). | not selected; a zero write does not prove readback |
| `sata-8k-physical` | 0 | PASS — Required tests completed | Every required check in this procedure completed successfully (clean). | not selected; a zero write does not prove readback |
| `nvme-8k` | 3 | HOLD — Not qualified for release | Temporary GPT and scratch partition: ext4 backend has no validated block-size path for this logical geometry; independent surface tests remain eligible | full logical read complete; original byte values were not compared |
| `sas-4kn-pi2` | 0 | PASS — Required tests completed | Every required check in this procedure completed successfully (clean). | not selected; a zero write does not prove readback |
| `scsi-8k-native` | 4 | STOP — Testing needs a compatible system | This logical block exceeds the host page size and has no independently verified Linux block geometry; collect native diagnostics for a specialist route; Endpoint is generic, not an established ordinary disk data endpoint | not established; no host coverage credited |
| `ata-pending` | 2 | FAIL — Drive failed required checks | Unacceptable current media condition: pending sectors=4 (present before or after testing) | not established; no host coverage credited |
| `nvme-worn` | 3 | HOLD — Not qualified for release | Estimated endurance used=120%; rated endurance has been consumed, deployment acceptance is required | full logical read complete; original byte values were not compared |
| `scsi-history` | 3 | HOLD — Not qualified for release | Existing scsi_grown_defect_list=3; inspect history and applicable acceptance criteria even if unchanged | not selected; a zero write does not prove readback |
| `async-fallback` | 0 | PASS — Required tests completed | Every required check in this procedure completed successfully (clean). | full logical read complete; original byte values were not compared |
| `flush-error` | 3 | HOLD — Testing incomplete: connection needs attention | Device cache synchronization failed: Input/output error | not selected; a zero write does not prove readback |
| `unknown-media` | 0 | PASS — Required tests completed | Every required check in this procedure completed successfully (clean). | full logical read complete; original byte values were not compared |
| `encrypted-layout` | 3 | HOLD — Not qualified for release | Existing encryption-container metadata is preserved; only nonmutating reads and diagnostics are permitted | full logical read complete; original byte values were not compared |
| `inactive-member` | 3 | HOLD — Not qualified for release | Existing storage-member metadata may belong to retained data or an offline array; preserve it unless its destruction is explicitly authorized | full logical read complete; original byte values were not compared |
| `sed-locked` | 4 | STOP — Testing needs a compatible system | ATA security is enabled and locked; no automatic unlock or erasure | not established; no host coverage credited |
| `missing-metadata-tools` | 3 | HOLD — Not qualified for release | Temporary GPT and scratch partition: missing tools: parted | not selected; a zero write does not prove readback |
| `hpe-unknown-defects` | 3 | HOLD — Not qualified for release | Grown-defect element count is unavailable: the reported 1-byte list has an unknown format; bytes are not defects | full logical read complete; original byte values were not compared |
| `other-disk-events` | 0 | PASS — Required tests completed | Every required check in this procedure completed successfully (clean). | full logical read complete; original byte values were not compared |
| `hot-hdd` | 0 | PASS — Required tests completed | Every required check in this procedure completed successfully (clean). | not selected; a zero write does not prove readback |
| `hot-ssd` | 0 | PASS — Required tests completed | Every required check in this procedure completed successfully (clean). | full logical read complete; original byte values were not compared |
| `nvme-temperature` | 3 | HOLD — Testing incomplete: temperature needs attention | NVMe temperature-critical warning is active; firmware reports a temperature condition requiring final review | full logical read complete; original byte values were not compared |
| `diagnostic-gap` | 3 | HOLD — Not qualified for release | Current overall health was not established | full logical read complete; original byte values were not compared |
| `diagnostic-command-gap` | 3 | HOLD — Not qualified for release | Fresh SMART safety query failed: a command failed; core SMART fallback did not establish complete required evidence: Core SMART query reported an error or unresolved diagnostic | not established; no host coverage credited |
| `read-resume` | 0 | PASS — Recovered | All required checks completed; the original incident and verified recovery remain in the evidence. | full logical read complete; original byte values were not compared |
| `write-resume` | 0 | PASS — Recovered | All required checks completed; the original incident and verified recovery remain in the evidence. | not selected; a zero write does not prove readback |
| `write-local-fault` | 3 | HOLD — Testing incomplete: connection needs attention | dd: error writing '/dev/sdz': Input/output error | not selected; a zero write does not prove readback |
| `write-growing-fault` | 2 | FAIL — Drive failed required checks | Unacceptable current media condition: pending sectors=1 (present before or after testing) | not selected; a zero write does not prove readback |
| `sata-hdd-1536` | 3 | HOLD — Not qualified for release | Temporary GPT and scratch partition: ext4 backend has no validated block-size path for this logical geometry; independent surface tests remain eligible | not selected; a zero write does not prove readback |
| `sata-ssd-3072` | 3 | HOLD — Not qualified for release | Temporary GPT and scratch partition: ext4 backend has no validated block-size path for this logical geometry; independent surface tests remain eligible | full logical read complete; original byte values were not compared |

## Independent receipt mapping

All 51 expected dispositions and exit codes matched. The complete raw CLI receipt is retained in the final exact local receipt archive. Per-scenario buffer digests are indexed there; no raw private field data or actual disk paths were used.
