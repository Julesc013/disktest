# Run and maintain DiskTest offline

## Choose a distribution

Use one trusted local copy. No account, network, package manager, separate hash file or other DiskTest product is required. RC26 is a candidate for supervised evaluation. Check the exact file before elevating. Running a download executes its code even when the first action is verification. Use a separate trusted program or copy for independent checks.

| Copy | First command | What happens |
| --- | --- | --- |
| Portable PYZ | `python3 -IBS DiskTest-0.9.0-rc.26.pyz --version` | Runs the application directly. Add maintenance verbs in place of `--version`. |
| Extracted source ZIP or checkout | `python3 -IBS run.py --version` | Uses local source. No build or Git metadata needed. |
| Setup ZIP | `python3 -IBS DiskTest-0.9.0-rc.26-setup.zip --user --dry-run` | Starts setup. To run loose, extract and use the included `disktest.pyz`. |
| Managed installation | `/usr/local/bin/disktest --version` | Checks the selected application at this prefix. Use the actual path for a different scope. |

Expect `DiskTest 0.9.0-rc.26` for the application and `DiskTest setup 1.0.0` for `setup --version`. Use `--inspect` with the application for a named read-only inspection. **Both Read and Zero orders can erase data.** A setup command cannot approve an order. An older alias or a stale shell command may still select an unrelated program. Verify the absolute path, including when switching accounts.

## Workshop station checklist

- Use a dedicated Linux station with kernel disk sequence support, sysfs, procfs, permission to create a private mount namespace and ext4. Prepare Python 3.11–3.14, GNU coreutils including dd, util-linux including mount, umount and blkid, and e2fsprogs from trusted media. The installed command uses `/usr/bin/python3`. A loose copy uses the chosen interpreter.
- Install smartmontools for health. The additional read-only probes come from sg3-utils, nvme-cli and mmc-utils. Missing telemetry is reported and can require a separate decision. No test utility is needed to inspect a software package.
- Establish exclusive ownership and identify live OS storage, alternate paths, remote users and automounters independently. Use the supplied native tools. A substitute writer that forks or detaches is outside the supported station configuration.
- Keep software, current directory, logs and scratch storage away from the target. Use only trusted administrator-controlled code when running with privilege. An application installed under a personal account is unsuitable for privileged use when that account can edit it.
- Full guidance is in the [operator guide](https://github.com/Julesc013/disktest/blob/dev/README.md), [procedure](https://github.com/Julesc013/disktest/blob/dev/docs/WORKSHOP_PROCEDURE.md) and [support limits](https://github.com/Julesc013/disktest/blob/dev/docs/SUPPORT_MATRIX.md).

## First installation or upgrade

Choose one scope. A source checkout, PYZ or setup ZIP can install itself. The first command below previews. The second presents a self-contained interactive review, including the proposed change, before it asks for confirmation. There is no required preview step.

```sh
python3 -IBS run.py setup --user --dry-run
python3 -IBS run.py setup --user
"$HOME/.local/bin/disktest" status
"$HOME/.local/bin/disktest" doctor --smoke
```

| Scope | How to select it |
| --- | --- |
| Personal | `--user` selects `~/.local`. This is the ordinary loose default unless a managed system copy is detected. |
| System | From trusted administrator-controlled media use `sudo python3 -IBS run.py setup --system` for `/usr/local`. DiskTest never invokes sudo itself. |
| Custom | `--prefix DIR` chooses an owned directory. A scope with an explicit prefix uses that directory. A system change still requires administrator authority. |
| Movable | `--portable DIR` or `--scope portable --prefix DIR`. Move the whole prefix together with no order or change in progress. Run the command by its new absolute path. |

The installed entry defaults to its own prefix. A loose administrative invocation needs an explicit destination. Select a separate prefix for historical, distribution-owned, edited or ambiguous commands. There is no automatic takeover or migration. The old top-level `install.py` in a full checkout belongs to earlier distributions and the independent companion.

`setup`, `install`, `update` and `upgrade` use the same planner. Give an installed command one local source as a positional argument or with `--source PATH`. Accepted sources include an extracted product directory, full repository directory, repository source ZIP with one root, curated source ZIP, PYZ and setup ZIP. Use a writable private temporary directory for the setup ZIP. The running loose PYZ needs no extraction. A managed prefix requires ordinary executable Unix storage with local locking, durable writes and atomic rename. Setup creates new directories without group or public write access and respects a stricter creation mask. It leaves existing permissions unchanged. For a shared system command, use a trusted administrator environment with a standard mask such as 022 and a traversable prefix. Confirm the absolute command works as the intended technician as well as the installer. A restrictive mask such as 077 may leave new directories accessible only to the owner.

**Upgrading across layouts.** Start with the trusted incoming copy. For example, after locating the existing installation, run `python3 -IBS ./new.pyz setup --prefix /path/to/existing/prefix` using the actual local file and original destination. Check the application and setup versions in the preview. After approval run that prefix’s `bin/disktest doctor --smoke`, then exercise the feature you need without approving a physical order. The smoke check runs the two version commands only.

An older installer can report “Incompatible DiskTest inventory” or a missing source root for a newer format. The RC26 reader accepts the original PYZ and setup ZIP layout, but refuses the nested source tree. A new module can also change the portable inventory. Do not use `--force` or `--verify off` to resolve a layout mismatch. Use setup from the complete incoming distribution. If that also fails, keep the old installation and inspect the reported conflict before choosing another prefix.

Keep one complete source layout. DiskTest setup now lives in `source/disktest/setup/`. This development reader also accepts a matching earlier inventory at `source/disktest_setup/`. Avoid combining the two. Extra code or data in these packages blocks source installation to prevent silent omissions. Keep local notes and editor backups outside them. Package README.md files and Python bytecode caches are ignored.

## Inspect and change one selection

The examples use an installed command by absolute path. Supply a trusted compatible local file where indicated. A software change defaults to No. Enter or EOF leaves a preview unapproved. Redirected, JSON and non-interactive invocations only preview changes unless explicitly given `--apply` or `--yes`. Use `--dry-run` for a read-only plan. `--offline` makes the default explicit. There is no online resolver.

```sh
"$HOME/.local/bin/disktest" status --json
"$HOME/.local/bin/disktest" versions
"$HOME/.local/bin/disktest" verify
"$HOME/.local/bin/disktest" compare ./candidate.pyz
"$HOME/.local/bin/disktest" update ./candidate.pyz
"$HOME/.local/bin/disktest" update ./candidate.pyz --setup-only
"$HOME/.local/bin/disktest" rollback --setup-only
"$HOME/.local/bin/disktest" rollback
```

- `status` and `versions` report the selected application and setup provider, previous choices, inventory, observed drift and PATH result. Shell functions and aliases are external. `verify` checks installed selection integrity. `verify SOURCE` checks a local package. `compare SOURCE` compares the proposed application identity with the active one. `doctor` reports utility discovery. `doctor --smoke` also executes both version commands.
- An intact exact repeat is unchanged. A full update normally changes both roles. A setup-only update selects a compatible provider while preserving the application and its rollback. Reinstalling the same intact app retains its intact provider. Rollback switches recorded choices, requiring intact instances. Use `--allow-downgrade` to deliberately select older software, or `--force` to select different bytes at the same version.
- A local build may be unverified. `--verify auto` uses supplied pins, a matching local SHA256SUMS entry and available manifest checks. `--verify required` needs an independently trusted `--expected-sha256 HEX`. For an archive the pin names the whole selected file. For a directory it names the canonical PYZ. For an extracted setup entry the default is its enclosed program. A matching embedded digest alone cannot identify the publisher.
- `--verify off` skips optional consistency checks. Explicit pins and required structure still apply. A mismatch stops the operation. A deliberate exception outside required mode takes both `--force` and `--accept-mismatch OBSERVED_SHA256`. The exception stays visible in the receipt for a newly installed instance. The setup ZIP also checks its embedded program before executing it. No option grants privilege, changes ownership rules or authorises a drive operation.

## Recovery and removal

Use a trusted loose copy when the installed command is missing or broken. Keep the same scope or explicit prefix on every command. For a user installation, for example, run `python3 -IBS run.py status --user`.

**Keep the exact matching media for each selected version.** After a setup-only update, the two roles may differ. If a newer installer cannot read the damaged app’s original PYZ, use the trusted original copy’s own repair command. For example, `python3 -IBS ./original.pyz repair ./original.pyz --prefix /path/to/existing/prefix` previews or asks for approval. Check the version, destination and proposed repair. Use a provider compatible with that installation’s state. Never substitute an upgrade for a missing exact copy.

| Observation | Next action |
| --- | --- |
| Busy or changed since review | Wait for the active order or other change to finish. Reinspect and request a fresh plan. |
| Interrupted change | Use `recover` from loose media. Before commit it restores the prior selection. After commit it completes recorded removals. Repeat to check convergence. If files contradict the journal, preserve the prefix and investigate. |
| Missing owned command | Use `repair` from matching media. An edited or foreign command is preserved. Choose a separate prefix if ownership is uncertain. |
| Selected payload changed | Use `repair SOURCE` with exact local bytes for the named ID. If both roles differ and are damaged, repair each with its own matching source. Check the final `doctor --smoke`. |
| Remove older versions | Use `versions --pin ID` or `--unpin ID`, then review `cleanup`. Current, previous, pinned and changed instances survive cleanup. Reported net bytes compare managed regular file lengths before and after. Negative values mean growth. |
| Remove this installation | Review `uninstall`. This removes the managed command, selection and unchanged owned versions including pins. Edited directories are set aside under `share/disktest/preserved`. The small prefix lock and owner marker remain for reuse. Logs, orders and unrelated files are outside cleanup. To remove a loose copy, remove just that copy. |

Maintenance returns 0 for a successful read, preview, cancellation, unchanged result or completed change. Inspect the `outcome` field when scripting. Codes 1, 2, 3, 4, 5 and 130 mean execution failure, invalid arguments, policy or integrity issue, conflict, recovery needed and interruption respectively. Check the actual diagnostic. Software recovery never resumes an interrupted drive test.

## Install the independent companion

Adaptive LSBLK is optional. Its [original 2.0.0 archive](https://github.com/Julesc013/disktest/tree/dev/releases/alsblk/2.0.0) remains separate. In a full checkout the legacy preview is `python3 -IBS install.py --product lsblk-auto --lsblk-package releases/alsblk/2.0.0/lsblk-auto-2.0.zip`. DiskTest setup has no ownership of this application or DiskTwin.
