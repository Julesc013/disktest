# Open DiskTest

Use a Linux terminal and the [verified distribution](INSTALLATION.md). For a first run, try the [fictional order](QUICKSTART.md). An account with an installed command can replace `python3 -IBS run.py` in these ordinary examples with `disktest`.

| Task | From the extracted installer folder |
| --- | --- |
| Check the build | `python3 -IBS run.py --version` |
| See the available arguments | `python3 -IBS run.py --help` |
| Practise the interactive procedure | `python3 -IBS run.py --demo` |
| Print a fictional zero pass report | `python3 -IBS run.py --scripted write --report` |
| Inspect Linux metadata only | `python3 -IBS run.py --inventory` |
| Inspect preferences | `python3 -IBS run.py --settings` |

A rehearsal uses fictional hardware and a private file. Inventory can list a disk that is ineligible for testing. Neither accepts a physical target to qualify.

## Start a physical order

**Data on the selected disk can be lost with any long operation.** Use only an authorised disposable target. Follow the [station checklist](INSTALLATION.md#workshop-station-checklist) and [workshop procedure](WORKSHOP_PROCEDURE.md).

Use the ordinary technician account at a foreground terminal. Choose the entry that matches the verified copy.

- **Already installed system copy.** With the default prefix use `sudo /usr/local/bin/disktest`. Use the [management program](INSTALLATION.md#manage-an-installed-disktest) for installed status and doctor checks.
- **Uninstalled RC20 source, extracted installer or portable file.** Open the [ordinary menu](INSTALLATION.md#use-the-menu-or-a-command) and choose 1 or request `--workshop` from the ordinary entry. Confirm the temporary supervised copy. This route requires the unmodified released files, online release verification, sudo, `/usr/bin/python3` and an executable temporary filesystem. It leaves no permanent installation. An offline menu or successful rehearsal does not test that handoff.

The picker numbers only eligible disks. Use arrows, a number or a listed name or path and press Enter to inspect. On an incomplete scan no target can be chosen. Read the station reason before using Refresh. If prompted, use `setup` to review dedicated local adapters for this boot. Selection never approves an order. Do not launch an unverified download directly as administrator or supply a scripted target or approval.

[During an order](RUN_RECOVERY.md) · [Reports](QUALIFICATION_REPORT.md) · [Operator guides](README.md)
