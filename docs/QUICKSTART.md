# Try, install and use DiskTest

**Historical installation reference.** For current RC14 development commands see the [application guide](../README.md). Physical testing is unavailable on this development input. The commands below describe earlier releases.

Start with a fictional drive on Linux. The demonstration takes you through drive identification, review and results without issuing device commands. A real procedure can erase data even when its longest step is a read.

**In a source folder**, run `python3 -I -S run.py --simulate sata-hdd --interactive --no-log`. **With an installed command**, run `disktest --simulate sata-hdd --interactive --no-log`. Check for **SIMULATION** before continuing. If you downloaded a single file, use the portable instructions below.

Follow the guide shipped with your chosen [release](https://github.com/Julesc013/disktest/releases). A development checkout can contain newer features. With the default settings, private diagnostic and qualifying-job records are independent of the optional human-readable file.

## 1. Pick one way to run it

| If you want… | Choose |
| --- | --- |
| A quick first try or a portable single file | Download the release's `.pyz`; run it with Python, without extraction or installation. |
| Editable Python modules, full guides, installer and test evidence | Download and extract the entire source ZIP; use its `run.py` beside `source/disktest/`. |
| A command on your own Linux account | Source ZIP plus its managed installer; default is your user prefix. |
| A permanent, trusted workshop install | Administrator-managed source ZIP and system installation; preview first. |
| A custom or movable installation folder | Source ZIP plus custom or portable managed prefix. |
| Python development or packaging | Local wheel in an ordinary user's virtual environment, or rebuild from the source distribution. |

Python 3.8+ and Linux are required for the current application. Prefer a security-maintained Python. No third-party Python package installation is needed for the source/pyz/managed runtime; real tests need appropriate installed storage utilities. The exact [OS and tool support](SUPPORT_MATRIX.md) and [qualification status](0.9.0/QUALIFICATION-STATUS.md) distinguish exercised combinations from unverified hosts.

The `.pyz` is the complete single-file Python application. The installable ZIP also carries the installer, guides, fixtures, validation tools and review records. Historical image galleries remain in Git. The ZIP, wheel and portable archive use standard DEFLATE compression and require Python with zlib support. Use either runtime route according to how much of that accompanying material you want locally. The lone `run.py` inside the source ZIP is a launcher and requires its adjacent package directory.

### Download the actual release

Use the exact release page and its filename table. Download the source ZIP, portable pyz, wheel or source distribution appropriate to your route. Verify each file against the corresponding SHA-256 in the release's `SHA256SUMS`. Put the selected downloads and checksum list in an empty folder. To check only the files you downloaded, run this command inside that folder.

```sh
sha256sum --ignore-missing -c SHA256SUMS
```

Check that the output names each file you intend to use and reports `OK` for each one. The command skips files you did not download. To verify the complete release set, use `sha256sum -c SHA256SUMS` so a missing file fails the check. A matching hash checks the selected bytes against the published list. It does not authenticate the publisher. Do not substitute a GitHub automatically generated source snapshot for a specifically released package when checking a release's identity.

## 2. Try it without installing or using a real disk

**Source folder:** extract the complete ZIP, including `source/disktest/` and guides. For example, extract into `$HOME/Tools/`, then open a terminal in the resulting `DiskTest-RELEASE-python/` folder. Replace `RELEASE` with the exact downloaded version:

```sh
python3 -I -S run.py --version
python3 -I -S run.py --simulate sata-ssd --plan-only --no-log
python3 -I -S run.py --simulate sata-hdd --interactive --no-log
```

**Single portable file:** keep the downloaded file in a folder such as `$HOME/Tools/disktest/`, or run it directly from Downloads. Open a terminal in that folder and substitute the exact downloaded filename for `DiskTest-RELEASE.pyz` below (or use its full quoted path):

```sh
python3 -I -S DiskTest-RELEASE.pyz --version
python3 -I -S DiskTest-RELEASE.pyz --simulate sata-ssd --plan-only --no-log
```

The simulator announces **SIMULATION — no real device access**. The synthetic drive names, model, serial and steps are illustrative, not observed hardware. Plan-only returns without a qualification workload. `--no-log` disables the optional operator file for these trials; private Debug remains recorded. Do not remove the simulation argument or substitute a real target to reproduce the demo.

For real bench work from the single file, follow [portable file for real work](INSTALLATION.md#portable-file-for-real-work): stage the verified archive under an administrator-owned path, check version and native tools, then enter the real interactive workflow separately.

### Walk through the interactive demo

1. Check for **SIMULATION**. The example uses `--no-log`, so the optional activity file is off. DiskTest keeps private Debug and job records.
2. Select row **1**. The fictional HDD in the first example is **SIMULATED WORKSHOP HDD**. Confirm the identity on this demonstration screen and keep the detected brand with Enter.
3. Review the proposed operations. A full zero write on the fictional drive is expected. The simulation performs no real device work. Only confirm the practice work order while the simulation banner is present.
4. At **Start this procedure [No]**, open **Details** to see commands or **Options** to explore settings. Changes to the procedure bring you back to review. Enter leaves the default at No.
5. Choose **Yes** to run the demonstration or **Quit** to leave. At the end, look for **Target** marked **SIMULATION** beside the result. A simulated PASS or FAIL applies only to the fictional drive.

**During the run**, press Ctrl+C to open the controls. Check the active stage and **Next** before deciding whether to resume. A fresh check of a suspect area and a later independent read are different operations. The progress total counts verified bytes. It can remain below the drive size while DiskTest collects final health. See [how partial reads are reported](RUN_RECOVERY.md#when-a-read-leaves-a-gap).

[Reproduce the terminal tour](TERMINAL_GALLERY.md) for identity, layout, work order, faults, settings, log destinations, interruption and results. The [archived image gallery](https://github.com/Julesc013/disktest/tree/7404865745692b8fdfa843cf026d56844852dd09/docs/images) shows earlier software and may differ from your download.

### Shorten the surface test

Keep Auto for a full pass or use [Extended surface](SURFACE.md) to choose Read, Zero write, Write + verify, SMART Long or Skip. A shortened result can earn **PASS · FAST** only when the applicable remaining evidence is complete. The rest of the procedure can still erase data. Use Ctrl+C during host work to inspect verified progress or finish at a checkpoint or cycle.

## 3. Install the command (optional)

Extract the verified `-python.zip`. The two files at the top serve different purposes. Use `run.py` to launch the application and `install.py` to install or maintain it. Keep the rest of the folder in place.

```sh
python3 -I -S install.py setup --scope user
```

Read the preview. Press Enter to cancel or type `APPLY` to confirm. After installation, check the version and preview a fictional SSD procedure.

```sh
"$HOME/.local/bin/disktest" --version
"$HOME/.local/bin/disktest" --simulate sata-ssd --plan-only --no-log
```

For scripted preview and installation, use the [separate commands](INSTALLATION.md#local-installation) and review the destination before applying the changes.

If the shell can find that path, `disktest` works directly; no alias is required. If not, the full path still works. To try the user command on the current shell's PATH:

```sh
export PATH="$HOME/.local/bin:$PATH"
command -v disktest
disktest --version
```

Only add the PATH change to your own startup/configuration if desired. The installer can optionally preview Bash or Zsh activation; ordinary installation does not edit them by default. Follow [installation and shell activation](INSTALLATION.md#select-shell-activation) for persistent choices.

Custom or portable installation uses an explicit prefix, for example:

```sh
python3 -I -S install.py --scope custom --prefix "$HOME/Scripts/disktools"
```

Add `--apply` after reviewing the preview. Its command will be at `$HOME/Scripts/disktools/bin/disktest`. Choose `--scope portable` for a complete movable prefix; the original absolute interpreter must remain available. Reinstall explicitly to select an interpreter if moving to another host. No shell alias is necessary.

For an administrator-managed bench, use the [verified ZIP entry and single confirmation in the installation guide](INSTALLATION.md#first-workshop-system-installation). Supply the actual downloaded archive and its independently reviewed release digest. The command validates and stages the selected installer before execution with the trusted system interpreter; you need no guessed internal archive path.

The default system entry is `/usr/local/bin/disktest`. It is not a setuid program and installs no sudoers rules. **Do not elevate the ordinary user installation, a user-writable interpreter/source tree, shell alias or a user venv.** The workbench needs its own independently reviewed permissions, target and effects. The system preview needs a trusted path; a refusal is not an instruction to disable its trust checks.

After applying, verify the selected active version with the absolute managed entry, then run its matching `disktest-manage doctor --smoke` (use `sudo /usr/local/bin/disktest-manage doctor --smoke` for the trusted system route). A preview that exits successfully makes no installation changes. The manager's status, upgrade, rollback, recovery, cleanup and uninstall routes are documented in [installation](INSTALLATION.md#manage-an-installed-disktest).

### Python packaging route

In an ordinary user virtual environment with pip/venv installed, use the verified local release wheel. Replace the placeholder filenames with the exact local assets for your chosen download:

```sh
python3 -m venv "$HOME/disktest-venv"
"$HOME/disktest-venv/bin/python" -m pip install --no-index --no-deps disktest-VERSION-py3-none-any.whl
"$HOME/disktest-venv/bin/disktest" --version
```

Do **not** use a global pip override or root. To rebuild the corresponding wheel from the release's source distribution without network access, with an appropriate local packaging frontend:

```sh
tar --zstd -xf disktest-VERSION.tar.zst
"$HOME/disktest-venv/bin/python" -m pip wheel --no-index --no-deps --no-build-isolation --wheel-dir ./wheelhouse ./disktest-VERSION
```

Install the resulting reviewed local wheel into the venv using the preceding pip route. The existing wheel command intentionally requires an ordinary-user venv. Missing `venv`/ensurepip is a distribution prerequisite to address, not a reason to bypass system Python ownership. The wheel/sdist build and ordinary-user lifecycle are covered by the [qualification record](0.9.0/QUALIFICATION-STATUS.md).

## 4. Discover what's available

The source, portable and installed entries accept the same core CLI. Substitute the entry method you chose:

```sh
disktest --version
disktest --help
disktest --doctor --no-log
disktest --doctor-json --output normal --no-log
disktest --list-scenarios --no-log
disktest catalog steps --no-log
```

Doctor queries host/tool presence and versions without selecting a target or installing software. It is not proof that a particular storage operation is safe. DiskTest reserves stdout for one JSON document when requested; debug JSONL is mutually exclusive. Use `--no-log` to keep a meaningful helper file-free when desired. Help/version never create activity files. To inspect resolved preferences without accessing a target (choose an unused template filename):

```sh
disktest config show --json --no-log
disktest config template --no-log > my-preferences.json
disktest config validate --preferences-file my-preferences.json --json --no-log
```

**Advisory drive inventory:** DiskTest runs the common adaptive, stock or bounded kernel route after recording setup on a bare human target-selection entry. Use `--inventory auto|adaptive|stock|kernel|custom|none`; `--inventory-timeout` defaults to five seconds per advisory attempt. Custom uses a bounded literal argument list, never a shell command or elevated disk authority. Only an accounted settled attempt permits fallback; a paused or unresolved attempt cannot silently continue. Simulations use synthetic observations only. Type a visible row number or independently verified exact device reference: a blank or stale choice never guesses a drive. The listing grants no authority. See the [startup contract](0.9.0/rc5/DESIGN.md#5-startup-advisory-inventory-and-authoritative-selection) and [launcher](LAUNCHER.md).

## 5. Use the workshop procedure, and keep your evidence

Read [the actual procedure](WORKSHOP_PROCEDURE.md) and the physical acceptance criteria. A permitted real drive is not inferred from a device name. Select the intended expendable physical drive; compare model/serial, review active use/ownership, data/layout, actual work order and planned effects. A real procedure can destroy all its data. Never treat a mounted, system, uncertain or preservation-required target as eligible merely because a confirmation was offered.

The normal screen is the everyday view. Choose concise for less detail; verbose for a detailed printable record, and debug for machine-readable events. Files and display are independently selected. Complete file modes retain application/native evidence within the selected capture contract; the final report describes what did and did not happen. A saved terminal transcript can be useful even without a file, but it is not a replacement for evidence that was never captured. Logs may contain device serials, paths and other local data: inspect/redact before sharing. Nothing is uploaded automatically.

When an interactive operation is interrupted, use the displayed Resume/Quit controls. No or Enter on a pending quit confirmation should not authorize more work; ensure the worker's actual settlement and recorded coverage before reusing the bench. Recognized settled interruptions within the same invocation can replay exact checkpoints; a saved recovery record from a stopped process can prepare a fresh reviewed run, not restore old permission or grant prior coverage. See [run recovery](RUN_RECOVERY.md), [diagnostics](DIAGNOSTICS_AND_LIMITS.md), and [settings](SETTINGS_AND_POLICY.md).

## 6. Upgrade, recover, roll back, uninstall or customize

For a managed installation, download and verify the selected replacement release, extract it fully and run **its** installer against the same scope/prefix. Preview, review, then add `--apply`. It prints a transaction ID for an applied change. Do not manually overwrite managed files from another distribution; the installer reports conflicting local edits and leaves unrelated records alone.

Example ordinary-user prefix actions from the reviewed source folder:

```sh
python3 -I -S install.py recover --scope user
python3 -I -S install.py rollback --scope user --transaction RECORDED-ID
python3 -I -S install.py uninstall --scope user --product disktest
```

These preview the actions. Substitute the actual transaction identifier and prefix where applicable; repeat the chosen command with `--apply` only after review. Recovery and rollback use saved owned files and detect intervening edits; no automatic directory deletion. If using the wheel route, install the specific earlier/later verified wheel in the same venv to change version, or run `"$HOME/disktest-venv/bin/python" -m pip uninstall disktest` to remove that package. Pip is not the managed installer's transaction system. Portable source/pyz use has no managed product to uninstall; retain/delete your own files separately from recorded work.

Custom ordinary-user wrappers can use a literal POSIX `exec` with explicit full paths and `"$@"`. See [customization](INSTALLATION.md#customize-without-adding-an-alternate-runtime) for a tested form, and the [preferences and policy guide](SETTINGS_AND_POLICY.md) for data-only configuration. Edit authored source in the [actual module owner](ARCHITECTURE.md) and test a distinct custom build; do not copy untracked edits into a qualified managed release or claim original release evidence for them.

Still unsure? Use the installed/extracted version and doctor output, choose the corresponding exact release's guides, and [support matrix](SUPPORT_MATRIX.md). The [qualification](0.9.0/QUALIFICATION-STATUS.md) and [roadmap](ROADMAP.md) distinguish tested software from outstanding physical, operator and platform claims.
