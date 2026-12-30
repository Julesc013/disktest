# Install DiskTest on Linux

[Quick start](QUICKSTART.md) · [Supported devices](SUPPORT_MATRIX.md) · [Workshop checklist](#workshop-station-checklist) · [Manage or remove](#manage-an-installed-disktest)

## Choose a distribution

Download **one** file from the [official release](https://github.com/Julesc013/disktest/releases/tag/v0.9.0-rc.23). Start it as your ordinary account. For a repository checkout or an extracted download use `python3 -IBS run.py`. For the single portable file use `python3 -IBS DiskTest-0.9.0-rc.23.pyz`. No separate checksum is required. Only run code from a source you trust. Embedded checks detect damage but cannot identify the publisher on their own.

| File | Entry point | Intended use |
| --- | --- | --- |
| `DiskTest-0.9.0-rc.23-python.zip` | Extract the folder and run `python3 -IBS run.py`. | Program, setup, guides and test tools. |
| `DiskTest-0.9.0-rc.23.pyz` | `python3 -IBS DiskTest-0.9.0-rc.23.pyz` | Single-file program with setup included. |
| `disktest-0.9.0rc23-py3-none-any.whl` | From an ordinary virtual environment use `python -m pip install --no-index --no-deps disktest-0.9.0rc23-py3-none-any.whl`. | Python environment with a `disktest` command. |
| `disktest-0.9.0rc23.tar.zst` | Extract the folder and run `python3 -IBS run.py`. | Source, setup and wheel build backend. |

Start with the [offline walkthrough](QUICKSTART.md#try-a-fictional-drive). The application needs Python 3.8 or later. Check the [qualification matrix](PERFORMANCE.md#software-environments) for software coverage. Version and help perform no order. Ordinary runs and inventory can retain private diagnostics.

## Use the menu or a command

Choose 2 for a fictional drive, 3 for inventory or 4 for settings. These choices work without installation or sudo. Use 5 to install or update the user copy or 6 for the system copy. Setup shows the scope and versions. Type `APPLY` to commit or press Enter to cancel. For a preview without prompts use `--dry-run`. For scripts use `--non-interactive` and add `--apply` only when ready to commit.

The automatic administrator handoff is for the menu and the plain interactive `setup` or `update` command with the system scope. For extra options such as a custom prefix, an explicit pin or an unattended system preview, use the [administrator installer](#first-workshop-system-installation) or an existing trusted system command. The source tarball also carries an extra generated build record. Switching between that and the other formats can retain two directories for the same version.

For a physical order choose 1 on a [dedicated technician station](#workshop-station-checklist) or append `--workshop`. Confirm the temporary station request. The isolated system interpreter checks the selected application and setup files against the official release metadata over HTTPS. It creates and verifies a private copy under a temporary prefix, runs the usual supervised picker and removes the copy on normal exit. Private job state and diagnostics remain in their normal storage. A hard power loss can leave a temporary directory. No permanent installation, updater or PATH change is required.

**Read and Extended SMART can erase data.** Administrator authority, target checks and explicit order approval are still required. Both temporary physical use and the menu's system setup require an interactive Linux terminal, sudo, /usr/bin/python3 and an online connection for release metadata. A modified checkout cannot enter that route. The temporary prefix needs an executable /tmp filesystem. If local policy forbids that, choose permanent system setup. For offline station work use the administrator-controlled installation option below. Ordinary local installation from the new portable and installer ZIP works offline.

## Upgrade a workshop station

Finish any running orders first. If an older installer refuses your update, run the **new** release from the download directory, even when the old command still works. Use the same command for a first installation. This checks published metadata, shows the system plan and asks before changing the installed prefix.

```sh
python3 -IBS DiskTest-0.9.0-rc.23.pyz setup --scope system
```

For source or the extracted installer, substitute `run.py` for the file name. Choose `--scope user` for your own account. Setup installs both the launcher and installer supplied by the selected release. The compatibility command `disktest-manage` still uses the same installer.

If files have changed inside an older version, the new installer reports the paths, leaves that directory untouched and marks it `modified-preserved`. This works even if the old version declaration is inconsistent. The new installation checks its own files and launchers. A changed shared wrapper, a modified destination with the same identity or an unresolved transaction still needs attention. Do not run cleanup or repair just to upgrade. Rolling back to an edited tree brings back the old inconsistency.

From an installed RC23 choose one input. `setup` and `update` share the same preview and confirmation. `upgrade` retains its existing preview default and requires a prior installation.

```sh
sudo /usr/local/bin/disktest setup v0.9.0-rc.23
sudo /usr/local/bin/disktest update "$HOME/Downloads/DiskTest-0.9.0-rc.23.pyz"
sudo /usr/local/bin/disktest upgrade "$HOME/Downloads/DiskTest-0.9.0-rc.23-python.zip" --apply
```

| Selected input | How setup handles it |
| --- | --- |
| Exact version, with or without `v` | Fetches that release and checks the installer ZIP against the published size and digest. Naming an RC explicitly selects a prerelease. |
| Full `-python.zip` | Reads the embedded manifest and checks the files. A system install from an ordinary account’s download verifies the selected ZIP against the published asset online. |
| Repository ZIP | Reads only installation inputs. For a user-owned download on a system install, the installed files must match the named published release. A moving branch may differ. |
| Extracted folder | Uses the local installer inputs. System sources must be under administrator control. A release folder retains its package metadata. |
| Portable `.pyz` | RC23 includes its setup inputs and integrity records. A system install from an ordinary account's download verifies the file online. Earlier portable files need the matching release ZIP fetched automatically. |

You do not need to find or supply a checksum for these commands. Setup ignores old checksum files next to a download. An explicit `--expected-sha256` always has to match the selected archive. A repository snapshot and a release ZIP have different bytes, even at the same source revision. Refusal leaves the current version active. For a deliberate downgrade, use `upgrade` with the exact older version and `--allow-downgrade`. Preview first. Older versions restore their own installer and command syntax.

## First workshop system installation

The menu or the preceding one-line command is the usual route. This alternative for administrators fetches the tagged installer, checks its identity, then obtains the selected official release. It also upgrades existing system copies in `/usr/local`.

```sh
sudo /usr/bin/python3 -IBS -c '
from hashlib import sha256
from pathlib import Path
import subprocess, sys, tempfile, urllib.request
url = "https://raw.githubusercontent.com/Julesc013/disktest/v0.9.0-rc.23/install.py"
with urllib.request.urlopen(url, timeout=45) as response:
    data = response.read(1048576)
if sha256(data).hexdigest() != "601ec90aa122b834988cce4760d68791af769b5210977acdc7b3ee47252d8896":
    sys.exit("Installer download differs from the selected release.")
with tempfile.TemporaryDirectory(dir="/tmp") as directory:
    setup = Path(directory) / "install.py"
    setup.write_bytes(data)
    sys.exit(subprocess.call([sys.executable, "-IBS", str(setup), "setup", *sys.argv[1:], "--scope", "system"]))
' v0.9.0-rc.23
```

To use a downloaded release instead, replace only the final `v0.9.0-rc.23` argument with the quoted absolute ZIP path. Review `/usr/local`, system storage and the selected version. Type `APPLY`. Check the active version and status before opening the picker.

```sh
/usr/local/bin/disktest --version
sudo /usr/local/bin/disktest status
sudo /usr/local/bin/disktest
```

Leave the RPC service mounted. In the drive list, `setup` designates adapters for the current boot. The shell command `disktest setup` manages the installed software.

<details>
<summary>Offline option with an independently verified release ZIP</summary>

For this optional offline administrator route, use the full installer ZIP and an independently trusted SHA-256 value. You can copy the value from the published asset metadata. Do not elevate code directly in a user-writable download folder.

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

Interactive setup displays a preview and asks for `APPLY`. In noninteractive use, preview is the default. An explicit `--apply` commits the installation. To use the same verified bytes for a system upgrade or repair, substitute the appropriate installer action, inspect its preview and then repeat with `--apply`. Setup leaves the original download in place. It does not install host packages, enrol hardware, change a drive or install the independent companion.

</details>

## Workshop station checklist

The default system prefix is `/usr/local`. Check the installed version and selected scope. A status or smoke check cannot qualify the hardware.

```sh
/usr/local/bin/disktest --version
sudo /usr/local/bin/disktest status --json
sudo /usr/local/bin/disktest doctor --smoke --json
```

- Use a dedicated Linux station with a verified managed system installation and isolated system interpreter. The device guard requires a supported little-endian 64-bit host, the initial PID, user and cgroup namespaces, host procfs, a complete cgroup v2 hierarchy and `libbpf.so.1`. The virtual station uses the `libbpf1` package. Missing prerequisites prevent approval.
- The administrator must verify the local initiators and designate them for the current boot. On a dedicated station, the person authorised to run the physical launcher can create this initial list from the selector. Limit that permission to people authorised to designate adapters. The device owner holds a private directory `/run/disktest` with mode `0700` and a single-link regular file `/run/disktest/initiators` with mode `0600`. Each line contains one approved **local initiator** address, `naa.5` followed by exactly 15 lowercase hexadecimal digits and a newline. The file is at most 4,096 bytes. No duplicates, wildcards or target paths are accepted. The installer does not select adapters.
- Keep unmanaged writers, additional initiators and other management access off the target for the entire order. Designation describes the permitted connection. It does not establish exclusive access. Confirm that mounts, peer identities and users can be observed. Keep the evidence and operator directories private, writable and away from the target.
- Review [supported attachments and exclusions](SUPPORT_MATRIX.md). A missing drive can reflect the host, an unidentified peer or an unsupported path. Use Hidden and Refresh. Leave a conflicting order unapproved.

**Every qualification can overwrite data.** On an authorised station an ordinary technician uses a foreground terminal and the installed system launcher alone with `sudo /usr/local/bin/disktest`. Confirm the physical label and every proposed effect before approving anything. There is no target path argument. The earlier `--workshop` spelling remains available. A plain unprivileged command gives launch guidance. Use `--demo` to rehearse.

When the list is absent and DiskTest can identify local connections, type `setup` at **Select drive**. Match the local addresses and attached paths to the dedicated adapters. Enter the approved numbers separated by spaces or press Enter to cancel. DiskTest checks the connections again, saves the list for this boot and scans again. It never replaces an existing policy. No order starts during setup. If no drive qualifies, read the exclusions. Use `refresh` after addressing the cause or `exit` to leave.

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

System installation uses an explicitly elevated invocation and defaults to `/usr/local`. The installer verifies administrator-controlled destination/interpreter paths. It adds no setuid helper, sudoers entry, package manager or startup updater. The optional external listing belongs to the ordinary interactive launcher. An elevated launcher skips it. The workshop selector checks its own device evidence. Direct administrator login cannot open a workshop order. Use the [station checklist](#workshop-station-checklist) for the installed command.

Existing unrelated files at managed destinations are conflicts, even if their bytes happen to match. Choose another prefix or deliberately resolve the conflict yourself. A symlink destination is refused; select its explicit real path. Existing managed files with changed bytes or permissions are preserved and reported. Updating does not silently overwrite local edits.

## Install the independent companion

For [Adaptive LSBLK 2.1](alsblk/README.md), run `python3 alsblk.py` directly or extract its setup ZIP and run `sh setup.sh install --user`. Choose `--system` as root or `--both` as an ordinary user with sudo. The current command is `alsblk` and aliases are optional. DiskTest setup has no role in this installation.

### Historical 2.0.0 support

The original companion remains available through the 2.0.0 archive.

```sh
python3 -I -S install.py --product lsblk-auto --lsblk-package /downloads/lsblk-auto-2.0.zip
python3 -I -S install.py --product both --lsblk-package /downloads/lsblk-auto-2.0.zip
```

Add `--apply` only to perform the displayed installation. The companion distribution is **2.0.0**, containing unchanged runtime **2.0**. The original ZIP and its 30 members are preserved exactly in a dedicated original directory. Installer support and ownership metadata remain outside that directory. Native `--version` retains the original native lsblk behavior; `--auto-help` displays the adaptive wrapper's help.

DiskTest installation, update, rollback or uninstall never updates or removes Adaptive LSBLK. Each product has its own manifest, entry point and support files. The shared lock/journal coordinates changes; it is not a dependency on an optional renderer. No selected companion action changes its original argument/config precedence, column layout, width behavior, native passthrough or live mode.

## Select shell activation for DiskTest and the original 2.0.0 package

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

Use `disktest` when installed or `python3 -IBS install.py` from a trusted extracted release. Both use the same actions. The installed command fixes the destination to its own prefix. For a different destination use the standalone installer with `--prefix`. The examples below assume an ordinary personal installation. For the workshop use `sudo /usr/local/bin/disktest`.

```sh
disktest status --json
disktest doctor --smoke
disktest upgrade ./DiskTest-0.9.0-rc.23-python.zip
disktest upgrade ./DiskTest-0.9.0-rc.23-python.zip --apply
disktest rollback --transaction RECORDED-ID
disktest repair
disktest cleanup
disktest uninstall
```

Only the line with `--apply` makes changes. Inspect the preview before repeating a maintenance action with `--apply`. Keep the transaction identifier for rollback. If the main command is missing, use `disktest-manage` or a verified standalone installer. A damaged installation can require the original source.

Doctor reports recorded ownership, interpreter, PATH shadows, pending recovery and native utility availability. `--smoke` checks the actual managed version after file validation; it never runs a disk qualification. An absent utility is reported with its name, not automatically installed. To deliberately select an older version with upgrade or setup, review the exact source and use `--allow-downgrade`. A successfully applied result includes the observed active version and transaction identifier. Preserve that identifier for rollback. The JSON result distinguishes preview, committed and unchanged results, whether changes were applied, and verified active version. The durable recovery journal remains in the selected prefix. Use `--details` for every planned file action.

For recovery, rollback or removal, use the installed manager while it is available or the exact verified extracted installer. Rollback and removal default to preview; commit explicitly with `--apply`. Keep the extracted installer available if removal or an interrupted transaction has deactivated the management command.

## Recover, roll back or uninstall

Before changing an existing installation, use its read-only status route:

```sh
python3 -I -S install.py status --prefix /chosen/disktools --product both --json
```

It reports the selected scope, recorded version, entry paths, current PATH resolution, configured interpreter/provider/advisory setting, actual file hashes and modes, managed shell block observations, and any pending transaction record. Install previews list the recorded and selected versions of each product before displaying individual file changes. An absent product is reported separately from an unmanaged or changed entry; drift or incomplete observation returns status 2. It does not create a prefix or lock, launch programs, repair files, or authorize storage operations. Because this is an unlocked snapshot, revalidate before applying changes. An ordinary account may observe readable system-scope records; inaccessible records are reported, not assumed clean. `status` refuses `--apply`.

The version inventory distinguishes active, retained, modified-preserved and unrecorded directories. Modified-preserved records are informational and excluded from cleanup and uninstall. Cleanup never adopts unrecorded contents. Process observations examine normalized absolute argument paths in visible managed command lines; they cannot establish complete exclusive-use custody. Maintenance, cleanup, uninstall and transaction recovery recheck affected version references at apply under the installer lock. Finish managed work and prevent other launches during these actions; runtime launchers outside that installer lock may still start later. The installer also reports PATH discrepancies. Run `type -a disktest` in your own Bash/Zsh shell to check aliases and functions, which are not discoverable from the installer subprocess. During diagnosis use the exact displayed active entry path to avoid invoking a different installation.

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

Select a product release directly. Normal tool startup never downloads an update.

```sh
python3 -IBS install.py setup v0.9.0-rc.23 --scope user
```

The longer `--download-tag` spelling requires `--allow-prerelease` for an RC. Drafts, missing or ambiguous assets, wrong versions, explicit pin mismatches and missing or invalid published digests are refused before installation. An unsigned digest checks byte identity. Publisher authentication still depends on the selected repository and delivery channel.

## Customize without adding an alternate runtime

Use `disktest --settings --edit --preview` to inspect choices. Run `disktest --settings --edit` to save an explicit change. See [settings and policy](SETTINGS_AND_POLICY.md) for the installed preferences and the read-only policy example. Existing operator files and diagnostics remain independent of the managed application. Keep the full verified installer for rollback and recovery.
