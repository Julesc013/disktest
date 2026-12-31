# Adaptive LSBLK offline setup

Use verified media on Linux with Python 3.8 or newer. Prefer a maintained interpreter. Inventory requires util-linux `lsblk` with JSON support. Setup needs no device query, network access, shell profile change or DiskTest component. A manifest checks consistency. Verify the outer file against a trusted digest before execution.

## First install

```sh
python3 -IBS ./alsblk.py --setup install --user
"$HOME/.local/bin/alsblk" --about
```

The installed program is a complete copy. Check `type -a alsblk` if your shell selects a different one. To run without installing, use `python3 ./alsblk.py` for inventory or `python3 ./alsblk.py --usage` for help.

## Upgrade without removal

Run the **new file** from outside the destination. Keep it for recovery. Replace `--dry-run` with `--apply` only after checking the preview.

```sh
python3 -IBS ./alsblk.py --setup upgrade --user --dry-run
python3 -IBS ./alsblk.py --setup upgrade --user --apply
"$HOME/.local/bin/alsblk" --setup verify --user
```

For an unextracted ZIP use `python3 -IBS ./alsblk-setup-v2.3.0-rc.1.zip upgrade --user`. For a 2.1.0 installation select the scope explicitly and confirm you own the original installer link. Setup requires the unchanged published 2.1.0 file, imports it as the rollback copy and switches the command. 2.2 and newer copies use their receipt. Edited files and manual commands require inspection. An upgrade never creates a missing installation.

Interactive changes ask once. Enter or EOF cancels. Redirected or JSON commands preview unless given `--apply`. Extracted `sh setup.sh install --user`, `sh setup.sh upgrade --user` and `sh setup.sh uninstall --user` apply immediately. Use `--system` as administrator only with verified root-owned media and protected directories. From an ordinary account, the extracted `--both` option requires administrator-owned media, preflights both scopes and requests sudo only for the system step. The scopes commit separately.

## Inspect and recover

```sh
alsblk --setup status
python3 -IBS ./alsblk.py --setup rollback --user
python3 -IBS ./alsblk.py --setup recover --user
python3 -IBS ./alsblk.py --setup uninstall --user
```

Rollback exchanges the two retained releases. Use the saved new media to reverse it, especially after selecting an older program without `--setup`. After interruption check status, recover the system scope first for paired changes and verify each copy. Reinstall identical trusted media to repair a missing owned file, link or executable bit. Keep settings and unrelated programs in place.
