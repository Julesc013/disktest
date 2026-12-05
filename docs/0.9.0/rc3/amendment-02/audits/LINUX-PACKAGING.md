# RC3 amendment: Linux qualification, installation and portable packaging

**Reviewed:** 5 December 2026 AEDT. **Status:** source/documentation investigation
and proposed implementation contract. No installer, runtime, package or native
qualification changes were implemented by this audit.

**Baseline:** dev `0cefc93d0e34281c8881c023d78790d67ad118c3`; runtime remains
published RC2 at `78ca6ece36e40464babc7e9bd76958fb7a380866`, SHA-256
`13d0681c807627d29d5c6b451ff1ba04b4b43f02c069164e7301db27922b4feb`.

The latest owner direction supersedes the previous mandatory Windows 10 target
for RC3: **0.9 and 1.0 remain Linux-only; Windows, macOS and other Unix systems
move to the 2.0 planning horizon.** It also prefers Python 3.8 compatibility when
it is safe and straightforward, requests installed and portable entrypoints,
and enables logging by default. The earlier non-Linux investigations remain
research, not current release obligations.

## 1. Recommendation

Retain one Linux implementation with explicit tool/kernel capabilities. Qualify
Debian first, then named Arch, Fedora, RHEL-family and rescue environments. Keep
Python 3.8 as the provisional application floor because RC2 already has that
contract and actual interpreter receipts; measure any new compatibility burden
before proposing a higher floor. Recommend the host's maintained Python package
to users rather than asking them to install an old interpreter just because the
application can run on it.

Build an ordinary Python package with one bootstrap, CLI and domain core. Offer
a runnable source folder with a thin `disktest.py`, a portable `disktest.pyz`,
and an installed `disktest` command. Preserve the existing installer’s ownership,
preview, recovery and rollback work. Do not create a second installer or fork
the implementation for each artifact.

For RC3, prioritize the verified source release, portable `.pyz`, standard Python
package metadata/artifacts and existing installer migration. Make `.deb` and
`.rpm` conditional additional deliverables that must earn their own lifecycle
tests. No apt/dnf repository or PyPI publication is required to distribute GitHub
release downloads. More download formats are useful only if their behavior and
support are unambiguous.

The product goal is that every documented route either works within its stated
prerequisites or gives a clear, actionable refusal. “Every possible Linux image,
wrapper, filesystem and invocation just works” is not a testable universal
promise. Graceful unsupported-capability behavior is part of correct operation.

## 2. Existing code already provides much of the installer

| Current source fact | Consequence for RC3 |
| --- | --- |
| `install.py` defaults to `--scope user`; supports system, portable and custom prefixes; defaults to preview until `--apply`. [C1] | Preserve one explicit installation model and improve its guidance; a user-level default is not a new feature. |
| The installer creates executable `bin/disktest` and `bin/disktest-inventory` entries plus a versioned runtime/launcher/configuration directory. [C2] | Installed use already does not require an alias. Replace the payload format deliberately, not the whole installer. |
| Shell activation is separately selected; existing unmanaged aliases/functions retain precedence. [C3] | Keep shell integration optional and detect/explain command shadowing in setup guidance. Do not overwrite user definitions. |
| Prefix locking, a transaction journal, before/after hashes, individually atomic replacements and explicit recover/rollback exist. [C4] | Extend these to package files and manifests; do not claim the whole multi-file installation is one atomic transaction. |
| Managed wrappers invoke a fixed interpreter with `-I -S`. [C5] | New source, `.pyz` and wheel entrypoints must account for interpreter/import isolation rather than quietly dropping it. |
| Elevated launcher use requires administrator-owned configuration, runtime/interpreter paths and nonreplaceable ancestors. [C6] | A user install cannot be advertised as automatically safe to run through sudo. Preserve the trust boundary. |
| Launcher inventory has native fallback, re-entry protection and actual Linux supervision; the raw engine is a separate entry today. [C7] | Unify startup behavior behind one bootstrap; source and packaged entrypoints need equivalent inventory, control and exit behavior. |
| Current CI selects Python 3.8, 3.12 and 3.15; RC2 publication records actual interpreter results. [C8] [C14] | Retaining 3.8 starts from existing evidence, although new modular/package code still needs fresh execution tests. |

This is a source review. It does not claim a new installation or privileged
execution test was performed. The recorded RC2 passes keep their original scope.

## 3. One application, three primary entry routes

| Route | User-facing contract | Common behavior that must be proved |
| --- | --- | --- |
| Source folder | For unprivileged use, extract the full source bundle and run `python3 /path/to/disktest.py`; no build/install required | Same request parsing, inventory, logging, target/approval checks, control and exit status as installed use |
| Portable archive | For unprivileged use, run `python3 /path/to/disktest.pyz` with a compatible interpreter and declared native prerequisites | Same version/core and complete input inventory; no hidden extraction/network dependency or alternate execution engine |
| Installed command | Install once, then invoke `disktest`; shell alias unnecessary | Same bootstrap and domain behavior, with explicit installation/interpreter identities and ownership |

These are proposed routes. They do not imply that RC2 already produces a `.pyz`
or wheel. The top-level source launcher must remain thin; all substantive logic
belongs in the package. Resolve package resources relative to the release, not
the caller’s working directory. Avoid a bootstrap that accidentally imports an
unrelated installed DiskTest instead of the source folder being run.

A source `.py` launcher is not independently portable when its package files are
missing. The download page should say “extract the whole source folder,” while
the `.pyz` is the single-file route. Missing or mixed-version source members must
produce a specific diagnostic. Do not add a self-downloader to repair incomplete
source copies silently.

Python's standard `zipapp` mechanism predates 3.8 and executes an archive through
`__main__.py`. It still requires a suitable Python interpreter. Compiled extension
modules cannot simply be loaded from inside the ZIP; native command utilities
also remain external requirements. Those constraints support the current
standard-library runtime direction. [P1]

The installed entrypoint can use standard package entry-point metadata, which
identifies the callable exposed as a console command. [P2] Its wrapper must still
meet DiskTest's bootstrap and privilege contract.

The plain `python3 disktest.py` and `python3 disktest.pyz` examples describe
unprivileged execution. Elevated use requires a trusted interpreter started with
`-I -S` from the outset and an administrator-controlled, independently checked
launcher/source tree or archive and ancestors, or a reviewed outer launcher that
establishes those conditions before execution. Python can execute `.pth` lines
and `sitecustomize` during startup before application code; a later trust check
or re-exec cannot undo that execution. `-I` alone does not disable all site
initialization. [P12] [P13] For source packages, add only a validated
release-relative import root before importing application modules. Ordinary wheel
console scripts are not automatically a supported elevated route: `-S` changes
site-package discovery, so any privileged package launcher must explicitly
establish and test its trusted import paths. Recommend the managed system install
for privileged workshop use.

All documented forms should use the same command options. Optional shell aliases
or wrappers forward argv literally, preserve exit codes and signals, and cannot
restore approval or alter identity checks. Publish a small supported wrapper
example and a configuration example, with tests for spaces, Unicode and empty
arguments. Do not expose a general execution-plugin API simply to make casual
customization possible. Modified source is permitted; it must identify its own
source hash/dirty state rather than claim the official artifact's test receipts.

## 4. Artifact policy: useful choices without a maintenance explosion

| Artifact | RC3 recommendation | Required proof before publishing |
| --- | --- | --- |
| Complete source release | Required; retain the existing ZIP route, with `.tar.gz` useful for Linux if built from the same manifest | Direct extracted-folder execution, complete resources, clean rebuild, explicit build prerequisites and source provenance |
| `disktest.pyz` | Required portable design target, gated by packaging proof | Actual 3.8 and current-interpreter execution; worker relaunch; deterministic bytes; all modes and representative errors; no source-tree dependency |
| Wheel and sdist | Recommended standard packaging outputs | Correct metadata/entrypoint/resources; install from local artifacts into an isolated environment; source build uses declared inputs and produces equivalent behavior |
| Existing managed installer | Required migration | User/system/portable/custom scope, preview/apply, upgrade/recover/rollback/uninstall, ownership/conflict protections and source/package equivalence |
| `.deb` | Conditional RC3 addition | Debian/Ubuntu dependency naming, version ordering, install/upgrade/remove, config/log preservation and package ownership conflicts |
| `.rpm` | Conditional RC3 addition | Named Fedora/RHEL profiles, dependency/version rules, RPM lifecycle, SELinux environment behavior and ownership conflicts |
| Repository hosting / additional bundle ecosystems | Defer | Separate signing, index, upgrade and maintenance policy; unnecessary for GitHub downloads in 0.9/1.0 |

Use one release identity and explicit conversion to packaging version syntax.
For example, a Python package prerelease can use `0.9.0rc3` while the public
display/tag spelling follows the project policy. Python packaging defines its
version ordering and normalization; native packages require their own tested
conversion. [P3] Do not derive versions independently in several builders or
accidentally rank an RC newer than the final release.

One ownership mechanism must manage each installed prefix. A `.deb`/`.rpm`
installation must not be overwritten by the custom installer, pip or an automatic
update path. The custom installer already checks ownership; extend manifests
and conflict diagnostics to distinguish these routes. Uninstall should remove
only owned program files and preserve operator logs/configuration unless their
deletion is separately requested. Keep Adaptive LSBLK independently owned and
byte-exact; an inventory provider reference must not become permission to replace
that product.

An offline source run and `.pyz` should need no package-index access. An offline
source build needs its declared build dependencies already available or an
explicit prepared wheelhouse; label that prerequisite. “No network at runtime”
is not a promise that an arbitrary build frontend can bootstrap itself offline.

## 5. User installation, system installation and privilege

Keep the current explicit **user default** for the generic installer. Explain
that it writes below the user's prefix and makes a command available once its
bin directory is on PATH. For a shared workshop tower performing privileged
device operations, recommend an **administrator-owned system installation**.
These are two installation scopes, not two runtime implementations.

This distinction is consequential. RC2 deliberately refuses elevated launch from
user-replaceable configuration/runtime/interpreter paths. [C6] Changing that rule
to make `sudo disktest` appear convenient would expand trust. A failed user-install
elevation should state what is untrusted and show the supported system-install
or explicitly reviewed portable route. Do not suggest changing whole home-directory
permissions, disabling checks or adding passwordless sudoers rules.

The installer should show scope, exact destination, interpreter, selected provider,
active command and next invocation before changes. A privileged invocation without
an explicit scope must not silently create an unexpected root-user installation
or infer the invoking user's home from unchecked environment values. Settle that
behavior explicitly in the implementation; preserve preview/apply separation.

Do not assume `~/.local/bin` is in every shell, service, SSH or sudo PATH. Show a
usable absolute entrypoint and detect the missing directory without requiring an
alias. Shell-profile edits remain opt-in. Preserve existing aliases and tell users
how to check which command their shell resolves; Python cannot reliably inspect
a parent shell's private alias/function table.

Per-user Python installation does not mean `pip --user` into the distro-managed
interpreter. The externally-managed-environment specification directs installers
away from altering such environments and toward isolation. [P4] Use an isolated
application environment where suitable, or the reviewed managed bundle installer;
do not recommend `sudo pip` or `--break-system-packages` as the ordinary route.

pipx is a useful optional convenience, not a universal prerequisite. Its currently
documented release requires Python 3.11 or newer, including an interpreter selected
with `--python`; some distributions ship older pipx versions with different
features. [P5] Therefore a DiskTest 3.8 floor needs a tested source/`.pyz`/managed
installer path independent of current pipx. Distinguish build-tool requirements
from the application's runtime requirements instead of making them accidentally
identical.

## 6. Retain Python 3.8 compatibility when the evidence supports it

The earlier proposal to prefer a new 3.11 floor was conditional on a broader
native-platform programme. Linux-only scope and the owner's explicit preference
change that decision. The current code and CI already target 3.8, and standard
modules, dataclasses, JSON, binary capture and executable ZIPs do not inherently
require raising that floor. [C8] [P1]

**Recommendation:** keep the runtime/core/bootstrap compatible with 3.8 for RC3,
without a second legacy implementation or a growing set of new compatibility
dependencies. Run actual interpreter tests against every supported artifact.
If a necessary design introduces a material compatibility cost, record the exact
API, alternative, maintenance/security consequence and measured effect before
changing the floor. Do not raise it only to use convenient syntax.

Upstream CPython 3.8 reached end-of-life on 7 October 2024. [P6] Application
compatibility is not an endorsement of an unsupported interpreter installation.
Recommend maintained host/vendor Python packages and record their exact source
and version. Downstream maintenance and upstream CPython lifecycle are separate
facts that must be checked for the selected environment.

RHEL 9 illustrates the value of not assuming every relevant Linux host defaults
to 3.11: Red Hat documents Python 3.9 as its default, with 3.11 available since
9.2 and 3.12 since 9.4. [P7] A gratuitous 3.11 minimum would add installation work
there. It is better to test the needed standard-library/native contracts than
to infer support from a recent version number.

Python compatibility also does not establish kernel/ABI support. The existing
launcher has explicit Linux pidfd capability probes and a limited syscall adapter
for runtimes lacking convenience APIs. [C9] A 3.8 interpreter on an unsuitable
kernel remains unsuitable; a modern interpreter does not replace the native
custody checks.

## 7. Linux qualification by environment and operation

Use `os-release` identifiers for installation guidance and evidence metadata.
The specification defines `ID`, `ID_LIKE` and `VERSION_ID`, with ordered fallback
between `/etc/os-release` and `/usr/lib/os-release`. Parse the data without a shell
execution engine. [P8] These identifiers do not authorize an operation.

| Environment | Proposed qualification emphasis | Claim boundary |
| --- | --- | --- |
| Actual Debian workshop tower | Reference Python/tools/kernel, HBA driver/firmware, protocols and sector formats | Exact tested hardware/procedure tuple; no universal Debian/HBA certificate |
| Named Debian/Ubuntu releases | User/system installation, distro Python, externally managed packaging, native tool schemas | Each declared release's execution evidence; derivatives need their own smoke checks |
| Arch rolling snapshot | Exact package/kernel snapshot, current util-linux/fio/smartmontools behavior, package recipe | Record dates/versions; “Arch” without a snapshot is not reproducible evidence |
| Fedora | Python/package isolation, RPM candidate, SELinux-enabled path and log behavior, native tools | Never recommend disabling SELinux to make a failed test pass |
| RHEL family | Actual vendor release/interpreter, available tool repositories/features, restrictive environment | RHEL results do not automatically qualify every derivative, subscription or minimal image |
| SystemRescue | Offline source/`.pyz`, stock missing-tool behavior, root session, overlay/backing-store logging, boot USB topology | Named boot image and persistence configuration; installed tools alone do not qualify disk operations |
| Minimal/BusyBox/musl Linux | Missing modules/native tools, GNU argument differences, absent journal/udev, ABI/custody probes | Useful graceful refusal and optional separately implemented capabilities; no guessed fallback |

The current trusted tool path is finite; tool discovery and subprocess execution
use it rather than the interactive shell PATH. Existing fallback logic also
depends on actual output fields and command contracts. [C10] Keep that boundary:
an untrusted executable with the right basename must not become an approved tool.
If supporting an administrator-selected absolute tool path, validate and record
its identity and capabilities explicitly.

The current procedure still uses GNU/Linux-specific `dd`, interval kernel-log
arguments, topology refresh and `udevadm` behavior. [C11] [C12] [C13] No systemd installation
should be assumed merely because the host is Linux; conversely, accepting a
command named `dmesg` or `dd` is not proof of the required flags and semantics.
Unavailable observation/refresh/custody leaves the affected operation unavailable.
Do not silently omit a required check to widen the support table.

Keep ordinary Python/package tests, native controlled-process/file tests and
physical disk tests distinct. A container proves neither host storage topology
nor the HBA path. A VM needs explicit disk pass-through before its result says
anything about that device. Exact kernel, libc/architecture, tool, driver and
artifact identities belong in receipts.

## 8. Rescue systems make default logging a storage decision

SystemRescue's official package list currently includes Python, smartmontools and
util-linux; the reviewed list has no fio entry. [P9] This is a concrete reason to
test the missing-backend path and keep dependency guidance separate from support
claims. Do not launch a different workload silently just because fio is absent.

SystemRescue documents a read-only compressed base with writable changes stored
in memory unless a backing store or another mounted filesystem preserves them.
[P10] An automatically created log under that root can therefore consume RAM and
disappear on reboot. Default-on debug increases the importance of checking and
showing where the log lives.

For ordinary user state, XDG assigns logs/history to `XDG_STATE_HOME`, defaulting
to `~/.local/state`; configured paths must be absolute. [P11] That is a directory
convention, not proof of safe backing or durability. The logging implementation
must decide account ownership explicitly under sudo/root, validate the destination
and reject overlap with the selected target. Source/`.pyz` execution must not
assume its own folder, current directory or boot medium is writable or safe for
logs.

Display whether a chosen destination is persistent, volatile or unresolved using
actual topology evidence. A backing store, overlay upper directory or boot image
may live on a different device from its visible pathname. Unknown backing must
not be treated as established separation for a managed evidence destination.
Provide an explicit safe destination or `none` choice under the overall logging
policy; never silently disable a selected log or pretend volatile storage is
durable. Large logs on tmpfs are also memory pressure even if Python's own heap
stays bounded.

## 9. Required verification before an installation claim

| Gate | Concrete cases |
| --- | --- |
| Entry equivalence | Source-folder, `.pyz`, managed command and wheel entry execute the same request/approval/evidence path; help/version/doctor/simulation and representative run errors match |
| Source portability | Different working directory, spaces/Unicode paths, relocation, incomplete source, shadowing installed package, read-only/exFAT/noexec source media; explain invoking via Python when direct execution is unavailable |
| Import isolation | Hostile current directory/PYTHONPATH/site customization, stale modules and mixed versions; startup sentinels must prove no untrusted code executes before the trust boundary on every supported elevated entry route |
| Interpreter floor | Actual 3.8 plus selected current/vendor runtimes execute source, archive and installed artifacts; packaging metadata and build requirements agree |
| User/system scope | Clean account without local bin on PATH; sudo PATH changes; user-installed elevated refusal; trusted system install; root without explicit scope; no automatic profile or sudoers edits |
| Installer lifecycle | Preview writes no product files; apply, interrupted preparation/activation, recover, rollback, upgrade, changed local files, concurrent installer and uninstall; no cross-owner deletion |
| Native packages | Conditional `.deb`/`.rpm` install/upgrade/downgrade/refusal/remove; version ordering; dependencies, config/log retention, package-manager conflicts and selected security policy |
| Offline use/build | No network for documented source/`.pyz` execution; missing native utilities and missing build prerequisites have accurate guidance; no unrequested download/install |
| Wrapper/customization | Literal argv forwarding, exit/signal propagation, shell alias shadowing, changed configuration invalidation, edited-source provenance and no inherited approval |
| Rescue logging | Read-only root, tmpfs/overlay with and without persistent backing, disk-full/queue pressure, boot-media overlap, default log unavailable, explicit no-log and alternate safe path |
| Distribution capabilities | Explicit tool fields/options, journal alternatives, udev/topology synchronization, trusted paths, permission failures, native custody and missing kernel facilities |
| Resource discipline | Bounded test storage, no retained duplicate repositories/build trees, compact receipts and removal of disposable large-log data |

These are acceptance requirements, not checks performed in this report. No newly
claimed support lane passes merely because its package built successfully.

The import-isolation gate needs a concrete before-trust execution test. In
disposable interpreter environments and fixture source/archive trees, plant
executable `.pth` lines, `sitecustomize.py`, `usercustomize.py` and import-shadowing
modules, each writing a distinct sentinel when executed. Cover `PYTHONPATH`, user
and system site paths, the current directory and source/package resolution.
Use an unisolated positive control for each relevant hook so an inactive fixture
cannot give a false pass. Start each supported elevated route from its actual
published outer entrypoint, with Python 3.8 and the selected current/vendor
interpreters; require that no untrusted sentinel executes before or after the
trust decision. An untrusted archive/source fixture whose initial application
code writes a sentinel must be rejected by the outer boundary before that code
runs. Record the initial interpreter arguments and refusal/exit evidence; checking
`sys.flags` only after a re-exec is insufficient. Do not modify the real host's
site-packages or claim an elevated route qualified by an unprivileged simulation.

## 10. Implementation order and scope discipline

1. Amend the active contract to Linux-only 0.9/1.0, default-on selectable logging
   and provisional 3.8 compatibility. Preserve prior source findings and move
   non-Linux packages/gates to a clearly separate 2.0 backlog.
2. Audit the existing installer/launcher tests and define one bootstrap path.
   Fix demonstrated defects before broad module extraction; preserve independent
   validators and real custody.
3. Prove direct-source, portable `.pyz` and managed-install equivalence on Debian;
   extend source inventories and publication verification to every artifact.
4. Qualify named Arch, Fedora, RHEL-family and rescue profiles by their actual
   capabilities, including missing-prerequisite behavior. Add native packages
   only when their lifecycle/ownership gates are complete.
5. Rebuild novice quickstarts, wrapper/configuration examples, troubleshooting
   and actual captures from the final runtime. One recommended route per task,
   with alternatives clearly labelled, is easier to support than a flat menu of
   every possible installation technique.

The substantial RC3 work is making the same reviewed program reliable to run,
install, inspect and customize across the chosen Linux environments. Deferred
non-Linux work should not leave empty backend frameworks or speculative native
dependencies in this candidate.

## Sources

Primary external documentation was checked 5 December 2026. Live documentation
informs the proposal; qualification must pin actual releases/images/artifacts.
Source links pin immutable RC2 runtime/tool files or the identified publication
checkpoint inspected here.

[C1]: https://github.com/Julesc013/disktest/blob/78ca6ece36e40464babc7e9bd76958fb7a380866/install.py#L735-L764
[C2]: https://github.com/Julesc013/disktest/blob/78ca6ece36e40464babc7e9bd76958fb7a380866/install.py#L482-L525
[C3]: https://github.com/Julesc013/disktest/blob/78ca6ece36e40464babc7e9bd76958fb7a380866/install.py#L586-L642
[C4]: https://github.com/Julesc013/disktest/blob/78ca6ece36e40464babc7e9bd76958fb7a380866/install.py#L153-L220
[C5]: https://github.com/Julesc013/disktest/blob/78ca6ece36e40464babc7e9bd76958fb7a380866/install.py#L387-L402
[C6]: https://github.com/Julesc013/disktest/blob/78ca6ece36e40464babc7e9bd76958fb7a380866/tools/disktest_launcher.py#L43-L87
[C7]: https://github.com/Julesc013/disktest/blob/78ca6ece36e40464babc7e9bd76958fb7a380866/tools/disktest_launcher.py#L585-L648
[C8]: https://github.com/Julesc013/disktest/blob/78ca6ece36e40464babc7e9bd76958fb7a380866/.github/workflows/ci.yml#L20-L57
[C9]: https://github.com/Julesc013/disktest/blob/78ca6ece36e40464babc7e9bd76958fb7a380866/tools/disktest_launcher.py#L126-L194
[C10]: https://github.com/Julesc013/disktest/blob/78ca6ece36e40464babc7e9bd76958fb7a380866/disktest.py#L5680-L5702
[C11]: https://github.com/Julesc013/disktest/blob/78ca6ece36e40464babc7e9bd76958fb7a380866/disktest.py#L9730-L9744
[C12]: https://github.com/Julesc013/disktest/blob/78ca6ece36e40464babc7e9bd76958fb7a380866/disktest.py#L9800-L9807
[C13]: https://github.com/Julesc013/disktest/blob/78ca6ece36e40464babc7e9bd76958fb7a380866/disktest.py#L10004-L10007
[C14]: https://github.com/Julesc013/disktest/blob/0cefc93d0e34281c8881c023d78790d67ad118c3/docs/0.9.0/RC2-PUBLICATION-VERIFICATION.md#L22-L34
[P1]: https://docs.python.org/3.11/library/zipapp.html
[P2]: https://packaging.python.org/en/latest/specifications/entry-points/
[P3]: https://packaging.python.org/en/latest/specifications/version-specifiers/
[P4]: https://packaging.python.org/en/latest/specifications/externally-managed-environments/
[P5]: https://pipx.pypa.io/stable/how-to/install-pipx.html
[P6]: https://devguide.python.org/versions/
[P7]: https://docs.redhat.com/en/documentation/red_hat_enterprise_linux/9/html/installing_and_using_dynamic_programming_languages/assembly_installing-and-using-python_installing-and-using-dynamic-programming-languages
[P8]: https://www.freedesktop.org/software/systemd/man/latest/os-release.html
[P9]: https://www.system-rescue.org/Detailed-packages-list/
[P10]: https://www.system-rescue.org/manual/Creating_a_backing_store/
[P11]: https://specifications.freedesktop.org/basedir/latest/
[P12]: https://docs.python.org/3.11/library/site.html
[P13]: https://docs.python.org/3.11/using/cmdline.html
