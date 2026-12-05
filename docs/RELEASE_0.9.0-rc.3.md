# DiskTest 0.9.0 RC 3

5 December 2026 · Linux release candidate · tag `v0.9.0-rc.3`

RC 3 changes the first decision in a workshop run. Choose an activity log before choosing a drive. A single journal records rejected selections and new targets. Each successful change of drive gets fresh identity, ownership checks, settings review and Start approval.

## Try the candidate

Extract the entire source ZIP and run these commands from the extracted directory. They use synthetic hardware or host inventory.

```sh
python3 -I -S disktest.py inspect --simulate sata-ssd --yes --no-log
python3 -I -S disktest.py plan --simulate sata-hdd --no-log
python3 -I -S disktest.py catalog steps
python3 -I -S disktest.py --doctor-json
```

The portable archive runs without extraction as `python3 -I -S DiskTest-0.9.0-rc.3.pyz --version`. The managed installer previews changes by default. A wheel supports an ordinary user's virtual environment. For privileged procedures use a trusted administrator-owned interpreter and installation. [Installation](INSTALLATION.md)

## Operator changes

| Choice | RC 3 behavior |
| --- | --- |
| Display | Concise, normal, verbose or debug. Normal remains the default for a workshop terminal. Debug stdout is JSONL. Interactive debug requires redirected stdout and an explicit `--control-terminal`. |
| Activity log | None, concise, normal, verbose or debug. Operational defaults to debug in 0.9. Helpers and simulations default to none. An explicit choice overrides the release default. The planned 1.0 default is verbose. |
| What a log retains | Concise and normal are summaries. Verbose and debug retain complete application events for their active segment. Native stdout/stderr carry per-stream offsets, byte counts, digests and completion status. JSONL chunks use base64. |
| Destination and access | New private files use the verified operator's state directory. Verified sudo uses that account's home. Direct root uses `/var/log/disktest`. Existing paths are preserved. An unknown/shared backing store holds target admission. Temporary storage is identified. |
| Drive changes and interruption | The journal survives a settled selection retry. A new target drops the previous target's approvals. Explicitly changing evidence level closes one segment and identifies the next capture boundary. Saved settings start a newly reviewed procedure. |
| Current use and layout | Recognized partitions and signatures describe structure. Active use, unknown topology and observed root/boot mounts are reported separately. A blank selection starts with no disk selected. |
| Commands | Wizard, inspect, plan, run, doctor and catalog use one core. Inspect performs bounded observations. Plan returns before execution. Run retains the normal target, work-order and effect checks. |

Saved preferences use schema 2. Older enable/detail combinations are migrated only when their meaning is established. Ambiguous operational choices need a new explicit selection. Old logs are retained in their original format. Qualification report export remains a separate explicit choice.

## Engineering changes

Operation-specific settings are detached, immutable snapshots. Recovery records an owned dispatch and settlement for each attempt. The execution finalizer preserves completed evidence when cleanup, projection or synchronization fails. Incremental fio parsing handles split and concatenated replies. Provenance covers the launcher and all authored runtime modules. The release workflow independently rebuilds the source ZIP, pyz, sdist and wheel and verifies the public bytes.

The supplementary [resource measurements](0.9.0/rc3/receipts/rc3-resource-checks.json) cover a full-size synthetic fio reply, interrupted worker settlement, growing complete journals and repeatable archives with up to 10,000 fixture files. The measured system and runtime hashes are in the receipt.

## Read the qualification evidence

`VALIDATION.json` identifies the exact commit, interpreters, suite outcomes, synthetic CLI cases, native regular-file checks and paired performance samples. The named Linux userspace receipts identify the actual images and tested entry points. `DELIVERY_MANIFEST.json` identifies all four delivery formats. `SHA256SUMS` covers those files and both manifests. Verify the downloaded assets together with `sha256sum --check SHA256SUMS`.

The physical workshop and unassisted operator gates remain open. A container shares its host kernel. The SystemRescue userspace check exercises the extracted release filesystem. Boot behavior, SELinux enforcement, HBA firmware, power interruption, physical media and workshop acceptance require separate bench evidence. Stable remains 0.8.5. [Support matrix](SUPPORT_MATRIX.md) · [Terminal gallery](TERMINAL_GALLERY.md) · [RC 2](RELEASE_0.9.0-rc.2.md)
