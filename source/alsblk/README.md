# Adaptive LSBLK offline setup

Use a verified download on Linux with Python 3.8 or newer. Compare its SHA-256 with the published value before running it. The manifest checks internal consistency only. Use a maintained Python when available. Inventory also needs util-linux `lsblk`. Setup works offline without a device query.

Run one of these from the directory containing the file. The first two show a preview without a terminal. Add `--apply` to confirm in scripts. The extracted shell command installs immediately.

```sh
python3 -IBS alsblk-setup-v2.2.0.zip install --user
python3 -IBS alsblk.py --auto-setup install --user
sh setup.sh install --user
```

For a 2.1 installation, keep the old ZIP. Confirm ownership before using its matching `sh setup.sh uninstall --user`. The command is briefly absent. Install 2.2 and check both identity lines. If that fails, reinstall 2.1 from the retained media. A manual copy or link remains yours to manage.

The command is `~/.local/bin/alsblk`. Check `type -a alsblk` if PATH selects a different copy. Setup leaves your shell and settings alone. For system installation an administrator runs trusted media from a root-owned, protected location with `--system` and `/usr/bin/python3 -IBS`. The destination is `/usr/local/bin/alsblk`. For both scopes, prefer separate invocations. The compatibility option `sh setup.sh install --both` requires protected media and requests sudo for the system step only.

```sh
alsblk --auto-version
alsblk --auto-setup status
alsblk --auto-setup verify --user
alsblk --auto-setup rollback --user
alsblk --auto-setup recover --user
alsblk --auto-setup uninstall --user
```

Install upgrades from the new download. Rollback swaps the two retained releases. After interruption inspect status from trusted media and recover the affected scope. For a combined operation, check the system installation first. Repair missing owned files with the identical release. Keep edited files for manual inspection. For details run `python3 -IBS alsblk.py --auto-setup`.
