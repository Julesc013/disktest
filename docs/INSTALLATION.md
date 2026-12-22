# Install DiskTest and Adaptive LSBLK

**Historical installation reference.** For current RC14 development commands see the [application guide](../README.md) and [current storage and upgrade rules](../source/disktest/README.md#settings-and-private-output). Physical testing is unavailable on this development input. The commands below describe earlier releases.

The installer offers independent DiskTest and Adaptive LSBLK actions. Its default is a read-only preview. Review the selected prefix, interpreter, owned files, external provider and startup-file edits before adding `--apply`. Installation does not select a drive or approve a test.

[Start here / quick start](QUICKSTART.md) explains how to choose, run and install a format. This page describes the accompanying source, portable archive and managed application, including read-only installer status, configuration and bounded startup inventory. Use the exact release's assets and [qualification record](0.9.0/QUALIFICATION-STATUS.md).

## Choose a distribution

| Download | How to use it | Benefits and local changes |
| --- | --- | --- |
| Portable pyz | Run `python3 -I -S DiskTest-RELEASE.pyz --version` directly from its download folder or by its quoted full path. | The compact all-in-one Python application; no extraction, installation or PATH edit. It still requires Linux, Python and the appropriate native storage tools. |
| Source ZIP | Extract the whole directory and run `python3 -I -S run.py --version` inside it. | Includes the installer, operator guides, test fixtures, verification tools and review records. Historical screen galleries and compressed qualification bundles stay in Git. To follow an archival reference, open its original path in the repository at the commit recorded in `RELEASE_MANIFEST.json`. Keep `run.py` beside `source/disktest/`; copying the launcher alone does not copy the application. |
| Wheel | In an ordinary user virtual environment run `python -m pip install --no-index --no-deps disktest-VERSION-py3-none-any.whl`. | Installs only into that Python environment, with pip owning upgrade/removal. The console refuses elevated use. It does not use the managed installer's transaction history. |
| Source distribution | Rebuild a wheel offline with a local packaging frontend and the included dependency-free PEP 517 backend. | Compact application/build source, without the full source ZIP's guides, installer and retained test evidence. Building creates a wheel; it does not install the application. |

The `.pyz` is the single-file distribution. The full source ZIP uses the same authored runtime in separate readable Python modules. Neither format includes a Python interpreter or silently installs native tools. All four formats are bound to the same committed source in `DELIVERY_MANIFEST.json`.

Running a portable copy retains a private Debug journal. Use `--no-log` in the synthetic examples to disable the optional human file; `--help` and `--version` never create activity files. Installation and runtime recording are independent choices.

For a workshop installation, use the [verified ZIP entry](#first-workshop-system-installation) below. It identifies the installable asset from its exact digest and stages the selected installer and archive for a single preview/confirmation. Interactive setup without a scope first reports existing user and system managed copies and the executable resolved on PATH. It defaults to the user scope only on a fresh ordinary-account installation or an unambiguous healthy user installation. Other cases require deliberate scope selection. Explicit scope or prefix bypasses this selection; unattended ordinary-account setup retains its user default.

The names above contain placeholders; use the exact filenames from the release you choose. For a single asset, compare its SHA-256 with its exact entry in the downloaded release checksum list. To verify the entire release, put every listed file and the checksum list in one directory and use `sha256sum -c SHA256SUMS`. Linux with Python 3.8 or newer is required; use a maintained interpreter when available. Native .deb/.rpm packages and package repository hosting are not promised by the GitHub distributions.

## Portable file for real work

A single `.pyz` can run real bench work without the managed installer. First verify its exact published SHA-256 and establish that you trust the selected release source. Replace `YOUR_APPLICATION.pyz` below with that verified file, then create an administrator-owned copy for elevated use:

```sh
disktest_pyz="$HOME/Downloads/YOUR_APPLICATION.pyz"
disktest_portable=$(sudo mktemp -d /opt/disktest-portable.XXXXXX) &&
sudo install -o root -g root -m 0644 -- "$disktest_pyz" "$disktest_portable/disktest.pyz" &&
sudo /usr/bin/python3 -I -S "$disktest_portable/disktest.pyz" --version &&
sudo /usr/bin/python3 -I -S "$disktest_portable/disktest.pyz" --doctor --no-log
```

The setup leaves one persistent directory and application file under `/opt`. Record its path for later use; no PATH edit, shell hook or managed installation/rollback history is created. Python and native storage utilities remain prerequisites. Version and doctor checks do not select or test a drive.

For an authorized real procedure, start the interactive workflow separately:

```sh
sudo /usr/bin/python3 -I -S "$disktest_portable/disktest.pyz"
```

Review the selected drive's physical identity, current use, work order and planned effects before Start. Optional operator-file recording defaults to None; review the recording choice and destination. The independent private Debug journal remains mandatory for managed invocations. Elevated startup requires the archive, interpreter and parent directories to remain administrator-controlled; do not run the user-writable Downloads copy with sudo. The original download remains in place, and the staged copy is not removed automatically.

## First workshop system installation

Use this route to turn a downloaded source ZIP into an administrator-owned `/usr/local/bin/disktest` command. First obtain the full source ZIP and `SHA256SUMS` from the selected release, verify the ZIP's exact published SHA-256, and establish that you trust that release source. Do not elevate `install.py` from a user-writable Downloads folder.

Set the first two variables to your actual ZIP path and independently reviewed exact SHA-256, then copy the complete command below. It uses the system Python standard library to verify the selected archive bytes before reading the package's installer, stages only those selected bytes in a private temporary directory, and runs the installer with the verified archive. No internal archive path or retained extraction directory is required. System use assumes an administrator trusts the reviewed command below, the installed interpreter and the selected release source. The digest establishes byte identity, not publisher authentication by itself.

```sh
disktest_archive="$HOME/Downloads/YOUR_SOURCE.zip"
disktest_sha256="REVIEWED_EXACT_ZIP_SHA256"
sudo /usr/bin/python3 -I -S -B -c '# DiskTest verified ZIP entry
import hashlib, io, json, os, re, stat, subprocess, sys, tempfile, zipfile
from pathlib import Path, PurePosixPath

def require(condition, message):
    if not condition:
        raise ValueError(message)

def run():
    archive, expected = Path(sys.argv[1]), sys.argv[2]
    require(re.fullmatch("[0-9a-f]{64}", expected), "Select the exact reviewed ZIP SHA-256 first")
    bound = 128 * 1024 * 1024
    with os.fdopen(os.open(str(archive), os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK), "rb") as source:
        info = os.fstat(source.fileno())
        require(stat.S_ISREG(info.st_mode) and info.st_size <= bound, "Expected a bounded regular ZIP file")
        raw = source.read(bound + 1)
    require(len(raw) <= bound and hashlib.sha256(raw).hexdigest() == expected, "ZIP differs from the reviewed SHA-256")
    with zipfile.ZipFile(io.BytesIO(raw)) as bundle:
        entries, seen, total, roots = bundle.infolist(), set(), 0, set()
        require(len(entries) <= 4096, "Too many archive members")
        for item in entries:
            name, path = item.filename, PurePosixPath(item.filename)
            mode = (item.external_attr >> 16) & 0xffff
            require(name and not path.is_absolute() and ".." not in path.parts and str(path) == name.rstrip("/") and "\\" not in name and "\0" not in name and name not in seen and not item.flag_bits & 1, "Invalid or duplicate package member")
            require(stat.S_IFMT(mode) in (0, stat.S_IFREG, stat.S_IFDIR) and (item.is_dir() or stat.S_IFMT(mode) != stat.S_IFDIR), "Unsupported package member type")
            seen.add(name)
            roots.add(path.parts[0])
            total += item.file_size
            require(total <= bound and item.file_size <= 64 * 1024 * 1024, "Package expansion exceeds bounds")
        require(len(roots) == 1, "Expected one package root")
        root = next(iter(roots))
        identity = bundle.getinfo(root + "/RELEASE_MANIFEST.json")
        require(identity.file_size <= 8 * 1024 * 1024, "Release manifest exceeds bounds")
        manifest = json.loads(bundle.read(identity))
        version = manifest["version"]
        require(type(manifest["schema"]) is int and manifest["schema"] == 1 and re.fullmatch("[0-9]+\\.[0-9]+\\.[0-9]+(?:-rc\\.[0-9]+)?", version) and root == "DiskTest-" + version + "-python", "Release root and version disagree")
        selected = [row for row in manifest["files"] if row["path"] == "install.py"]
        require(len(selected) == 1 and selected[0]["mode"] in ("100644", "100755"), "Missing unique selected installer")
        program = bundle.read(root + "/install.py")
        require(selected[0]["sha256"] == hashlib.sha256(program).hexdigest() and selected[0]["bytes"] == len(program), "Installer differs from the selected manifest")
    options = sys.argv[3:]
    require(not any(arg.split("=", 1)[0] in ("--source", "--download-tag", "--expected-sha256") for arg in options), "Use the verified archive selection above")
    with tempfile.TemporaryDirectory(prefix="disktest-verified-", dir="/tmp") as directory:
        stage = Path(directory)
        (stage / "install.py").write_bytes(program)
        (stage / "selected.zip").write_bytes(raw)
        return subprocess.run([sys.executable, "-I", "-S", "-B", str(stage / "install.py"), *options, "--source", str(stage / "selected.zip"), "--expected-sha256", expected]).returncode

try:
    sys.exit(run())
except (OSError, ValueError, KeyError, IndexError, TypeError, zipfile.BadZipFile) as error:
    print("DiskTest verified ZIP entry: " + str(error), file=sys.stderr)
    sys.exit(2)
' \
  "$disktest_archive" "$disktest_sha256" setup --scope system
```

The temporary staging directory is removed when the loader and installer return normally, including cancellation and ordinary error exit. An abruptly lost process may leave a private staging directory; it is not an active installation. Interactive `setup` offers `APPLY` confirmation after preview. Noninteractive input remains preview-only unless the invocation includes explicit `--apply`. For ordinary-user installation, omit `sudo` and choose `setup --scope user` (or `--scope custom --prefix /chosen/owned/prefix`); use the same trusted exact release checksum. For a system upgrade or repair, select that exact asset and replace `setup` with `upgrade` or `repair`, review the preview, then repeat the same command with `--apply`; these explicit actions do not prompt. Applying the preview writes the managed system installation and its transaction records; it does not test a drive, download a Python interpreter, install native storage packages or install the optional Adaptive LSBLK companion. Once the result confirms the committed active version, check `/usr/local/bin/disktest --version`, then run `/usr/local/bin/disktest --doctor --no-log` to inspect available native tools before a real procedure. The downloaded ZIP remains where you obtained it.

## Local installation

For an ordinary account, extract the verified `-python.zip` and run `python3 -I -S install.py setup` from the extracted folder to inspect the two standard scopes, or add `--scope user` to explicitly select the user copy. Discovery is read-only and does not elevate privileges or change PATH. Review the plan and type `APPLY` to confirm or press Enter to cancel. The installer prints the exact commands to check and manage the installation. ZIP, wheel and portable Python archive compression requires Python with zlib support.

For separate preview and apply steps from the extracted ZIP or a source checkout:

```sh
python3 -I -S install.py --scope user
python3 -I -S install.py --scope user --apply
```

The user prefix defaults to `~/.local`. Add its `bin` directory to your chosen shell's PATH if it is not already present. A custom Scripts directory is explicit:

```sh
python3 -I -S install.py --scope custom --prefix "$HOME/Scripts/disktools"
```

Portable installation uses `--scope portable --prefix /chosen/disktools`. Executable entry points derive their product files relative to `bin`, so the complete prefix can move on the same host. The selected absolute Python interpreter must remain available; choose a new interpreter by reinstalling on another host. Optional startup hooks use the selected absolute prefix, so explicitly reactivate them after relocation. Portable use with no shell hooks needs no startup-file edit. Finish active jobs and resolve pending installer transactions before moving the folder. Rollback records contain the original absolute paths and cannot be applied at the new location. Verify both commands after moving:

```sh
"$HOME/Tools/disktools/bin/disktest" --version
"$HOME/Tools/disktools/bin/disktest-manage" status
```

Substitute your new folder for `$HOME/Tools/disktools`. Previously saved evidence and external settings may live outside that folder.

System installation uses an explicitly elevated invocation and defaults to `/usr/local`. The installer verifies administrator-controlled destination/interpreter paths. It adds no setuid helper, sudoers entry, package manager or startup updater. An elevated launcher does not run a user provider with root authority. The common engine can use the identified ordinary sudo account for a separately supervised advisory provider; direct root without such an account falls back to trusted stock/kernel inventory. Use a trusted administrator-managed installation for elevated launch.

Existing unrelated files at managed destinations are conflicts, even if their bytes happen to match. Choose another prefix or deliberately resolve the conflict yourself. A symlink destination is refused; select its explicit real path. Existing managed files with changed bytes or permissions are preserved and reported. Updating does not silently overwrite local edits.

## Reuse an inventory provider

```sh
python3 -I -S install.py --provider /absolute/path/to/existing/lsblk-auto
```

This records an external reference. It does not replace the provider, change its config, require a particular version, take its shell alias or acquire ownership of its files. An omitted provider option retains a previously selected external provider. `--native-inventory` deliberately selects the native fallback for the legacy explicit listing instead. `--no-inventory` (or `--inventory-mode none`) disables the automatic startup advisory in both the installed executable and generated DiskTest hook; `--inventory-mode auto` resets that default. Omission on a subsequent update preserves the newly recorded choice. Old manifests stored a legacy listing Boolean, not a distinguishable core opt-out; on migration the core defaults to Auto until explicitly set. `disktest-inventory` remains the separate explicit interactive action. These settings do not disable independent target discovery, prove custody, or authorize testing.

Bare interactive `disktest` normally enters the engine, which chooses the activity journal before the native stock lsblk → bounded kernel advisory inventory and its independently validated target selector. Request the separate legacy advisory inventory explicitly with `disktest-inventory`; an ordinary-account legacy invocation does not repeat the core Auto listing. An explicit engine `--inventory auto|adaptive|stock|kernel|custom|none` overrides a saved preference and the launcher default; a saved preference overrides the launcher default. Argument-bearing calls and redirected input/output skip automatic inventory. Engine arguments, stdin and exit status retain their original meanings. The table is advisory: the engine independently discovers and validates a target. Listing failure can use the bounded native/sysfs fallback; cancellation or unresolved provider activity does not become permission to begin testing. Supervised legacy providers require Linux pidfd open/signal/child-wait support and subreaper custody. If those capabilities are unavailable before any provider exists, basic in-process kernel inventory may still precede the engine. Once a provider exists, uncertain custody refuses the next route. Auto does not launch the optional companion. Explicit legacy adaptive/custom choices remain available for compatibility; their argv hints are never target evidence. Explicit CLI/preferences win. Custom accepts a literal JSON argv, not a shell command string. Native inventory has a bounded deadline across its compatible column/width attempts, followed only by a separately bounded kernel observation. Explicit external providers may use the same settled fallback; no unresolved actor can be replaced. External output is limited to 256 KiB across streams and identifies truncation. An ordinary-account provider is not sandboxed from that account’s own files or privileges; use a trusted listing executable. Its output never authorizes a device. The legacy shell adoption route remains explicit, sharing the pidfd/subreaper owner.

## Install the independent companion

The standalone DiskTest ZIP does not embed the optional renderer. Select the authentic original companion archive separately:

```sh
python3 -I -S install.py --product lsblk-auto --lsblk-package /downloads/lsblk-auto-2.0.zip
python3 -I -S install.py --product both --lsblk-package /downloads/lsblk-auto-2.0.zip
```

Add `--apply` only to perform the displayed installation. The companion distribution is **2.0.0**, containing unchanged runtime **2.0**. The original ZIP and its 30 members are preserved exactly in a dedicated original directory. Installer support and ownership metadata remain outside that directory. Native `--version` retains the original native lsblk behavior; `--auto-help` displays the adaptive wrapper's help.

DiskTest installation, update, rollback or uninstall never updates or removes Adaptive LSBLK. Each product has its own manifest, entry point and support files. The shared lock/journal coordinates changes; it is not a dependency on an optional renderer. No selected companion action changes its original argument/config precedence, column layout, width behavior, native passthrough or live mode.

## Select shell activation

Each product can activate in Bash, Zsh, both or neither:

```sh
python3 -I -S install.py --disktest-shell both
python3 -I -S install.py --product lsblk-auto --lsblk-package /downloads/lsblk-auto-2.0.zip --lsblk-auto-shell zsh
```

The options are independent. Omission preserves previously recorded activation; a new installation defaults to none. Explicit `none` removes that product's unchanged managed blocks. `--bashrc` and `--zshrc` select exact startup/profile files; the default Zsh path respects `ZDOTDIR`. For a terminal-specific profile, select that profile's file explicitly. The installer does not infer a terminal emulator or edit unrelated login files. Source the selected file in the current shell, or open a shell that reads it. A Bash login shell must explicitly source the chosen interactive file if that is your existing login convention.

Existing unmanaged aliases/functions retain precedence. A managed function can reload without taking an unrelated function. DiskTest's optional bare-interactive hook uses the current shell's deliberately selected `lsblk` alias/function, including changes made after the hook was loaded. It runs in an isolated shell subprocess under the user's identity. The hook checks available custody before creating a provider, and the launcher establishes custody before releasing that subprocess to run. The gated shell child has a five-second handshake deadline, so an executable or initialization failure cannot leave it waiting indefinitely. Cancellation of the capability check stops the call; it does not select a fallback. It does not serialize arbitrary functions, source another startup file, evaluate interpolated paths/arguments, or elevate the provider. The only evaluation is the fixed literal command name needed to resolve a current-shell alias at call time. Unknown local provider activity blocks the next route. Work sent to an unrelated service or another host is outside this local-child contract.

The unchanged companion README retains its original standalone manual alias example. For this integrated workflow, the reuse-first and per-product activation rules above govern setup; no existing alias is overwritten automatically.

## Manage an installed DiskTest

In an extracted, verified source folder, `python3 -I -S -B install.py setup --scope user` shows the plan and offers an explicit APPLY confirmation on a terminal. Without terminal input or with `--json`, setup remains a preview unless you provide `--apply`. Choose the administrator-owned system scope or an explicit prefix where appropriate. A successful preview is not an installed version.

The installed `disktest-manage` command uses the same installer and its own prefix, so no working copy of the repository or shell alias is required for local maintenance. Use the absolute path for a manager that is not on PATH. For system administration use only the verified administrator-owned command, not a user-writable copy. Examples below assume ordinary-user management; an upgrade requires the selected verified local ZIP.

An administrator-owned system manager that supports local archive staging can upgrade directly from an ordinary user's downloaded ZIP. Pass the archive path using `--source` and the independently reviewed release hash using `--expected-sha256`. The running manager verifies and stages the exact archive bytes before planning changes. Review the selected version and prefix first, then repeat with `--apply`. For a first system install or an older manager that requires a protected source path, use the [verified ZIP entry](#first-workshop-system-installation).

```sh
disktest-manage status --json
disktest-manage doctor
disktest-manage doctor --smoke --json
disktest-manage upgrade --source ./DiskTest-RELEASE-python.zip --expected-sha256 "$disktest_sha256"
disktest-manage upgrade --source ./DiskTest-RELEASE-python.zip --expected-sha256 "$disktest_sha256" --apply
disktest-manage cleanup
disktest-manage cleanup --apply
```

Doctor reports recorded ownership, interpreter, PATH shadows, pending recovery and native utility availability. `--smoke` checks the actual managed version after file validation; it never runs a disk qualification. An absent utility is reported with its name, not automatically installed. To deliberately select an older version with upgrade or setup, review the exact source and use `--allow-downgrade`. A successfully applied result includes the observed active version and transaction identifier. Preserve that identifier for rollback. The JSON result distinguishes preview, committed and unchanged results, whether changes were applied, and verified active version. The durable recovery journal remains in the selected prefix. Use `--details` for every planned file action.

For recovery, rollback or removal, use the installed manager while it is available or the exact verified extracted installer. Rollback and removal default to preview; commit explicitly with `--apply`. Keep the extracted installer available if removal or an interrupted transaction has deactivated the management command.

## Recover, roll back or uninstall

Before changing an existing installation, use its read-only status route:

```sh
python3 -I -S install.py status --prefix /chosen/disktools --product both --json
```

It reports the selected scope, recorded version, entry paths, current PATH resolution, configured interpreter/provider/advisory setting, actual file hashes and modes, managed shell block observations, and any pending transaction record. Install previews list the recorded and selected versions of each product before displaying individual file changes. An absent product is reported separately from an unmanaged or changed entry; drift or incomplete observation returns status 2. It does not create a prefix or lock, launch programs, repair files, or authorize storage operations. Because this is an unlocked snapshot, revalidate before applying changes. An ordinary account may observe readable system-scope records; inaccessible records are reported, not assumed clean. `status` refuses `--apply`.

The version inventory distinguishes the active and retained recorded version directories from unrecorded remnants. Cleanup never adopts unrecorded contents. Process observations examine normalized absolute argument paths in visible managed command lines; they cannot establish complete exclusive-use custody. Maintenance, cleanup, uninstall and transaction recovery recheck affected version references at apply under the installer lock. Finish managed work and prevent other launches during these actions; runtime launchers outside that installer lock may still start later. The installer also reports PATH discrepancies. Run `type -a disktest` in your own Bash/Zsh shell to check aliases and functions, which are not discoverable from the installer subprocess. During diagnosis use the exact displayed active entry path to avoid invoking a different installation.

### Reinstall, repair and reset

The installed manager or a verified extracted installer offers these explicit DiskTest-only maintenance actions. Use `--prefix` when working outside the installed manager. Each defaults to preview. Finish active managed work before applying changes.

```sh
disktest-manage reinstall
disktest-manage repair
disktest-manage reset
```

Reinstall selects the recorded release version and preserves existing activation preferences. It verifies the resulting entry; an unchanged installation needs no replacement. Repair restores missing active files and mode drift only where the selected source and generated bytes exactly match the recorded version and ownership manifest. If the local active source is missing or changed, use the exact verified original package with the external installer. Modified managed file contents are preserved by default. To deliberately restore those exact originally recorded file bytes from the verified source, preview repair with `--replace-modified --details`, review the listed path and before/after hashes, then apply with the same option and `--apply`. The transaction retains the actual local before-images. Changed shell startup blocks and external or unrecorded content still cannot be overwritten by repair. A missing retained historical version cannot be reconstructed from an unrelated active source. Reset restores the owned launcher defaults (no external inventory-provider binding, independent core advisory selection Auto, legacy automatic listing disabled), preserving shell activation, unrelated providers, runtime preference files, logs and other evidence. The explicit action may stage another complete copy of the same release because its launcher configuration changed. A different release must use `upgrade` or a separately deliberate install/downgrade. Add `--apply` after reviewing the exact action. Runtime settings and policy files are independently managed; this reset does not confer drive-work authority.

Recorded interpreter/provider paths are observations of configuration, not proof that those programs run or are trustworthy. File bytes and permissions are sampled together from a revalidated ordinary-file descriptor; a concurrent change, symlink, FIFO, missing entrypoint or ambiguous ownership JSON is reported as changed or unavailable. Individual file reads are limited to 64 MiB; JSON records to 8 MiB, depth 32 and 131,072 values; status examines at most 8,192 owned files and 64 shell blocks per product. There is no hard filesystem-call deadline or separate aggregate-byte limit, so this is not a guaranteed-duration operation on a stalled filesystem. An installation can change after observation.

The installer stages and hashes a complete product version before activating its entry points. It verifies installed file ownership and the actual active DiskTest version before committing. Verification failure restores prior bytes when conflict-free. Replacements are individually atomic. A journal and saved prior bytes support recovery across the multi-file sequence; this is not a universal atomic transaction. The prefix lock rejects concurrent installers. Each destination is checked again before replacement.

```sh
python3 -I -S install.py recover --prefix /chosen/disktools
python3 -I -S install.py recover --prefix /chosen/disktools --apply
python3 -I -S install.py rollback --prefix /chosen/disktools --transaction RECORDED-ID --apply
python3 -I -S install.py uninstall --product disktest --prefix /chosen/disktools
```

The apply result prints its transaction identifier. A recovery preview reads the actual pending or explicitly named journal and reports its identifier, recorded state and conflict record without writing or creating a lock. If there is no pending transaction, it reports that no recovery apply is needed. The preview is not a locked authorization; apply rechecks the named record and destinations. Recovery finalizes a completed journal or restores an interrupted change. Explicit rollback restores only files whose current bytes and permissions still match that transaction's installed result. Later edits become recorded conflicts and remain intact, with backups/journal retained for review. Resolve the named conflict before retrying recovery. An old rollback cannot clear a different pending transaction or undo the independently installed other product.

Cleanup previews removal of obsolete recorded versions, keeping the active version and its most recently staged predecessor; the transaction retains before-images. Uninstall refuses when observed managed process use is unresolved and removes only the selected product's unchanged owned files and unchanged managed shell blocks. It depends on recorded ownership, not reacquiring the source package or re-running the selected installation interpreter; the currently running manager still requires Python. Other startup text, external providers/config and unrelated files remain. Empty directories and small transaction/lock records may remain; the installer performs no blanket directory deletion. An active recovery record must be resolved before another installation.

### Explicit history purge

Preserve rollback history by default. If a named installation transaction has already been completely rolled back, `purge` can irreversibly remove just its verified history images. Use the actual transaction ID printed by the manager. The selected product(s) must match the journal, all expected images must still match their recorded hashes and modes, and the installer must have no active transaction. Unknown material, a committed rollback record, unresolved state or modified images are preserved and refused.

```sh
disktest-manage purge --transaction RECORDED-ID
disktest-manage purge --transaction RECORDED-ID --confirm-purge RECORDED-ID --apply
```

The preview lists exact file paths, hashes and byte sizes in `--json`. Purge withdraws the rolled-back history from the recoverable namespace, then removes only its direct named images. An interrupted purge can leave a `purge-pending-...` directory which status reports for review. It does not affect installed versions, other committed transaction journals, operator logs, Debug logs, preferences or qualification evidence. There is no blanket purge of runtime or workshop data.

## Exact optional download

Offline/local input is the default. Explicit acquisition uses a product tag and exact asset, never the repository-wide latest endpoint:

```sh
python3 -I -S install.py --download-tag EXACT-DISKTEST-TAG --allow-prerelease --expected-sha256 SELECTED-ARCHIVE-SHA256
python3 -I -S install.py --product lsblk-auto --download-tag adaptive-lsblk-v2.0.0
```

Replace EXACT-DISKTEST-TAG and SELECTED-ARCHIVE-SHA256 with the actual reviewed tag and archive digest. The companion example identifies its independent release. Verify the exact asset before acquisition. A prerelease tag also needs explicit `--allow-prerelease`. Drafts, missing/ambiguous assets, wrong versions and hash mismatches are refused. Network acquisition completes before destination changes. An unavailable release/network leaves the working installation intact. SHA-256 verifies bytes against the selected expected identity; an unsigned checksum is not signature authentication. Nothing is downloaded or updated at normal tool startup.

## Customize without adding an alternate runtime

For an ordinary user's source-folder wrapper, use a POSIX shell and exec the same launcher, preserving the argument vector and process/exit behavior:

```sh
#!/bin/sh
exec "$DISKTEST_PYTHON" -I -S "$DISKTEST_SOURCE" "$@"
```

Set the two variables to the absolute interpreter and extracted source launcher paths (including paths with spaces). Use the complete source folder, or set the source to the verified portable pyz. Try `--version`, `catalog steps` and synthetic inspection first. Prefer the managed `disktest` command when no special wrapper is needed; the managed installation also avoids the need for an alias. Do not elevate an untrusted or user-writable wrapper, interpreter or source tree.

For normal configuration, copy and edit `examples/disktest/preferences.example.json` and explicitly pass `--preferences-file PATH`, or use the runtime's target-free `disktest config save` and deliberate `--apply` to adopt a private profile. `disktest config reset` previews restoration of built-in runtime preference selections; repeat with `--apply` to apply it. This is distinct from `disktest-manage reset`, which resets owned launcher defaults and preserves the runtime profile and historical evidence. A reviewed policy file may add restrictions or requirements, not commands or approvals. [Settings and policy](SETTINGS_AND_POLICY.md#preferences-are-convenience-never-authority) lists each supported choice.

For program changes, edit the relevant owner in `source/disktest/` (see the [architecture guide](ARCHITECTURE.md)). Keep the launcher and source folder together, run synthetic previews and the offline suite from the checkout, and build a new versioned distribution rather than patching managed installation files. The build and verification workflow binds the modified source to its own receipt; old release evidence never qualifies edited code.


### Managed launcher compatibility and lifecycle qualification

The selected launcher owns its configuration schema. The older reviewed launcher uses legacy schema 1; the current launcher uses schema 2. Core preferences may be retained in the management manifest for a later version without claiming that a legacy launcher implements them. The disposable actual-source lifecycle rehearsal checks an older installation, current upgrade/status, repeat, rollback, selected downgrade and removal while retaining unrelated operator files. Hosted CI additionally runs the same rehearsal with an administrator-owned temporary prefix and isolated home, never the default system destination.
