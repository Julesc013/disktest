# Start here: try, install and use DiskTest

DiskTest is a reviewed drive-testing workflow. It is a Linux application, not a Windows application or a firmware repair tool. Start with a simulation before choosing a real target. Most full tests are destructive; neither a simulated PASS nor a displayed drive list proves that a physical disk is safe to test.

**Scope of this guide:** published 0.9 candidate download routes plus explicitly labelled RC5 development behavior. The [releases page](https://github.com/Julesc013/disktest/releases) distinguishes stable v0.8.5 and immutable RC4 from development source at the 7 December 2026 audit. RC5 is not yet published. Choose one exact release and use its own instructions; do not assume development options exist in RC4. The [completion plan](0.9.0/rc5/COMPLETION-PLAN.md) distinguishes implemented changes from remaining requirements.

## 1. Pick one way to run it

| If you want… | Choose |
| --- | --- |
| A first try, no install, full guides and examples | Download and extract the entire source ZIP; use its `disktest.py`. |
| A portable single file | Download the release's `.pyz`; run it with Python. |
| A command on your own Linux account | Source ZIP plus its managed installer; default is your user prefix. |
| A permanent, trusted workshop install | Administrator-managed source ZIP and system installation; preview first. |
| A custom or movable installation folder | Source ZIP plus custom or portable managed prefix. |
| Python development or packaging | Local wheel in an ordinary user's virtual environment, or rebuild from the source distribution. |

Python 3.8+ and Linux are required for the current application. Prefer a security-maintained Python. No third-party Python package installation is needed for the source/pyz/managed runtime; real tests need appropriate installed storage utilities. The exact [OS and tool support](SUPPORT_MATRIX.md) and [qualification status](0.9.0/QUALIFICATION-STATUS.md) distinguish exercised combinations from unverified hosts.

### Download the actual release

Use the exact release page. For example, [RC4](https://github.com/Julesc013/disktest/releases/tag/v0.9.0-rc.4) distributes source ZIP, portable pyz, wheel, source distribution, delivery/validation manifests and checksum list. For a verified download, compare its SHA-256 with the corresponding entry in that release's `SHA256SUMS`. If downloading the whole release set, put the six listed files and checksum list together and run:

```sh
sha256sum -c SHA256SUMS
```

A matching hash verifies bytes against the selected expected value, not an independent publisher signature. Do not substitute a GitHub automatically generated source snapshot for a specifically released package when checking a release's identity.

## 2. Try it without installing or using a real disk

**Source folder:** extract the complete ZIP, including `disktest_core/` and guides. Open a terminal in that folder:

```sh
python3 -I -S disktest.py --version
python3 -I -S disktest.py --simulate sata-ssd --plan-only --no-log
python3 -I -S disktest.py --simulate sata-hdd --interactive --no-log
```

**Single portable file:** the example is RC4's actual asset name. Run it in the download directory, or replace the name with its full quoted path:

```sh
python3 -I -S DiskTest-0.9.0-rc.4.pyz --version
python3 -I -S DiskTest-0.9.0-rc.4.pyz --simulate sata-ssd --plan-only --no-log
```

The simulator announces **SIMULATION — no real device access**. The synthetic drive names, model, serial and steps are illustrative, not observed hardware. Plan-only returns without a qualification workload. `--no-log` explicitly selects no activity file for these first trials. Do not remove the simulation argument or substitute a real target to reproduce the demo.

### Walk through the interactive demo

1. Read the simulation banner and recording choice. For this example choose **None** (already selected by `--no-log`). The five file choices are None, Concise, Normal, Verbose and Debug. In RC5 development, every meaningful invocation defaults to Debug, including simulations and helpers; explicitly select None when no activity file is wanted. The screen level is independent.
2. Choose the synthetic row 1. Compare the displayed model and serial with the synthetic drive shown. In real use you must compare the actual physical label; the simulator is not a real work order.
3. Confirm the simulated identity and review the steps and work-order conditions. Pay attention to required steps and the data-erasure warning, even in simulation.
4. At **Start this procedure [No]**, select Options to see coverage, run behavior, display/recording and advanced per-step settings. Back (0) returns from a menu. Details exposes evidence and exact planned commands; Help explains the decision. Escape returns or keeps the current review; Enter does not automatically approve destructive work.
5. Return to Review. In the simulated session only, deliberately choose Yes to run it, or choose Quit and confirm to leave without a simulated workload. Read Result / Why / Next at the end. For real tests do not approve unless the effects and target are authorized.

![RC5 development synthetic review on an 80-column terminal](images/keyboard-80x24-start.png)

![RC5 development synthetic options menu](images/keyboard-80x24-options.png)

[See the actual RC5 development terminal gallery](TERMINAL_GALLERY.md) for identity, layout, work-order, fault, settings, log destination, interrupt and result frames. [Full synthetic HDD transcript](images/hdd-80x50.txt). [Verbose persistence-failure transcript](images/output-verbose-persistence.txt) and [machine-readable debug stream](images/output-debug-persistence.txt) illustrate the scope of screen modes. These are recorded demonstrations, not benchmark or physical-device results.

## 3. Install the command (optional)

The installer is always available in the extracted full source distribution. Preview is the default. On a normal non-root user account:

```sh
python3 -I -S install.py --scope user
python3 -I -S install.py --scope user --apply
"$HOME/.local/bin/disktest" --version
"$HOME/.local/bin/disktest" --simulate sata-ssd --plan-only --no-log
```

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

For an administrator-managed bench, put the verified complete source and interpreter in administrator-controlled paths (not a writable downloads directory). An administrator can preview the following, then repeat with `--apply` only if appropriate:

```sh
sudo /usr/bin/python3 -I -S install.py --scope system
```

The default system entry is `/usr/local/bin/disktest`. It is not a setuid program and installs no sudoers rules. **Do not elevate the ordinary user installation, a user-writable interpreter/source tree, shell alias or a user venv.** The workbench needs its own independently reviewed permissions, target and effects. The system preview needs a trusted path; a refusal is not an instruction to disable its trust checks.

### Python packaging route

In an ordinary user virtual environment with pip/venv installed, use the verified local release wheel. Example actual RC4 file:

```sh
python3 -m venv "$HOME/disktest-venv"
"$HOME/disktest-venv/bin/python" -m pip install --no-index --no-deps disktest-0.9.0rc4-py3-none-any.whl
"$HOME/disktest-venv/bin/disktest" --version
```

Do **not** use a global pip override or root. To rebuild the corresponding wheel from the release's source distribution without network access, with an appropriate local packaging frontend:

```sh
"$HOME/disktest-venv/bin/python" -m pip wheel --no-index --no-deps --no-build-isolation --wheel-dir ./wheelhouse disktest-0.9.0rc4.tar.gz
```

Install the resulting reviewed local wheel into the venv using the preceding pip route. The existing wheel command intentionally requires an ordinary-user venv. Missing `venv`/ensurepip is a distribution prerequisite to address, not a reason to bypass system Python ownership. The published RC4 sdist was independently rebuilt into the matching wheel in the [intake lifecycle audit](0.9.0/rc5/receipts/actual-delivery.json).

## 4. Discover what's available

The source, portable and installed entries accept the same core CLI. Substitute the entry method you chose:

```sh
disktest --version
disktest --help
disktest --doctor
disktest --doctor-json --output normal --no-log
disktest --list-scenarios
disktest catalog steps
```

Doctor queries host/tool presence and versions without selecting a target or installing software. It is not proof that a particular storage operation is safe. RC5 development reserves stdout for one JSON document when requested; debug JSONL is mutually exclusive. Use `--no-log` to keep a meaningful helper file-free when desired. Help/version never create activity files. To inspect resolved preferences without accessing a target:

```sh
disktest config show --json --no-log
disktest config validate --preferences-file PATH --json --no-log
```

**Advisory drive inventory:** RC5 development runs the common adaptive, stock or bounded kernel route after recording setup on a bare human target-selection entry. Use `--inventory auto|adaptive|stock|kernel|custom|none`; `--inventory-timeout` defaults to five seconds per advisory attempt. Custom uses a bounded literal argument list, never a shell command or elevated disk authority. Only an accounted settled attempt permits fallback; a paused or unresolved attempt cannot silently continue. Simulations use synthetic observations only. Type a visible row number or independently verified exact device reference: a blank or stale choice never guesses a drive. The listing grants no authority. See the [startup contract](0.9.0/rc5/DESIGN.md#5-startup-advisory-inventory-and-authoritative-selection) and [launcher](LAUNCHER.md).

## 5. Use the workshop procedure, and keep your evidence

Read [the actual procedure](WORKSHOP_PROCEDURE.md) and the physical acceptance criteria. A permitted real drive is not inferred from a device name. Select the intended expendable physical drive; compare model/serial, review active use/ownership, data/layout, actual work order and planned effects. A real procedure can destroy all its data. Never treat a mounted, system, uncertain or preservation-required target as eligible merely because a confirmation was offered.

The normal screen is the everyday view. Choose concise for less detail; verbose for a detailed printable record, and debug for machine-readable events. Files and display are independently selected. Complete file modes retain application/native evidence within the selected capture contract; the final report describes what did and did not happen. A saved terminal transcript can be useful even without a file, but it is not a replacement for evidence that was never captured. Logs may contain device serials, paths and other local data: inspect/redact before sharing. Nothing is uploaded automatically.

When an interactive operation is interrupted, use the displayed Resume/Quit controls. No or Enter on a pending quit confirmation should not authorize more work; ensure the worker's actual settlement and recorded coverage before reusing the bench. A saved recovery record can prepare a fresh reviewed run, not restore old permission or grant prior coverage. See [run recovery](RUN_RECOVERY.md), [diagnostics](DIAGNOSTICS_AND_LIMITS.md), and [settings](SETTINGS_AND_POLICY.md).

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

Still unsure? Use the installed/extracted version and doctor output, choose the corresponding exact release's guides, and [support matrix](SUPPORT_MATRIX.md). The current [qualification](0.9.0/QUALIFICATION-STATUS.md) and [RC5 foundation plan](0.9.0/rc5/README.md) explicitly track remaining Linux/OS/interpreter, installer, UX and evidence work.
