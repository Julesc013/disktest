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

For an unextracted ZIP use `python3 -IBS ./alsblk-setup-v2.3.0.zip upgrade --user`. For a 2.1.0 installation select the scope explicitly and confirm you own the original installer link. Setup requires the unchanged published 2.1.0 file, imports it as the rollback copy and switches the command. 2.2 and newer copies use their receipt. Edited files and manual commands require inspection. An upgrade never creates a missing installation.

The extracted `sh setup.sh ACTION [OPTIONS]` accepts the same actions and flags as `alsblk --setup`. Try `sh setup.sh status --user` or `sh setup.sh upgrade --user --dry-run`. Interactive changes ask once. Enter or EOF cancels. Redirected or JSON commands preview unless given `--apply`.

**Compatibility exception.** Extracted `sh setup.sh install --user`, `sh setup.sh upgrade --user`, `sh setup.sh repair --user` and `sh setup.sh uninstall --user` apply immediately. The same applies with only a scope or none (default `--user`). Adding any further option cancels this shorthand. Use `--system` as administrator only with verified root-owned media and protected directories. From an ordinary account, the extracted `--both` option requires administrator-owned media, preflights both scopes and requests sudo only for the system step. The scopes commit separately. Use `--both` for install, upgrade or uninstall only.

## Inspect and recover

```sh
python3 -IBS ./alsblk.py --setup status --user
python3 -IBS ./alsblk.py --setup repair --user --dry-run
python3 -IBS ./alsblk.py --setup verify --user
python3 -IBS ./alsblk.py --setup rollback --user
python3 -IBS ./alsblk.py --setup recover --user
python3 -IBS ./alsblk.py --setup uninstall --user
```

Rollback exchanges the two retained releases. Use the saved new media to reverse it, especially after selecting an older program without `--setup`. After interruption check status, recover the system scope first for paired changes and verify each copy. For a missing managed link or lost execute bits, use `repair`. For a missing active or rollback program, run matching media or add `--source ./older/alsblk.py` for each missing version. Supply the exact Python file from that release. Repair checks every input against the receipt and never executes the source file or switches versions. Repeat the same command after a stopped repair. Edited files and unknown installations require inspection. Keep settings and unrelated programs in place.

For action-specific help run `python3 -IBS ./alsblk.py --setup repair --help` or `python3 -IBS ./alsblk-setup-v2.3.0.zip repair --help`. Select a single scope for repair, recovery or rollback. A downloaded file or ZIP never searches online for an upgrade.
