# Current native regular-file validation harness

This harness imports the delivered `disktest.py` command builders and result validators, then executes actual GNU dd, Flexible I/O Tester, e2fsprogs, wipefs and blkdiscard against newly created disposable regular files. It never enumerates a physical disk, opens a device target, creates a loop device or mounts a filesystem. Its own target contract rejects unowned/nonregular paths and additional process/file effects before execution.

From the release root:

```sh
python3 -B tests/native_08/run_native_file_checks.py --output-dir evidence/native_reproduction
```

The required native utilities must already be installed. `--tool-root /absolute/extracted/package/tree` optionally uses a privately extracted package set; it does not install tools. Do not confuse another program named `fio` with the Flexible I/O Tester; the harness checks the native version.

The result JSON and complete native terminal transcript bind the runtime, harness and executable hashes, interpreter version, exact argv, actual stdout/stderr/status, checks and unavailable features. Known unavailable asynchronous setup is reported as unavailable, never as completed coverage. The fixture directory is removed after execution.

Cases include 512/1024/2048/4096/8192-byte alignment; exact non-MiB tails; preserved bytes outside ranges; direct reads; zero writes; byte accounting; deliberate corruption; no-create guards; asynchronous read; unmounted ext4 creation/check; signature cleanup; and rejection of discard on a regular file. **File alignment and host fsync do not prove physical sector support or device-cache durability.**

Final build evidence is in `evidence/native_python38` and `evidence/native_python312`, referenced by `docs/VALIDATION_REPORT.md`. Superseded duplicate native harnesses and historical result bodies were removed from this release to keep the current evidence unambiguous.
