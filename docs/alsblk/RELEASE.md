Watch a Linux block-device inventory with `alsblk --live`. Press **Ctrl+C** to leave one complete, freshly collected table in your terminal history. A tall inventory is clipped only while live. Resizing redraws from the current snapshot without waiting for another device query.

## Choose one download

- **alsblk.py** runs directly with `python3 alsblk.py`. It needs Linux, Python 3.8 or newer and util-linux `lsblk` with JSON support.
- **alsblk-setup-v2.1.0.zip** contains the identical program and `setup.sh`. Extract it and run `sh setup.sh install --user`, `sudo sh setup.sh install --system` or `sh setup.sh install --both`. Replace `install` with `uninstall` for removal.

The command is `alsblk`. Setup leaves `lsblk`, your shell profiles and DiskTest alone. If you want an interactive alias, use `alias lsblk=alsblk`. Native flags such as `-f` and `--json` pass through. Run `alsblk --auto-help` for adaptive options.

## Reading a changing inventory

Device names are bold on supported terminals. Newly observed whole disks pulse in reverse video three times over three seconds. Choose `--arrival steady` or `--arrival off` to stop pulsing. Use `alsblk --live --color auto` for cyan mount locations and yellow read-only flags, or `--plain` to remove all emphasis. The default column selection and 38-field layout remain compatible with 2.0.

Live mode requires a terminal that honours alternate-screen switching. Redirected snapshots stay plain. The last query has a 400 ms budget, or less with a shorter timeout. If the backend stalls, a warning identifies the last successful snapshot or reports that no inventory was available. Ctrl+C returns status 130.

[Installation, configuration and limitations](https://github.com/Julesc013/disktest/blob/alsblk-v2.1.0/docs/alsblk/README.md) · [Source](https://github.com/Julesc013/disktest/tree/alsblk-v2.1.0/source/alsblk)
