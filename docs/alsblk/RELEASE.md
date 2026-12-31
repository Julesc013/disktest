Use `alsblk --setup` to manage your installation and `alsblk --usage` to see the adaptive commands. The 2.3.0-rc.1 build is available for review on the work branch. The published stable version remains [2.2.0](https://github.com/Julesc013/disktest/releases/tag/alsblk-v2.2.0).

## Upgrade in place

Start from a verified **new** file or setup ZIP. Keep the media so you can switch back from an older release. Review the proposed scope and paths before applying the upgrade.

```sh
python3 -IBS ./alsblk.py --setup upgrade --user --dry-run
python3 -IBS ./alsblk.py --setup upgrade --user --apply
"$HOME/.local/bin/alsblk" --setup verify --user
```

For a first installation choose `install`. A healthy managed 2.2 copy upgrades directly. An original 2.1.0 installer link needs an explicit scope and matching published bytes. Upgrade retains a rollback copy before retiring that old file. Manual commands and local edits are preserved. The ZIP also runs directly with Python. The extracted `sh setup.sh upgrade --user` applies immediately.

## Short commands

Use `--about` for the alsblk version and path, `--check` for backend compatibility, `--plan 80` to explain column selection and `--probe 80` for individual widths. The earlier `--auto-*` spellings continue to work. Begin with `--plain`, `--config`, `--color`, `--timeout` or `--explain` for a snapshot, or `--live` to monitor changes.

Leading `--help`, `--version`, `--width` and `--tree` still go to native `lsblk`. Use `--auto --width 80` to fit an adaptive table or `--native` to pass every following argument directly through. The renderer avoids repeated conversions and skips formatting unseen diagnostic tables. Colours, tree defaults and the final Ctrl+C snapshot are unchanged.

[Installation and recovery](README.md) · [Compatibility and tests](README.md#reproduce-the-software-checks)
