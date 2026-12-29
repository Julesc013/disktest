Download one file and start DiskTest from your terminal. RC20 changes how you run, install and update the program. The drive procedure, grading and physical safeguards remain those of RC19.

## Run without installing

On Linux with Python 3.8 or later, start the [portable file](https://github.com/Julesc013/disktest/releases/download/v0.9.0-rc.20/DiskTest-0.9.0-rc.20.pyz) from an ordinary account.

```sh
python3 -IBS DiskTest-0.9.0-rc.20.pyz
```

For a checkout, extracted [installer ZIP](https://github.com/Julesc013/disktest/releases/download/v0.9.0-rc.20/DiskTest-0.9.0-rc.20-python.zip) or extracted source archive, run `python3 -IBS run.py` inside the folder. The menu offers a fictional order, inventory, settings, physical selection and setup. Use `--demo` for the fictional order.

**Physical orders can erase data, including Read and Extended SMART.** Only use disposable drives on a [designated station](https://github.com/Julesc013/disktest/blob/v0.9.0-rc.20/docs/INSTALLATION.md#workshop-station-checklist). The temporary route asks permission, uses sudo and checks the local program against published release metadata online. It sets up a private copy for the session. Drive selection and approval are separate. No permanent installation is necessary. System requirements and saved evidence still apply.

## Install or update

Use the new download first if your existing setup refuses an upgrade. In the menu choose 5 for your account or 6 for the system. Review the destination and type `APPLY` to commit. No separate checksum file is required. You can also run the appropriate command directly.

```sh
python3 -IBS DiskTest-0.9.0-rc.20.pyz setup --scope system
python3 -IBS run.py setup --scope user
```

The installed command accepts `disktest setup PATH` and `disktest update PATH`. Both install the selected program and its setup together. Use `--dry-run` to preview without prompting. The old `disktest-manage` shortcut remains available.

If setup finds changed files in a different version directory, it lists them and leaves that directory in place. A changed shared launcher or an occupied destination still requires attention. Check the new installation with `disktest status` and `disktest doctor --smoke` using the selected scope. Keep your transaction ID. Rolling back to a previously edited installation restores its inconsistency.

See the [installation and recovery guide](https://github.com/Julesc013/disktest/blob/v0.9.0-rc.20/docs/INSTALLATION.md) for offline use, custom prefixes, explicit hashes and cleanup. This prerelease carries software and simulated evidence only. Physical compatibility remains unverified.
