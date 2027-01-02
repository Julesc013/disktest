# Quick start

Use one trusted local [distribution](INSTALLATION.md). The following checks are for a source directory. For the portable version replace `run.py` with the PYZ filename.

```sh
python3 -IBS run.py --version
sudo python3 -IBS run.py --inspect /dev/sdX
```

Substitute the intended whole-device name. The version must be `0.9.0-rc.28`. Inspection has no Start and requests no unmount. Confirm the disk identity, capacity, current use and health. A diagnostic file is created on the station. Check the reported tools and writer status where shown. A successful inspection is a read-only observation and grants no permission to test.

**Every order erases data, including Read.** For a dedicated disposable device only, start `sudo python3 -IBS run.py`. Select a number or type a name and press Enter. H shows mounted and protected drives. A dash means inspection only. Enter the order and brand. Check the proposed path. Press Enter at `Save test log [Y/n]` to save or N to decline. Review the [exact effects](WORKSHOP_PROCEDURE.md). Press Enter to decline. Use arrows to select and change fields, S to return to Start and C to change drive. The plain prompt offers E to re-enter order details. A new order needs a fresh approval. Use Yes only when the complete plan is authorised. See [control and recovery](RUN_RECOVERY.md) before leaving the job.

[Current operator guide](../README.md) · [Earlier guide through RC23](https://github.com/Julesc013/disktest/blob/v0.9.0-rc.23/docs/QUICKSTART.md)
