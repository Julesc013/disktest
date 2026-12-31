Install, verify, roll back or remove `alsblk` offline using either download. The installed command is still a single Python program. Colour, layout, live resizing, Ctrl+C and native argument forwarding retain their 2.1 behaviour.

## Choose one download

- **alsblk.py** runs directly with `python3 alsblk.py`. For a managed installation run `python3 -IBS ./alsblk.py --auto-setup install --user`.
- **alsblk-setup-v2.2.0.zip** includes the identical program and an offline guide. Run `python3 -IBS ./alsblk-setup-v2.2.0.zip install --user` without extraction. The extracted `sh setup.sh install --user` still applies immediately.

Check the download against the SHA-256 below before running it. Use Linux and Python 3.8 or newer. A maintained interpreter is recommended. Inventory also requires util-linux `lsblk` with JSON support. Setup needs no device query, network access or DiskTest installation.

## Upgrading from 2.1

Keep the [previous download](https://github.com/Julesc013/disktest/releases/tag/alsblk-v2.1.0). A matching link alone cannot establish ownership. If you used the old installer, use its `sh setup.sh uninstall --user` first. Install the new version, then check `"$HOME/.local/bin/alsblk" --auto-version` and `alsblk --auto-setup verify --user`. The first managed install has no rollback. Preserve manual copies and see the guide for system scope.

## Managing the command

Run `alsblk --auto-setup status` to check which copy runs. Update from a newer local download. Rollback swaps the two retained versions. If interrupted, inspect status and use `recover` from trusted media. Scripted and JSON changes require `--apply`. Setup leaves shell profiles, aliases, settings and native `lsblk` alone.

[Installation, recovery and limitations](https://github.com/Julesc013/disktest/blob/alsblk-v2.2.0/docs/alsblk/README.md) · [Source](https://github.com/Julesc013/disktest/tree/alsblk-v2.2.0/source/alsblk)
