# Native lsblk compatibility for version 2.0

Reviewed 2026-11-25. Scope: util-linux command capabilities and available metadata. This is separate from Python, shell and terminal support.

## Supported behavior and the oldest useful interface

The adaptive collector should use **util-linux 2.27 or newer with JSON support**, always requesting NAME. It does not need the later `--tree` option: in 2.27 the NAME column already carries the tree flag, and `--json` leaves that flag enabled. Omitting the redundant flag extends the interface baseline from 2.31 to 2.27 while preserving the modern JSON hierarchy.

This is a capability baseline, not certification of every build or device configuration. Vendor backports and build choices can differ. Check the actual interface and fields instead of rejecting a version string.

Ordinary native arguments are forwarded to the selected native program. That remains useful with older releases, including those before JSON. Unsupported native arguments should keep the native error and exit status; silently removing a requested filter, output option or operand would change the command's meaning.

### Why not reconstruct old human-readable output?

lsblk first appeared in util-linux 2.19. That release has no JSON, no pairs format and no PKNAME parent field. Pairs output arrived in 2.20, while PKNAME first appears in the 2.23 major-release source. Raw and pairs modes explicitly disable tree presentation in those sources.

A pre-2.27 adaptive implementation would therefore need another parser and, for versions with parent fields, a separate topology reconstruction policy. That policy needs particular care for repeated devices, multiple parents and selected devices whose parents are outside the result. It would still not cover the first releases without obtaining relationships elsewhere. Version 2.0 keeps the JSON collector rather than introducing that additional inventory implementation. An unsupported-JSON error should explain the minimum interface and the native passthrough alternative.

## Command and feature handling

| Capability or request | Compatibility rule |
| --- | --- |
| `--json` | Required for adaptive collection. If unsupported, report that adaptive mode is unavailable; ordinary native calls remain usable. |
| NAME | Required for identity and hierarchy. Never omit it. |
| `--output` | Request the explicit candidate fields; available from the first lsblk release. |
| `--tree` | Added in 2.31; unnecessary because NAME enables the JSON tree. Do not send it solely to obtain the default hierarchy. |
| `--merge` | Added in 2.34. If explicitly enabled in config and unsupported, fail clearly instead of silently changing the requested grouping. |
| `--list-columns --json` | Added in 2.40. Use only for capability discovery, with older-help fallback. |
| Old help headings | Recognize `Available columns:`, `Available columns (for --output):`, and `Available output columns:` under the C locale. The 2.27 binary uses the second form. |
| Unsupported optional field | Warn, omit that field, and retry once; remember the negotiated field set during a live session. |
| Unsupported required field | Fail explicitly; do not fabricate data or silently reduce the view. |
| MOUNTPOINTS on an older release | Do not relabel singular MOUNTPOINT as plural MOUNTPOINTS: one mountpoint is not the same information as every mountpoint. |
| Null value in a supported field | Keep it as unknown/blank. Required means the field is retained and supported, not that every row has a value. |
| Older JSON scalar types | Accept string-valued data as well as newer numbers/booleans. Preserve zero and false distinctly from null. |
| Permission, device, sysfs or malformed-JSON failure | Report the real error. These are not evidence of unsupported columns and must not trigger speculative argument removal. |
| Explicit user native flags | Forward unchanged; native lsblk owns their validation and behavior. |

Only an error consisting of recognized unknown-column diagnostics should trigger optional-column negotiation. A renamed native executable may use its basename in diagnostics; accept that exact known name without broadly treating unrelated errors as compatibility failures.

## History of the 38 configured fields

The table below records the **first major release tag whose source contains each field**. Every major tag from v2.19 through v2.37 was inspected, rather than inferring dates from a few snapshots. Exact source URLs and SHA-256 hashes are in `source-capability-matrix.json`. This describes upstream source history, not a claim about every vendor build or backport.

| First major release | Fields from the supplied configuration |
| --- | --- |
| 2.19 | NAME, SIZE, FSTYPE, LABEL, UUID, MODEL, MAJ:MIN, ROTA, RM, RO, PHY-SEC, LOG-SEC, MIN-IO, OPT-IO, ALIGNMENT |
| 2.20 | TYPE, DISC-GRAN, DISC-MAX, DISC-ZERO, STATE |
| 2.22 | WWN, PARTLABEL, PARTUUID |
| 2.23 | TRAN, HCTL |
| 2.24 | SERIAL |
| 2.25 | PARTTYPE |
| 2.26 | HOTPLUG |
| 2.30 | ZONED |
| 2.33 | PTTYPE, FSUSE%, FSAVAIL, FSSIZE, FSUSED, PTUUID |
| 2.35 | FSVER, PARTTYPENAME |
| 2.37 | MOUNTPOINTS |

Thus the 2.27 source supports 28 of the configured 38 fields; 2.37 is the first inspected major release with all 38. Missing fields necessarily change what can be displayed on older releases. This is a backend data limitation, not a reason to change the modern default presentation.

## Executed evidence

An actual util-linux **2.27** binary was built locally from the unmodified official release tarball. Its SHA-256 matched the official kernel.org checksum file; the checksum file's signature was not separately verified. Nothing was installed on the host. The build disabled optional udev, SELinux and Python integration and used two modern-compiler compatibility flags: inclusion of `sys/sysmacros.h` and allowing the old configure probes' implicit-function-declaration warnings. Source files were not patched.

Actual results:

- `--version` reports util-linux 2.27 and exits successfully.
- `--help` succeeds and exposes the historical column-list heading.
- `--tree`, `--merge` and `--list-columns` are rejected as unsupported options.
- `--json --output NAME` is recognized, then fails because this environment lacks `/sys/dev/block`.
- The version-2.0 candidate's `--auto-check` successfully parses that real older help, reports 38 configured/28 supported fields and identifies the ten unavailable fields. Its nonzero status indicates those missing configured fields, not a failed help parser.

The candidate metadata check is recorded with its exact source digest in `wrapper-2.27-check.json`; the runtime may subsequently receive unrelated changes, so consult that digest when reproducing the observation. The native build and command results are in `native-2.27-execution.json`; captured help is in `native-2.27-help.txt`.

This does **not** establish successful 2.27 live inventory or performance on physical hardware. The default displayed tree still needs real-host checks across supported environments. The source-format and mocked-data tests are additional evidence, not replacements for that distinction.

## Primary sources

- [2.19 release notes: new lsblk command](https://www.kernel.org/pub/linux/utils/util-linux/v2.19/v2.19-ReleaseNotes).
- [2.20 release notes: pairs output and new columns](https://www.kernel.org/pub/linux/utils/util-linux/v2.20/v2.20-ReleaseNotes).
- [2.23 release notes: transport-related columns](https://www.kernel.org/pub/linux/utils/util-linux/v2.23/v2.23-ReleaseNotes).
- [2.27 release notes: JSON output](https://www.kernel.org/pub/linux/utils/util-linux/v2.27/v2.27-ReleaseNotes).
- [2.31 release notes: explicit tree option](https://www.kernel.org/pub/linux/utils/util-linux/v2.31/v2.31-ReleaseNotes).
- [2.33 release notes: JSON scalar typing](https://www.kernel.org/pub/linux/utils/util-linux/v2.33/v2.33-ReleaseNotes).
- [2.34 release notes: merge and graph handling](https://www.kernel.org/pub/linux/utils/util-linux/v2.34/v2.34-ReleaseNotes).
- [2.35 release notes: FSVER and PARTTYPENAME](https://www.kernel.org/pub/linux/utils/util-linux/v2.35/v2.35-ReleaseNotes).
- [2.37 release notes: MOUNTPOINTS](https://www.kernel.org/pub/linux/utils/util-linux/v2.37/v2.37-ReleaseNotes).
- [2.40 release notes: column discovery](https://www.kernel.org/pub/linux/utils/util-linux/v2.40/v2.40-ReleaseNotes).
- [Official tagged source repository](https://github.com/util-linux/util-linux); individual file URLs are retained in the JSON evidence.
