This prerelease improves DiskTest's ability to complete an ordinary drive qualification after recoverable interruptions, diagnose affected logical ranges and communicate what the workshop should do next. It is intended for controlled field testing before 0.9 stable. Physical, operator and intended-system qualification remain separate from software verification.

## What changed

- **Firmware freshness:** a successful SCSI short result can complete before the first poll even when the newest entry is identical to the previous one. Verify the ordered history insertion/rotation and test kind, not just the top row. Identical unchanged rings, missing records, ambiguous activity and wrong-kind results remain unresolved.
- **Useful recovery alternatives:** select actions by the missing fact, target and observation state; reuse settled evidence before launching more work. Separate the limit on repeat attempts from distinct alternative actions. Keep explicit Auto/Ask/Stop, deadline and effects/identity/custody restrictions. Do not perform a redundant diagnostic write when the observed result already resolves the required decision.
- **Unified text:** Concise preserves the whole procedure and live progress; Normal adds relevant native disk commands and results, including failed state-changing attempts. Verbose includes all native attempts and human-readable observed results; Debug retains exact bytes and internal events. Repetitive provenance labels, inventory dumps and result footers are suppressed.
- **Recording:** Verbose is the default operator file, named `ORDER_BRAND_MODEL_SERIAL.log.txt` under the verified home. A separate private Debug journal is always retained, including with `--no-log`. Append history retains every progress observation; `--log-history display` retains the logical settled screen buffer without file rewriting. Existing files remain untouched; target changes have separate operator files, and the synchronized delivery receipt stays outside each closed file.
- **Native startup:** use trusted system lsblk with width-adaptive columns and bounded fallback. Permit read-only preview before the administrator-required execution boundary. Explicit legacy companion routes remain compatible; Auto does not launch them.
- **Text verification:** the current release gate retains actual console/log/PTY bytes and terminal-cell replays, not images. It requires the complete current scenario, verbosity, startup, control, delivery and screen-register evidence.

- **Adaptive continuation:** larger full-device operations use exact aligned checkpoints. A pure settled interruption can replay the unproved range from the last accepted checkpoint, including up to 1 GiB of read/compare overlap or 64 MiB of already persisted zero-write overlap. Unproved in-flight bytes never count; overlap is not counted twice. Explicit Skip/Quit, unsafe changes, unresolved workers and mixed media/path errors cannot silently resume.
- **Targeted diagnosis:** when an attributable command or fresh native error log identifies a logical window, DiskTest prioritizes bounded repeated reads or approved deterministic zero-write retests. Successful retests retain the original evidence; new confirmed media faults are FAIL and prohibit more diagnostic writes. Unexplained path/media ambiguity stays HOLD rather than becoming an unjustified PASS.
- **Geometry:** ordinary supported Linux block paths can use positive logical sector sizes divisible by 512. The actual endpoint, alignment, transfer buffer, protection configuration and each backend must still be supported. Specialized disks retain their preservation restrictions.
- **Results:** PASS means the required technical procedure completed; FAIL means demonstrated device fault; HOLD names the evidence still preventing PASS or FAIL; STOP names a protected, incompatible or unsafe route and its next action. A STOP may include complete permitted local read evidence. Temperature measurements alone do not fail or pause a procedure when its temperature guard is off.
- **Workshop guidance:** updated README, recovery, settings, support and parallel-qualification instructions. Saved settings still require fresh approval and do not inherit coverage after the process ends.

## Download and verify

Choose one distribution from Assets: `DiskTest-0.9.0-rc.7.pyz` (portable Python archive), `DiskTest-0.9.0-rc.7-python.zip` (complete source and managed installer), or the wheel and Python source archive. Download `SHA256SUMS` and check the exact chosen asset in the same folder before running or installing it. For example:

```sh
sha256sum --ignore-missing -c SHA256SUMS
python3 -I -S DiskTest-0.9.0-rc.7.pyz --simulate sata-hdd --interactive --no-log
```

The simulation accesses no real drive. For an actual workshop installation, use the [installation guide](https://github.com/Julesc013/disktest/blob/v0.9.0-rc.7/docs/INSTALLATION.md) and the [workshop procedure](https://github.com/Julesc013/disktest/blob/v0.9.0-rc.7/docs/WORKSHOP_PROCEDURE.md). Every destructive procedure requires the correct physical disk, work order, reviewed plan and explicit authorization.

## Eight-drive field evaluation

Use separate sessions, independently reviewed drive identities and unique Debug logs on separate host storage. Supervise the first real-drive start, confirm the procedure and controls, then add the independently approved targets. Record each result, actual durations, any repeated errors, and the logs. Do not treat a synthetic or disposable-file concurrency check as hardware concurrency qualification.

The earlier RC7 synthetic comparison against RC4 measured a restricted-OEM timing increase of 0.221 seconds (+33.8%). This is an application-overhead finding, not a physical I/O measurement. An explicitly scoped RC7-only timing exception may be recorded in the validation attachment; original measured failures are retained and all functional, native, target-safety and package checks remain required. See the [performance scope](https://github.com/Julesc013/disktest/blob/v0.9.0-rc.7/docs/0.9.0/rc7/PERFORMANCE-SCOPE.md).

Published `VALIDATION.json` binds the exact delivered source and the actual software qualification receipts. The [stable acceptance protocol](https://github.com/Julesc013/disktest/blob/v0.9.0-rc.7/docs/0.9.0/STABLE-ACCEPTANCE.md) sets out the remaining physical, operator, company and design checks. RC5 and RC6 remain available at their original tags and assets.
