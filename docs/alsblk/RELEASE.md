Upgrade in place, keep a rollback copy and repair missing files with `alsblk --setup`. Run `alsblk --usage` for adaptive commands. The standalone Python file runs directly on Linux with Python 3.8 or newer and util-linux lsblk. The optional setup ZIP contains the same program and works offline.

## Upgrade in place

Start from a verified **new** file or setup ZIP. Keep the media so you can switch back from an older release. Review the proposed scope and paths before applying the upgrade.

```sh
python3 -IBS ./alsblk.py --setup upgrade --user --dry-run
python3 -IBS ./alsblk.py --setup upgrade --user --apply
"$HOME/.local/bin/alsblk" --setup verify --user
```

For a first installation choose `install`. A healthy managed 2.2 copy upgrades directly. An original 2.1.0 installer link needs an explicit scope and matching published bytes. Upgrade retains a rollback copy before retiring that old file. Manual commands and local edits are preserved. The ZIP also runs directly with Python. Use `python3 -IBS ./alsblk-setup-v2.3.0.zip upgrade --user --dry-run` to preview without extracting it.

The extracted `sh setup.sh` accepts the same actions and flags, including `status`, `verify`, `recover` and `rollback`. The short install, upgrade, repair and uninstall forms with only a scope or no options **apply immediately**. Use `sh setup.sh upgrade --user --dry-run` for a preview.

## Repair a recorded installation

Use `python3 -IBS ./alsblk.py --setup repair --user --dry-run` from a separate trusted copy. Setup restores a missing command link, lost execute bits or missing programs without changing either selected version. Supply an older release’s exact `alsblk.py` with `--source FILE` if its rollback copy is gone. Replace `--dry-run` with `--apply` after reviewing the plan. Repair never overwrites local edits. If a version switch was interrupted, run `recover` first.

A setup prompt requires all three standard streams to be terminals. For help on a single action use `alsblk --setup upgrade --help`. An installed command reports its own scope. A loose command requires an explicit choice if it detects system software.

## Short commands

Use `--about` for the alsblk version and path, `--check` for backend compatibility, `--plan 80` to explain column selection and `--probe 80` for individual widths. The earlier `--auto-*` spellings continue to work. Begin with `--plain`, `--config`, `--color`, `--timeout` or `--explain` for a snapshot, or `--live` to monitor changes.

Leading `--help`, `--version`, `--width` and `--tree` still go to native `lsblk`. Use `--auto --width 80` to fit an adaptive table or `--native` to pass every following argument directly through. The renderer avoids repeated conversions and skips formatting unseen diagnostic tables. Live mode retains a warning when it has to omit a column. Failed retries leave the previous field selection intact. Redirected warnings and explanations appear during the live session. Width reports account for the terminal limit and the reserved last column. Colours, tree defaults and the final Ctrl+C snapshot are unchanged.

[Installation and recovery](https://github.com/Julesc013/disktest/blob/alsblk-v2.3.0/docs/alsblk/README.md) · [Compatibility and tests](https://github.com/Julesc013/disktest/blob/alsblk-v2.3.0/docs/alsblk/README.md#reproduce-the-software-checks)
