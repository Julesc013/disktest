# RC5 delivery, Python and operating-system compatibility

**Current closeout — 8 December 2026:** See the [integrated RC5 review](RC5-CLOSEOUT-20261208.md)
and [retained exact evidence](receipts/qualification-7e0b6d4/README.md).
Integrated software, screen/requirement/delivery review is complete within
its declared scope. Current actions are reviewed register seal, exact
sealed-source validation and immutable candidate publication/verification.
The following earlier stage/status text retains historical source and
accepted design/qualification contracts; its earlier open software items
are superseded by the current [completion register](completion-register.csv).
Stable hardware/operator/company/design acceptance remains external.

---

**Current status, 7 December 2026 AEDT:** the assessment sections below retain their original RC4/intake identities. Current development has the [source-bound 8f0cf6d evidence](receipts/qualification-8f0cf6d/README.md): eight stable Python series plus preview, twelve named Linux userspaces, four-format reproduction and scoped actual user lifecycle. Read-only installer status is now implemented and focused-tested. Common Adaptive/custom custody, complete system/lifecycle scope and final-source requalification remain open. Follow [COMPLETION-PLAN.md](COMPLETION-PLAN.md) and [TEST-PLAN.md](TEST-PLAN.md); neither a design row nor a container pass is a physical/booted support claim.

## 1. How the product is authored and built today

DiskTest is Python source, not a self-contained native compiled binary. Its runtime uses the standard library and invokes installed platform utilities. The program does not embed a Python interpreter or ship every native storage utility. `disktest_core/version.py` carries one semantic version literal; `disktest.py` is the source and zipapp entry; `bootstrap.py` owns normal dispatch; the core modules are ordinary authored Python (the audited current runtime binding covers 50 files including the launcher). The managed installer, test corpus, rendered gallery, docs, build/publish scripts and independently frozen companion have separate ownership. Runtime import need not depend on them.

| Source/build owner | Actual production behavior |
| --- | --- |
| `tools/source_metadata.py` | Literal version/scenario and complete authored runtime-member hash map; earlier monolithic historical sources handled explicitly |
| `tools/build_release.py` | Reads tracked immutable Git blobs of a clean committed tree; explicit public path/member allowlist, modes, version/source provenance and checksums; produces the complete source ZIP |
| `tools/build_formats.py` | Builds that ZIP, stages exact committed runtime/README/backend and generated _build.json provenance, creates all four formats and DELIVERY_MANIFEST.json / SHA256SUMS |
| `disktest_build.py` + `pyproject.toml` | Dependency-free PEP 517 backend, PEP 440 version, wheel RECORD and deterministic ZIP/tar/gzip metadata; no compile requirement; Linux metadata |
| `install.py` + `tools/disktest_launcher.py` | Versioned managed prefixes, staged files and separate product manifests; activation, conflict checks, recover/rollback/uninstall; optional advisory inventory launcher |
| `tools/verify_release08.py`, `assemble_validation.py`, `publish_release.py` | Source-bound test/CLI/native/Linux/package/capture verification, independent archive rebuild and candidate/stable product publication |

Current RC4 [release assets](https://github.com/Julesc013/disktest/releases/tag/v0.9.0-rc.4):

| Format | RC4 bytes | Payload / intended use |
| --- | ---: | --- |
| DiskTest-0.9.0-rc.4-python.zip | 36,410,717 | Complete authored source, installer, guides, tests, developer tools, screenshot corpus; extract the whole folder. |
| DiskTest-0.9.0-rc.4.pyz | 1,047,744 | Single portable zipapp: `__main__.py` plus core modules/provenance. Run with Python; no install or adjacent modules. |
| disktest-0.9.0rc4-py3-none-any.whl | 1,074,608 | Pure Python wheel with module package and installed command; current command intentionally expects a user virtual environment's bin/python and rejects root. Its tag is not an OS compatibility certification. |
| disktest-0.9.0rc4.tar.gz | 278,325 | Minimal PEP 517 sdist with package, launch source, build backend and README; rebuild a wheel offline with a suitable frontend. |
| DELIVERY_MANIFEST.json | 6,366 | Exact four file hashes, source/tree and per-member identities |
| VALIDATION.json | 4,355,546 | Exact candidate's recorded qualification evidence |
| SHA256SUMS | 550 | Checksums of the delivered files, including validation attachment |

The source archive is intentionally larger because it includes maintained docs/tests and gallery; the independent Adaptive LSBLK archive is **not** embedded. Neither archive converts another operating system's raw-disk interfaces into Linux. Use published release receipts, not the launcher alone, to identify exact source.

For an ordinary clean Git checkout, the command that builds **all four** formats is:

~~~sh
python3 -B tools/build_formats.py --output-dir dist
~~~

`tools/build_release.py` alone builds the source ZIP. An edited checkout is not an exact release; commit and validate it, then build. The source distribution can build a wheel without Git, but its declared source provenance applies only to the unmodified archived authored bytes. A modified or locally rebuilt tree needs its own provenance and evidence; never claim the original release's validation for it.

## 2. What routes are currently supported and what is tested

| Delivery / invocation | Intended current route | RC4 evidence and remaining boundary |
| --- | --- | --- |
| Git clone / extracted source folder, direct | `python3 -I -S disktest.py ...`; source edits for custom development | Actual three-interpreter suite and seven named Linux userspaces; ordinary unprivileged source is editable, elevation requires trusted owned interpreter/source and initial isolation |
| Source script convenience | Direct script under a suitable ordinary interpreter; optional user alias/wrapper preserving argv/status | Explicit trusted Python command is canonical; wrapper controls passed. Root must use the administrator-owned isolated route. |
| Portable .pyz | `python3 -I -S DiskTest-VERSION.pyz ...` | Seven named userspace lanes, actual downloaded artifact verification; Python/native utilities still required |
| Managed user install | Preview then apply, default `~/.local`, command in bin | Scope/lifecycle fixtures and actual ordinary-account intake; system duties require separate trusted system installation |
| Managed system install | Explicit administrator-owned source and interpreter; preview then apply, default `/usr/local` | Ownership/trust/installer fixture tests and managed container executions; **not** a real administrator-managed workshop installation, upgrade or SELinux qualification |
| Managed custom prefix / portable directory | Explicit prefix (portable can move within host if interpreter present) | Actual prefix and relocation tests, literal arguments including spaces/Unicode; shell activations use selected paths and may need reactivation after move |
| Bash/Zsh integration | Optional per-product selected startup file; preserve unmanaged hooks and companion config | Existing shell tests and installed argv/exit controls; not every shell/terminal/OS combination |
| Wheel in user venv | pip install local wheel offline | Actual wheel fixture lifecycle on release interpreters and actual published RC3/RC4 lifecycle below; no root or global/--user compatibility claim |
| sdist | Build/install local wheel with offline PEP 517 frontend | Reproducible format checks and actual rebuild below; no claim every distro supplies a suitable frontend |
| deb/rpm, apt/dnf repository, PyPI, self-contained native binary | Not shipped | Optional future formats only with lifecycle proof; no fake package or repository support |

New evidence in this intake: I retrieved the exact published RC3 source ZIP/wheel and RC4 source ZIP/pyz/wheel/sdist, and verified all six hashes against the release records. [audit_delivery.py](audit_delivery.py) then completed **78 checks** successfully on Debian 13, CPython 3.12.16, ordinary account, disposable prefixes and a disposable venv. It ran:

- Actual RC4 extracted source and pyz version and synthetic inspection.
- Actual managed RC3 custom-prefix install, RC4 upgrade, idempotent repeat, rollback preview and apply restoring RC3, re-upgrade, uninstall preview/apply; unrelated operator record retained.
- Actual default user scope inside a disposable home; portable install moved to a path with spaces and Unicode, inspected and uninstalled.
- Actual published wheel RC3 install, RC4 upgrade, exact RC3 downgrade and uninstall; unrelated file retained. Offline build of actual RC4 sdist produced a **byte-identical published RC4 wheel**; installed, inspected and uninstalled it.

[Complete intake delivery receipt](receipts/actual-delivery.json). No real target operation or actual workshop system-root install was performed. Each check combines process and predicate counts; it is not 78 independent hardware tests. This audit supplements (does not replace) the immutable published qualification for RC4. It is not validation of the changed dev runtime.

## 3. Proposed RC5 installation and discovery experience

The user chooses **try without installing**, **portable one-file**, **install user**, **install system for workshop**, or **development/Python packaging**. A novice does not need to understand Python archives, aliases or shell config to choose. Put one short version-neutral start guide first; exact current release asset links and hashes live on its release page. A professional can choose any documented route and inspect its identity and limitations.

Keep the common bootstrap and normalized request across source/pyz/wheel/managed entries. The launcher should forward literal arguments and preserve status and stdout contracts; the common app owns advisory listing and recording. Optional shell activation forwards to the same route and is never necessary to use the executable. No auto sudo, setup, install or updates at ordinary startup. For root, use administrator-controlled source/pyz/interpreter and initial `-I -S` or a trusted managed wrapper; do not run a user alias or site startup as root. The wheel's unprivileged environment is a valid intentionally limited route. PEP 668 explains why distro-managed base Python environments can prohibit pip writes; do not instruct users to bypass that ownership boundary. Prefer venv or the managed installer.

### Required lifecycle/discovery acceptance

- Implemented in development with focused regressions: a target-free **managed installer status** view. Current status observes recorded paths and actual hashes/modes without launching programs; it does not prove the interpreter runs or establish provider custody. Full lifecycle acceptance still needs the following declared scope: selected prefix/scope, active and retained version directories, actual interpreter path/version, manifest/member validation, managed/external provider, current shell entry and conflict status, active/interrupted transaction and the correct next operation. It must not “repair” on status. Human and optional structured views from one model.
- Partially implemented in development: a common **application config show/validate** view; explicit template and full provider/dependency discovery remain open. Required scope: actual route and source/version identity (including build manifest where supplied), effective preferences and origins, policy identity, inventory choice/budget/provider, output/log scopes and location, platform capabilities and missing dependencies. No target selected. Explicit preference-template creation; existing choices migrate with review, installer-owned config not a second independent default.
- Clear update route: download exact reviewed release + checksums, preview same prefix and prior active identity, stage and validate complete new product, activate only on valid state, display transaction and rollback instructions. “Upgrade” can be a helpful named alias for the existing install/update transaction, not a second implementation.
- Rollback can use the recorded transaction ID; optionally expose a reviewed “previous version” choice resolving exactly one valid manifest/transaction. No silent downgrade, automatic deletion of older versions, or restoring authority; conflict retains altered files and recovery receipt.
- Uninstall preview, then explicit apply for the selected product. Preserve logs, operator preferences, unrelated files, external companion, and unmanaged shell state. Retained version/cache/backup cleanup must be a separate reviewable owned-data operation with exact retention policy; no blanket directory deletion.
- Install/user PATH discovery: show exact command and interpreter, how to use the full path when PATH lacks it, optional Bash/Zsh hooks, trust/current-shell conflict explanation, no assumption that a sudo command inherits an alias. Version/doctor returns correct source identity when multiple copies are present. Portable relocation must surface missing original interpreter/absolute hook paths and repair by explicit reinstall.
- Developer customization: documented source ownership and stable public inputs; restricted data-only JSON policy/preferences, literal exec wrappers and supported backend changes in authored code. Record custom build provenance, do not silently label edited bytes as a stock release. Offline docs/examples/tests retained or linked immutably.

### Package lifecycle coverage to require

Use actual **published RC4** artifacts as upgrade inputs and newly frozen RC5 assets as outputs. Avoid tests that only change a version string in an artificial source; retain the fast fixtures as independent controls but qualify the real product too.

| Matrix dimension | Required checks in its applicable environment |
| --- | --- |
| Every core delivery (source, extracted ZIP, pyz, managed, wheel, sdist-derived wheel) | version/identity, help/doctor/catalog/config, all selected operational verbs on synthetic backend, default logging and machine/ordinary output, argv and exit, relocated cwd, spaces/Unicode, missing/corrupt/incomplete modules and wrong interpreter |
| Managed scope (user, administrator system, custom, portable) | preview no changes; apply; repeat idempotence; RC4→RC5; interrupted staged transaction/recover; rollback preview/apply; uninstall preview/apply; local conflicting edit preserved; version status, unrelated files/logs, companion independence |
| Noninstalled use | no install/state surprises on pure helpers, run anywhere with full source path or pyz; safe isolated elevated entry; no startup script dependency |
| Shells/terminal | no shell integration, Bash, Zsh, both; selected startup paths incl ZDOTDIR, PATH collisions, external alias, reload, current invocation and relocation behavior |
| Wheel/PEP 517 | actual local frontend and venv on each supported interpreter; build from sdist, offline install/upgrade/downgrade/uninstall, byte-identical build in supported environments where reproducibility contract applies; pip errors/missing venv clear |
| Ownership/storage | root/non-root, trusted/untrusted prefix, read-only storage, symlinks/conflicting managed or external file, missing tools and nonwritable home, interrupted transaction, selected logs on independent storage |
| Independent renderer | use without installed companion; recognized separate version; configured external/unmodified companion; explicitly install both; update/rollback/uninstall either without affecting other; exact original ZIP/30 members preserved |
| Release integrity | artifact hashes, exact source+manifest/metadata and archive contents; build independently twice; public download and actual extracted format tests; no unreviewed tracked artifacts or private files |

Do the core feature/format/lifecycle matrix on reference Debian and each required distro's own Python as appropriate; test every Python minor on a pinned reference environment. Use a declared coverage matrix for supported combinations and targeted pairwise interactions, not a misleading claim that the entire Cartesian product of every OS, kernel, tool, interpreter and device has passed. Conditional optional package managers (.deb, .rpm) can be tried in RC5 using the same immutable runtime and native ownership lifecycle if they prove install/upgrade/downgrade/uninstall/conflict handling/dependencies. Publish only if those gates pass; GitHub downloads remain sufficient for 0.9/1.0. No automatic repository installation or a second installer that copies files behind the transaction system.

## 4. Python support, exact current evidence and RC5 plan

RC4's full gate is **three** interpreters. Additional actual distro smoke lanes use CPython 3.9/3.13/3.14; do not convert this into full-suite coverage. The local exploratory CPython 3.13.5 suite during intake ran 1,874 methods, 1 error due absent ensurepip, 13 fio-dependent skips, and zero assertion failures. `python3.13 -m ensurepip --version` directly confirms the missing module. A package-front-end prerequisite is part of the test environment, not something to hide with a skip.

Release snapshot below is grounded in Python's [release list](https://www.python.org/downloads/source/), [lifecycle table](https://devguide.python.org/versions/) and [3.16 schedule](https://peps.python.org/pep-0826/) on 6 December 2026. Refresh and pin exact versions/hashes at candidate execution rather than promising a future prerelease date.

| Series | Last/current upstream release to pin as of audit | RC4 evidence | RC5 required actual lane |
| --- | --- | --- | --- |
| 3.8 | 3.8.20 (upstream EOL Oct 2024) | Full 3.8.18; earlier local 3.8.20 preparation | Actual oldest-supported floor smoke (3.8.0 if claim remains >=3.8), full 3.8.20, historical 3.8.18 compatibility spot |
| 3.9 | 3.9.25 (EOL Oct 2025) | Rocky 9 userspace 3.9.25 smoke/native file | Full 3.9.25 |
| 3.10 | 3.10.22 (EOL Oct 2026) | No named RC4 lane | Full 3.10.22 |
| 3.11 | 3.11.18 | No named RC4 lane | Full 3.11.18 |
| 3.12 | 3.12.16 | Full; Ubuntu/Alpine userspaces | Full 3.12.16 |
| 3.13 | 3.13.18 | Debian 13 3.13.5 smoke/native file; local exploratory suite red due prerequisite | Full 3.13.18 and Debian default actual interpreter |
| 3.14 | 3.14.10 | Arch/Fedora 3.14.10 and SystemRescue 3.14.9 userspace | Full 3.14.10 |
| 3.15 | 3.15.2 | Full | Full 3.15.2 |
| 3.16 preview | [3.16.0a2](https://www.python.org/downloads/release/python-3160a2/) (10 Nov 2026; a3 scheduled 15 Dec, not released at intake) | Not tested | Actual latest available named alpha/beta/RC full software/packaging attempt, experimental label; fix project-controlled failures |

This means eight stable minor-series regressions plus one changing preview lane, not every patch release ever shipped. Keep 3.8 compatibility in a maintained, small explicit adapter boundary; use maintained Python for permanent production. Vendor extended servicing/backports are separate facts. The grammar scan alone is not compatibility. Record exact interpreter, implementation, binary/source hash, ABI/architecture, build configuration, pip/venv/ensurepip/native prerequisite versions and evidence status. Old source-only releases may need reproducible build from verified upstream source in an isolated cached environment instead of assuming a hosted actions/setup-python binary exists. Use verified official archives and declared build deps; no silent replacement by newer Python. Test 3.8 syntax and standard-library compatibility; avoid raising the floor for syntactic convenience. Conventional CPython is the supported target; free-threaded builds/alternate interpreters are experimental separate lanes until fork/subprocess/control contracts are proven.

All stable series must pass full required suite, CLI scenarios, package verification and relevant installs with zero unexplained failures/skips. A missing interpreter/tool/prerequisite is **not_run/unavailable** and an unresolved required gate, not “passed.” Preview lane must be attempted on exact current available release; the executable aggregator currently requires a passing preview (3.16.0a2 passed at the recorded baseline). A genuine upstream experimental break must be recorded with issue/evidence; any exception requires an explicitly reviewed policy/schema/code change and tests, not a prose waiver or invented compatibility. Any project-controlled bug impacting declared stable series blocks candidate.

## 5. Current operating-system evidence

The public RC4 receipt identifies exact pinned image/ISO digests, x86-64 architecture and host kernel per lane (Azure/AWS CI runner 7.0 builds). Each userspace passed the tested source, pyz and managed simulation/installation plus target-free doctor/journal and selected ordinary-file controls. These are not full kernel, distribution package-manager or real-drive tests.

| Named RC4 lane | Actual interpreter | Observed scope/result |
| --- | --- | --- |
| Debian 13 slim | 3.13.5 | Passed; fio 3.39 regular-file checks |
| Ubuntu 24.04 | 3.12.3 | Passed; fio 3.36 |
| Arch rolling base | 3.14.10 | Passed; fio 3.43 |
| Fedora 44 | 3.14.10 | Passed; fio 3.40 |
| Rocky Linux 9 | 3.9.25 | Passed; fio 3.35; RHEL-family, not RHEL itself |
| Alpine 3.23 | 3.12.16 | Passed; fio 3.41 |
| SystemRescue 13.03 | 3.14.9 | Extracted ISO rootfs passed available checks; fio explicitly unavailable, ISO not booted |

See [intake receipt](receipts/INTAKE.json) or the full public release receipt for digests. There have been **no named physical DiskTest workshop controller results, no actual BSD/macOS/Windows tests and no booted SystemRescue** in the recorded RC4 programme. An ordinary Linux container shares its runner kernel and cannot qualify the vendor kernel/HBA/firmware stack.

## 6. Proposed expanded named Linux matrix

Support detected tool capabilities and actual observed OS behavior rather than scattering distribution-name conditions through the operation engine. Distinguish full procedures within qualified Linux device classes, target-free/ordinary-file software qualification, and unavailable/experimental routes. Establish required tools per operation, feature/flag/JSON schema and supported fallback. Diagnose exact missing dependency and affected operation; never install utilities automatically or quietly switch to a different effect.

| Tier / lane | Proposed coverage, with exact version/digest at freeze |
| --- | --- |
| Required reference: Debian 13 and Debian 12 | Maintain workshop reference; full software and format/lifecycle suite, native file/PTY/custody/log controls; boot named guest kernels (where available), actual workshop remains a separate gate |
| Required existing Linux userspaces: Ubuntu 24.04, Arch pinned rolling, Fedora 44 or selected maintained successor, Rocky 9, Alpine 3.23, SystemRescue named verified ISO rootfs | Repeat all existing coverage, expand actual artifact routes/negative utilities/installer and journal checks; record moving distribution image digests and Python/tool versions; never silently drop an old advertised lane |
| Required new enterprise lanes: official Red Hat UBI 8 (where Python 3.8+ can be provisioned), UBI 9, UBI 10; Rocky 10 | Test exact official image and supported package tool/features; missing redistributable tools identified explicitly. Red Hat describes UBI as a subset of RHEL content ([official RHEL 9 UBI documentation](https://docs.redhat.com/en/documentation/red_hat_enterprise_linux/9/html/building_running_and_managing_containers/assembly_types-of-container-images_building-running-and-managing-containers)); UBI or Rocky is **not an actual RHEL installation**. RHEL 8 default interpreter/availability must be detected rather than assume compatibility. |
| Required for advertised booted/rescue/security claims: Debian guests, Arch/Fedora guest, named actual RHEL 9/10 guest with normal SELinux enforcing policy, booted SystemRescue ISO | Use isolated VMs with disposable guest files/disks and no host block devices; record kernel, architecture, tool and policy/permission results, rescue volatile vs persistent journal and relocation/reboot. Availability of actual RHEL licensed/authorized images and guest runner is an external input. Until performed, say unavailable, not “RHEL certified” or booted rescue supported. |
| Minimum/rescue negative lanes | Missing lsblk/fio/smartctl/udev or minimal stock columns; BusyBox-style reduced utilities, read-only root, tmpfs log, no-controlling-terminal, absent custody support; prove honest degraded route or held effect, not forced install |
| Additional targeted Linux smoke candidates | Ubuntu 22.04/26.04, Debian 11 if available, AlmaLinux/Oracle Linux, openSUSE Leap/Tumbleweed, Mint, Void, Gentoo, Slackware, NixOS: prioritize actual accessible named images and tool diversity. No full support claim until appropriate suite evidence; avoid multiplying near-identical distro-specific code. |
| Architecture | x86-64 primary. Add actual aarch64 userland/guest where possible; verify native ABI/ioctl/custody features, not only pure Python. Other architectures explicitly unqualified until actual evidence. |

Tier is a release claim boundary, not a guess at whether a user can launch. Record pass/fail/blocked/unavailable at the case/route level. If a required lane is inaccessible, report its specific blocker and qualify an accurately limited prerelease rather than invent broad support. A maintainer must not claim a lane passed without its receipt; existing primary Linux required behaviors must remain green to promote stable.

## 7. macOS, BSD, Windows and other Unix

The earlier [Unix feasibility report](../rc3/followup/audits/UNIX-PLATFORM-FEASIBILITY.md) and [Windows design](../rc3/followup/audits/WINDOWS-FEASIBILITY.md) remain useful research. This plan updates scope: now attempt an inexpensive native **target-free** portability tier in RC5, while full storage qualification stays Linux through 1.0. Use actual host OS rather than faking sys.platform. Platform-specific work has its own gate and cannot weaken Linux safety.

| Platform | Useful RC5 target if actual test hosts available | Why full native procedures are separate |
| --- | --- | --- |
| FreeBSD x86-64 (one maintained named release first) | Actual help/version/catalog/config and simulator; target-free doctor/report read/write only with proven safe file/control adapters. Attempt native wheel/source/pyz user route. | FreeBSD uses GEOM providers/consumers, native device geometry/topology and distinct activity/lease/process mechanisms; Linux /sys, /proc fd binding, mount/holder and pidfd semantics cannot simply run there. |
| Intel macOS (explicit x86-64 version; ARM64 as separate lane if available) | Same target-free surface on a real macOS runner; feature-tested terminal and protected local file behavior | Apple's Disk Arbitration/IOKit supply native notifications and media identity; native command sets and HBA/SCSI/SMART support differ. Darwin smartmontools source explicitly lacks SCSI support in the reviewed path. macOS native persistence, handle/worker/custody and device geometry need their own proof. |
| Windows 10 x64; Windows 7 desirable legacy | Keep clear unsupported boundary and portable-core design; attempt safe target-free smoke on actual Windows only after Unix-specific imports removed and file/console behavior qualified. Native operation ports tracked for 2.0. | Windows device/volume handles, ACLs, process/job control, pipe/console semantics and native tools differ. Python 3.15 documentation supports Windows 10+ and directs Windows 7 users to Python 3.8; EOL interpreter remains an explicit legacy constraint. |
| OpenBSD/NetBSD/DragonFly, illumos/Solaris, other Unix | Optional pure-core import/help/simulator smoke with actual host; document unverified where absent; no generic “Unix support” badge | Separate topology/device/controller, process, security, raw I/O and persistence expectations. Shared POSIX syntax/library or availability of fio/smartctl is insufficient. |

Do not spend the RC5 budget creating partial destructive adapters or running store procedures on unsupported platforms. First split platform-neutral contracts and import-time dependencies, defend explicit unsupported operations, use actual interpreter/platform smoke with no target access, and record capability differences. Only graduate help/version, simulation, report or target-free host facts independently after their own checks. A later port must establish native inventory/exclusion and identity, pinned endpoint and owned actor lifetime, bounded safe operations, effect and persistence validation, log backing/trust, and named physical evidence before enabling real storage effects. Windows Subsystem for Linux, Wine and Linux VMs do not count as native Windows or macOS device qualification.

Primary references checked at intake (live upstream docs, no claims from their mere existence):

- [Python developer lifecycle](https://devguide.python.org/versions/), [source release list](https://www.python.org/downloads/source/), [PEP 826](https://peps.python.org/pep-0826/), [Python Windows supported versions](https://docs.python.org/3/using/windows.html#supported-windows-versions), [PEP 668](https://peps.python.org/pep-0668/).
- [Red Hat UBI 9 documentation](https://docs.redhat.com/en/documentation/red_hat_enterprise_linux/9/html/building_running_and_managing_containers/assembly_types-of-container-images_building-running-and-managing-containers), [RHEL 10 documentation](https://docs.redhat.com/en/documentation/red_hat_enterprise_linux/10/).
- [FreeBSD Handbook: GEOM](https://docs.freebsd.org/en/books/handbook/geom/), [Apple Disk Arbitration archived API guide](https://developer.apple.com/library/archive/documentation/DriversKernelHardware/Conceptual/DiskArbitrationProgGuide/Introduction/Introduction.html), [smartmontools Darwin implementation](https://www.smartmontools.org/static/doxygen/os__darwin_8cpp_source.html), [fio upstream documentation](https://fio.readthedocs.io/en/master/fio_doc.html). API guidance and upstream tool availability inform design, not device support certification.

## 8. Packaging and CI maintainability

Unify version, required platform/format/interpreter and validation definitions in a reviewed, nonexecutable release/lane catalog, plus source-member manifest owner. Today's GitHub workflows, candidate/stable downloads, assembly, publisher and profiler repeat lane arrays and baseline references. Use one candidate-selection matrix generator or a checked small catalog; the independent verifier must compare with the declared required set, reject missing/duplicate/wrong-source/failing/unavailable mandatory records and enforce a frozen schema. Do not allow a receipt or mutable CI input to redefine its own required cases. Keep actual setup prerequisites separate from runtime packaging. Typed data can describe native utility package suggestions per distro; command ABI/authority/preservation remains code.

Bind current screen and documentation to the exact runtime tree, not only launcher hash/version string. Separate routine dev checks from candidate frozen gallery/delivery checks so a legitimate source change can be reported as “runtime checks passed, release artifacts stale/pending” without dropping the required final check. Never turn gate failures into green solely by relabeling them. Candidate/stable publication reassembles and independently verifies exact frozen source, all the required receipts and asset hashes. Keep immutable prior releases and the independent companion routing. No release upload in this planning phase.

### RC5 source archive acquisition boundary — 7 December

The verified expanded source ZIP at `9235fe9` (including current actual
captures and retained evidence) exceeded the former general 64 MiB file-read
ceiling. Both exact builds reproduced and the extracted archive passed 8,930
checks, but the real managed upgrade correctly refused that source file.
Do not conflate extracted-tree verification with actual installer acquisition.

The corrected manager permits up to 96 MiB **only for an explicitly selected
DiskTest source ZIP** (local or exact-tag/hash acquisition). Ordinary file and
individual ZIP member limits remain 64 MiB, expanded members remain bounded to
128 MiB aggregate and at most 4,096 entries, and the companion/record guards,
unchanged-file descriptor validation and manifest/checksum checks stay intact.
The deterministic stored ZIP builder enforces all matching bounds before
publishing an undeliverable artifact. This increases the bounded source
acquisition memory budget, not a general file-read or automatic-download
permission. The corrected ordinary manager passed the actual 46-check
disposable lifecycle against that previously rejected ZIP; 73 affected
methods passed. See [the exact failure/correction receipt](receipts/source-archive-bound-20261207.json).
The route gallery now installs the actual delivered ZIP instead of relying
only on checkout-directory installation. Final corrected artifact and
administrator-owned guest qualification are still required.


### Expanded canonical gallery follow-up

The subsequent integrated rehearsal added actual journal, review, delivery,
selector and control cases. Its preliminary source tree had approximately
101 MiB of stored public payload before ZIP headers; the actual deterministic
builder rejected it at the former 96 MiB acquisition boundary. This was a
size-only rehearsal with mixed preliminary capture identities, not a release
qualification. Align **explicit DiskTest source archive acquisition** with the
existing 128 MiB aggregate expanded ceiling. Ordinary and per-member 64 MiB,
4,096-entry, independent expansion, ownership, checksum and unchanged-file
validation remain unchanged. A source archive near the aggregate ceiling may
still be rejected because the archive itself includes headers; both bounds
remain enforced. Rehearse actual full ZIP acquisition and final independent
package verification on the final integrated source.
