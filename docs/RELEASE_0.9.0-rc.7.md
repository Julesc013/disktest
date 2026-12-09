This prerelease improves DiskTest's ability to complete an ordinary drive qualification after recoverable interruptions, diagnose affected logical ranges and communicate what the workshop should do next. It is intended for controlled field testing before 0.9 stable. Physical, operator and intended-system qualification remain separate from software verification.

## What changed

- **Adaptive continuation:** larger full-device operations use exact aligned checkpoints. A pure settled interruption can replay the unproved range from the last accepted checkpoint, including up to 1 GiB of read/compare overlap or 64 MiB of already persisted zero-write overlap. Unproved in-flight bytes never count; overlap is not counted twice. Explicit Skip/Quit, unsafe changes, unresolved workers and mixed media/path errors cannot silently resume.
- **Targeted diagnosis:** when an attributable command or fresh native error log identifies a logical window, DiskTest prioritizes bounded repeated reads or approved deterministic zero-write retests. Successful retests retain the original evidence; new confirmed media faults are FAIL and prohibit more diagnostic writes. Unexplained path/media ambiguity stays HOLD rather than becoming an unjustified PASS.
- **Geometry:** ordinary supported Linux block paths can use positive logical sector sizes divisible by 512. The actual endpoint, alignment, transfer buffer, protection configuration and each backend must still be supported. Specialized disks retain their preservation restrictions.
- **Results:** PASS means the required technical procedure completed; FAIL means demonstrated device fault; HOLD names the evidence still preventing PASS or FAIL; STOP names a protected, incompatible or unsafe route and its next action. A STOP may include complete permitted local read evidence. Temperature measurements alone do not fail or pause a procedure when its temperature guard is off.
- **Workshop guidance:** updated README, recovery, settings, support and parallel-qualification instructions. Saved settings still require fresh approval and do not inherit coverage after the process ends.

## Download and verify

Choose one distribution from Assets: `DiskTest-0.9.0-rc.7.pyz` (portable Python archive), `DiskTest-0.9.0-rc.7-python.zip` (complete source and managed installer), or the Python wheel and source distribution. Download `SHA256SUMS` and check the exact chosen asset in the same folder before running or installing it. For example:

```sh
sha256sum --ignore-missing -c SHA256SUMS
python3 -I -S DiskTest-0.9.0-rc.7.pyz --simulate sata-hdd --interactive --no-log
```

The simulation accesses no real drive. For an actual workshop installation, use the [installation guide](https://github.com/Julesc013/disktest/blob/v0.9.0-rc.7/docs/INSTALLATION.md) and the [workshop procedure](https://github.com/Julesc013/disktest/blob/v0.9.0-rc.7/docs/WORKSHOP_PROCEDURE.md). Every destructive procedure requires the correct physical disk, work order, reviewed plan and explicit authorization.

## Eight-drive field evaluation

Use separate sessions, independently reviewed drive identities and unique Debug logs on separate host storage. Supervise the first real-drive start, confirm the procedure and controls, then add the independently approved targets. Record each result, actual durations, any repeated errors, and the logs. Do not treat a synthetic or disposable-file concurrency check as hardware concurrency qualification.

Published `VALIDATION.json` binds the exact delivered source and the actual software qualification receipts. The [stable acceptance protocol](https://github.com/Julesc013/disktest/blob/v0.9.0-rc.7/docs/0.9.0/STABLE-ACCEPTANCE.md) sets out the remaining physical, operator, company and design checks. RC5 and RC6 remain available at their original tags and assets.
