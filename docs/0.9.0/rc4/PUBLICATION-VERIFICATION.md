# DiskTest 0.9.0 RC 4 — publication verification

Verified 6 December 2026 (AEDT). This postpublication record checks the public candidate and its attached evidence. It does not change the immutable RC 4 tag or release assets.

## Candidate identity

| Item | Verified value |
| --- | --- |
| Release | [`v0.9.0-rc.4`](https://github.com/Julesc013/disktest/releases/tag/v0.9.0-rc.4), prerelease |
| Candidate branch | `release/disktest-0.9.0-rc.4` |
| Source commit | `ab611498f3c0c3a3e660eca3ac373bc44a391170` |
| Git tree | `e12c6ea34178b0be5bbcc413da8ce5cbb8d5854d` |
| Runtime SHA-256 | `1a8ae2b941e90e6ee3c0a15bcc8c76fbebb3943c7328658fea3930b21c7b2d20` |
| Candidate workflow | [Run 47526863302](https://github.com/Julesc013/disktest/actions/runs/47526863302), completed successfully |
| Latest stable release | `v0.8.5`, source `bb5dda89f516231fb27edff3dd56f7c3e63a52c2` |

The checked-out `dev` source at verification time was the exact RC 4 commit. After publication, this report and the recovery/qualification summaries are documentation-only follow-up. The RC 4 tag and downloaded files remain unchanged. The candidate did not promote stable 0.9.0.

## Public asset verification

I downloaded all six files named by the release's `SHA256SUMS` and ran `sha256sum -c SHA256SUMS`; all six passed. The checksum file's own SHA-256 also matched the GitHub release asset metadata. The delivered format manifest identifies a source ZIP, portable `.pyz`, Python source distribution and wheel, all bound to the same source commit.

| Asset | Bytes | SHA-256 |
| --- | ---: | --- |
| `DiskTest-0.9.0-rc.4-python.zip` | 36,410,717 | `f1b81c0ad9d02bfd4f552b2bc833644a62cdb8ec3229be5018e27bb5a127fc55` |
| `DiskTest-0.9.0-rc.4.pyz` | 1,047,744 | `601fee59acdfcfdfa867cf636af36f814578087cb100d7d056952a21c6e08382` |
| `disktest-0.9.0rc4-py3-none-any.whl` | 1,074,608 | `6772dcefd168dab0ddc96ee7cb16aa0734e95b07e67136b60e35437d60be2e5c` |
| `disktest-0.9.0rc4.tar.gz` | 278,325 | `28abba68c802317eb21dc358ab270fb67e2f114fcf739016d06d69c93fdac9f0` |
| `VALIDATION.json` | 4,355,546 | `65d98785b47c6a696b5c8ddbf4cf3320c7372e2f9a5f77604135b4379448e82c` |
| `DELIVERY_MANIFEST.json` | 6,366 | `9a1b03584ec50dce767cf8aea6cee2f6e7d96f9e002e2fab377af013a47f8660` |

The attached validation file's hash matches both the public checksum list and GitHub's asset digest. The downloaded portable file and the checked-out source each ran with `python3 -I -S ... --version` and printed `disktest 0.9.0-rc.4`.

The source ZIP contained 888 members. Before extraction, I checked for absolute paths, parent-directory traversal and symlink entries; none were present. The repository's synthetic-only extracted-package verifier then passed 4,829 checks on CPython 3.12.16. Its runtime hash matched the public validation record. This local count omits the supplied-suite-receipt binding checks in the release's 4,833-check per-interpreter package receipts; these are distinct runs and are reported separately.

## Exact-source software evidence

The hash-checked public `VALIDATION.json` binds all of the following to RC 4 commit `ab611498f3c0c3a3e660eca3ac373bc44a391170`:

- **CPython 3.8.18, 3.12.16 and 3.15.2:** 1,871 test methods per interpreter; zero failures, errors or skips; unchanged test, fixture and runtime inputs.
- **CLI:** all 43 synthetic-hardware scenarios passed on each interpreter.
- **Package:** 4,833 checks per interpreter; 887 manifested payload files verified.
- **Native regular-file controls:** 61 checks and 68 command executions passed; no prerequisite was unavailable. These used disposable ordinary files, not drives.
- **Linux userspaces:** Debian 13, Ubuntu 24.04, Arch, Fedora 44, Rocky Linux 9, Alpine 3.23, and the extracted SystemRescue 13.03 userspace passed their named checks. These ran under the CI runner kernel; the SystemRescue ISO was not booted.
- **Paired performance gate:** passed against RC 3 under the recorded synthetic workload. No physical-disk throughput was measured.

I also ran the complete suite locally against this exact checkout: 1,871 methods, zero failures/errors, 13 skips, and unchanged source/test/fixture inputs. All 13 skips were native fio-dependent controls because fio was unavailable in this local environment. This local replay is a partial independent reproduction; the exact-source published matrix above supplies the no-skip runs.

The local extracted-source checks above apply to the public RC4 archive. They do not cover the separate development correction below.

## Postpublication command lifecycle correction on `dev`

A focused review found a real duplication in the published RC4 runtime: each `command.start`/`command.terminal` event was already projected, then a second prompt/status message was emitted. The verbose screen and verbose/debug logs could therefore repeat command invocation and completion details; normal logs also repeated completion status. This conflicted with the requested one-copy presentation contract.

The correction was committed locally as `9e76123740c31b073ab707c156e7e2000402b1c5`, then mirrored to GitHub `dev` as `6e165a40fce00bacbceb692f8640660899826933` with identical source tree `645cb687113b05928d6e371f8e4c9e64d5673303`. Each lifecycle event now owns its human-readable projection, while debug retains the exact `argv` and status in one JSON record. The simulation path follows the same projection and keeps its synthetic label. Raw stdout/stderr remains the exact byte stream once; normal and concise views retain their independent summaries. RC4's immutable tag and files are unchanged.

The exact development source passed **1,874 methods with zero failures/errors and 13 skips** on CPython 3.12.16. The suite confirmed that source, tests and fixtures remained unchanged during execution. All 13 skips were fio-dependent controls because fio was unavailable locally. The source-tree hash is `f2b8f2b749fc37b0b39f7a64aaf60661df042263eed5e18dbf6be0aac6130ff8`; the complete machine-readable result is retained in [`dev-command-lifecycle-followup.json`](../receipts/dev-command-lifecycle-followup.json) (SHA-256 `176fe73f0f262fdcad60ebfc97392e640fa95c7a222d9ef5d9287f0220a5d203`). The 13 command/event contract tests, 16 subprocess/PTY evidence tests and 13 terminal display tests also passed. These are source-level tests, not the Python 3.8/3.12/3.15 candidate matrix or hardware qualification.

This follow-up changes runtime modules while the public launcher file remains unchanged. Do not treat RC4's launcher hash or receipts as validation of this development tree. Before a new candidate, assign a new immutable version, build all four formats from this exact source, bind the module-tree hashes, regenerate and inspect the synthetic terminal gallery, and repeat the exact-source Python/Linux/package matrix. The 0.9 stable release and G5 physical/operator qualification remain open.

## What RC 4 completes from the RC 3 plan

RC 4 implements the agreed 0.9 scope for the logging, source-architecture, target-review, customization and delivery changes. The outcome is a software candidate, not completion of every product or qualification goal.

| Requested area | RC 4 state |
| --- | --- |
| Code decomposition and ownership | The former 16,509-line engine was decomposed into explicit package owners; `engine.py` is now a 704-line composition root. The 47 package modules have no relative-import cycles. Tests target actual module owners. |
| Reuse, typed data and unsafe inference | Stable admission/result codes, explicit CLI request and settings definitions, indexed evidence, shared material-parameter projection and separate effect/completion checks replace the cited RC 3 inference and repeated-history work. Unknown hazards remain restrictive. |
| Logging and presentation | Four display levels and five independent log choices (`none`, `concise`, `normal`, `verbose`, `debug`) are implemented. Operational 0.9 defaults to debug; an unset 1.0 level resolves to verbose. Native bytes were represented once in RC4, but command invocation/completion projections were duplicated. The duplication is fixed on `dev` after publication; it is not in RC4 assets. |
| Drive selection and warnings | No device is selected by default. Layout/signature warnings are distinct from active, mounted, system-use and unresolved-topology holds. A second confirmation cannot waive a hard safety hold. |
| Python and delivery | Python 3.8+; source-folder launch, portable `.pyz`, managed user/system/custom/portable installation and Python packaging share the same isolated runtime/bootstrap. |
| Linux compatibility | Seven named Linux userspace lanes passed. This does not qualify every distro, kernel, security policy or rescue boot. |
| Customization | The package documents source ownership, explicit preferences/restrictive policy and a literal-argument exec-wrapper route. Modified source must produce its own validation evidence. |

## Residual code debt and deferred scope

The overhaul is substantial but not a claim that every module is small or every 1.0/2.0 idea shipped. `execution_flow.py` remains the largest module at about 1,920 lines; `command_runner.py`, `disk_health.py`, `terminal_ui.py` and `operator_review.py` also remain sizeable coordinators. `Config` still aggregates several roles even though operation views, persistence and approval projections are explicit. Complete journals and retained event history can grow with the operation; bounded parsers and incremental indexes reduce demonstrated repeated work but do not establish a universal constant-memory limit.

A static exact-AST-body scan covered 359 `disktest_core` functions with at least four statements and a 250-character AST representation; it found zero exact duplicate groups in that subset. This does not detect semantic clones or small repeated wrappers. Safety rules, command forms and authority stay code-owned; operation/settings/catalog definitions and restrictive policy data provide the supported variation without making arbitrary commands editable.

Broad exception handlers remain slightly higher than RC 3 (45 versus 43). The audited handlers cover worker settlement, cleanup/finalization, serialization and reporting. Some must retain custody across interrupts. Removing them to improve a count would weaken cleanup or evidence handling. Historical test/tool filenames, explicit old-input migration readers and the `/run/drivecheck` lease namespace remain for receipts or cross-version safety; they are not alternate runtime engines.

The following are outside the current candidate and require their own proof or version decision:

- Physical drives, controller/HBA/firmware combinations, booted rescue-media behavior, SELinux enforcement, and the unassisted workshop-user study (the G5 gates).
- Stable 0.9.0 promotion and a separately qualified 1.0 release. The verbose 1.0 log default exists as version policy; no 1.0 package has been released or qualified.
- Windows, macOS and BSD/other Unix ports, which the latest direction places in the 2.0 investigation.
- Native deb/rpm lifecycle packages and apt/dnf or PyPI repositories; the four verified source/portable/Python formats are the current deliverables.
- Native unusual-format readers, alternate discard mutation paths, complete PI/encryption qualification, global HBA scheduling and automatic crash-resume of interrupted writes.

## Next action

The published RC4 candidate passed its recorded release checks, but the postpublication audit found and corrected the duplicated command lifecycle presentation on `dev`. That development change needs its own new immutable prerelease and exact-source qualification before it can support 0.9 stable. Separately, G5 still requires the workshop's named expendable drives and controllers/firmware, physical outcomes, and unassisted operator tasks; booted rescue media and security-policy qualification also remain open. Do not retag or replace RC4 assets.
