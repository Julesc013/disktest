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

From an ordinary technician account at the foreground terminal of a managed system installation, use `sudo /usr/local/bin/disktest` with the default prefix. The drive list shows a number beside each eligible disk. Use the arrows, a number, a listed name or path and press Enter. The `--workshop` alias opens the same selector. Use `setup` when prompted to review dedicated local adapters for this boot. The launcher rejects a direct administrator login, a portable copy, a command-line target path or scripted approval. If it refuses the order, return to the checklist. An installed status or doctor check belongs to the [management program](INSTALLATION.md#manage-an-installed-disktest).

[During an order](RUN_RECOVERY.md) · [Reports](QUALIFICATION_REPORT.md) · [Operator guides](README.md)
