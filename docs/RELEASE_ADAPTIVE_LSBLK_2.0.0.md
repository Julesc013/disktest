# Adaptive LSBLK 2.0.0 distribution — unchanged runtime 2.0

This is an independent distribution of the existing Adaptive LSBLK 2.0 runtime. It adds explicit installation, ownership, activation, recovery and product-specific publication around the original component. The renderer, original ZIP, all 30 original members, native passthrough, configuration precedence and display behavior are unchanged.

The original `lsblk-auto-2.0.zip` remains available with SHA-256 `7f82119bb3205ba2aec1347e3e357f8c99d2eae5e7a885449b75d1fc0a32c367`. The original runtime hash is `7353784acbc85ce30788566a76e894ba18839371aa3825c3ba74110a260803ad`. The separate `Adaptive-LSBLK-2.0.0-installer.zip` contains the unchanged original archive and outer installer/documentation support. Original validation files inside the frozen archive retain their historical meaning; newly executed distribution tests are attached separately as `COMPANION_VALIDATION.json`.

Extract the installer distribution and preview:

```sh
python3 -I -S install.py --product lsblk-auto --scope user
```

Review the actions, then add `--apply`. Bash/Zsh activation is a separate per-product choice. Existing unmanaged aliases/functions and external configuration retain precedence. See `docs/INSTALLATION.md` in the installer bundle for custom/system/portable locations, rollback and independent uninstall. DiskTest is optional and is not embedded in the companion installer bundle.

The tag is `adaptive-lsblk-v2.0.0`, the package version is `2.0.0`, and the unchanged runtime continues to report `2.0` in its adaptive help. Ordinary `--version` continues to delegate to native lsblk. The companion publication explicitly retains `make_latest=false`, so it does not replace the latest DiskTest release or direct DiskTest updates toward a companion asset.

The attached qualification receipt identifies the exact source commit, input hashes, interpreter and executed methods. It covers frozen renderer regression and installer/launcher integration using synthetic fixtures, shell processes and temporary files. It does not qualify a physical drive or assert new hardware support.
