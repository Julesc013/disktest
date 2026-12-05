# DiskTest 0.9.0 RC 4

6 December 2026 · Linux release candidate · tag `v0.9.0-rc.4`

RC4 completes the major runtime decomposition and repairs contract and delivery gaps left in RC3. It is the next software candidate, not a stable or physically qualified release. Exact-source release evidence takes precedence over any earlier preparation receipts.

## Try without a drive

Extract the complete source directory.

```sh
python3 -I -S disktest.py --version
python3 -I -S disktest.py inspect --simulate sata-ssd --yes --no-log
python3 -I -S disktest.py plan --simulate sata-hdd --no-log
python3 -I -S disktest.py doctor --json
python3 -I -S disktest.py catalog steps
```

The synthetic backend does not issue device I/O. The actual doctor inventories the host, not a target. For a portable file use `python3 -I -S DiskTest-0.9.0-rc.4.pyz --version`. The managed installer previews by default; its explicit user/system/custom/portable scopes share the core. A wheel serves ordinary users and an sdist can build offline. Elevated execution needs a trusted administrator-controlled interpreter and runtime. [Installation](INSTALLATION.md)

## Operator and compatibility contracts

| Choice | Behavior |
| --- | --- |
| Terminal detail | Concise, normal (default), verbose and debug. Concise preserves warnings and choices; normal adds bounded useful excerpts; verbose is complete human-readable events; debug is strict JSONL with reversible native chunks. Interactive debug needs redirected stdout and an explicit control terminal. |
| Activity log | One independent choice: none, concise, normal, verbose, debug. Operational 0.9 defaults to debug; planned 1.0 unset default is verbose. Simulation and target-free helpers are file-free unless explicitly requested. |
| Complete evidence | Verbose/debug retain complete application events for their recorded segment. Native bodies occur once with stream/chunk provenance and final digests; summary excerpts are independent filtered projections. A sink failure is a failure, not silent proof of synchronization. |
| Selection and use | No implicit device. Inventory and typed usage/layout observations support informed review. Ordinary partition/signature information is distinct from active/system use, unknown topology and hard preservation holds. Hard holds cannot be waived by a second Yes. |
| Settings and recovery | Reviewed 0.8.5 and RC1–RC4 settings producers have explicit readers. No stored data provides an old approval, coverage or active worker. Old logs remain authentic. |
| Request scope | Wizard, inspect, plan, run, doctor and catalog use one normalized request. Unsupported or irrelevant selected options are rejected before discovery rather than silently ignored. Former documented display spellings normalize once; canonical values are the only runtime display modes. |

## Engineering overhaul

The former 16,509-line engine is now a composition root with explicit module owners for discovery, policy, operation metadata, evidence, terminal display, journals and process custody. Typed finding and outcome records replace authority-relevant text inference. Owned completion/observation indexes and incremental stage coverage avoid repeated traversal and copying. CLI metadata and the synthetic catalog are separate from execution; simple help/version do not import the execution stack. The same runtime serves all delivered formats. [Architecture](ARCHITECTURE.md) · [Comprehensive RC4 assessment](0.9.0/rc4/REPORT-AND-PLAN.md) · [129-requirement map](0.9.0/REQUIREMENT-STATUS.md)

## Evidence and downloads

The release workflow must validate every method on actual Python 3.8, 3.12 and 3.15, the synthetic CLI corpus, native disposable-file controls, source-bound terminal captures, the RC3 paired performance gate, and named Debian, Ubuntu, Arch, Fedora, Rocky, Alpine and extracted SystemRescue userspaces. The expanded lanes exercise real target-free doctor journals and available native utilities on regular files, never physical devices. Actual interpreter versions, image identities, counts, available commands and outcomes are in the released `VALIDATION.json`.

The source ZIP, portable pyz, Python sdist and wheel are independently rebuilt. Check all six SHA-256-listed assets together using `sha256sum -c SHA256SUMS`; the delivery manifest identifies the four formats. Native deb/rpm and package repositories are conditional future deliveries, not untested assets. Adaptive LSBLK remains independent and byte-exact.

Named physical-drive/controller/firmware, booted rescue media and unassisted novice operation remain external G5 gates. Stable 0.9 and 1.0 have not been promoted. Containers do not establish actual vendor-kernel, SELinux, power interruption or hardware behavior. 0.9/1.0 are Linux-only; Windows, macOS and other Unix ports belong to the 2.0 investigation. [Support matrix](SUPPORT_MATRIX.md) · [Qualification status](0.9.0/QUALIFICATION-STATUS.md) · [Roadmap](ROADMAP.md) · [Terminal gallery](TERMINAL_GALLERY.md)
