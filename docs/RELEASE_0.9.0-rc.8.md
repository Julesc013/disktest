Workshop evaluation prerelease. RC 8 addresses the problems observed with installation, large-disk progress, output retention, selection and navigation in RC 7. It does not certify a particular physical drive, firmware, controller or workshop procedure. RC 7 and the latest stable release remain unchanged.

### What changed

- Full-surface write, read and compare stages use one overall progress row and a single settled coverage result. Recoverable native checkpoint extents, persistence checks and exact Debug evidence remain. A completed child command is not a completed full-device task.
- The disk picker excludes visibly mounted, mapped, read-only and uncertain disks from numbered choices. An exact device reference still receives independent admission checks. System-disk and mounted-storage conflicts explain why changing the log destination cannot make an unsafe drive eligible.
- More compact terminal prompts, one-level review navigation, retained same-drive and order drafts, richer adaptive native lsblk columns and Unicode tree rendering where supported. Returning to the same reviewed drive does not reserve another default activity file.
- The default named operator file and recovery settings are established before approved work; cancelling an unopened draft leaves the private Debug journal. Ordinary operator exports default directly to the verified invoking account's home. Verbose retains actual native commands and meaningful results; Debug remains exact and independent.
- Managed setup and upgrade now distinguish preview from applied changes and verify the installed active version before reporting commit. The local management command supports status, doctor, recovery, rollback, cleanup and recorded-ownership uninstall. Previous versions and unrelated operator files are protected by the recoverable transaction.
- Distribution labels identify each artifact without changing its canonical filename or checksum entry. The explicit source download uses Zstandard-compressed tar instead of uploading another gzip archive. GitHub still supplies its own automatic source links.

### Download and install

| Asset | Use |
| --- | --- |
| DiskTest-0.9.0-rc.8-python.zip | Complete installable source, installer and project documentation |
| DiskTest-0.9.0-rc.8.pyz | Portable Python application |
| disktest-0.9.0rc8-py3-none-any.whl | Ordinary-user Python virtual environment |
| disktest-0.9.0rc8.tar.zst | Source project for inspection or offline wheel rebuild |
| DELIVERY_MANIFEST.json | Exact delivery format, source and payload binding |
| SHA256SUMS | Verify the canonical filenames and delivered bytes |
| VALIDATION.json | Software, native disposable-file, userspace, lifecycle and terminal evidence for this source |

Use the [installation guide](https://github.com/Julesc013/disktest/blob/v0.9.0-rc.8/docs/INSTALLATION.md), verify the selected file against SHA256SUMS and review the local installer before applying it. An administrator-managed bench must use a trusted administrator-owned source and interpreter. Run the installer with the correct scope, review the preview, apply explicitly, then check the active command and management doctor. The [quick start](https://github.com/Julesc013/disktest/blob/v0.9.0-rc.8/docs/QUICKSTART.md) includes portable and ordinary-user routes.

### Workshop feedback and limitations

Run only on independently authorized targets. Ordinary qualification can erase all existing data, even where the whole-drive step is a read. Never treat a short native result, progress estimate or skipped persistence operation as PASS. Use Preserve data when that is the intended scope. Physical acceptance, operator usability on the actual bench, and stable release acceptance remain separate. Report the exact version, redacted activity/Debug evidence, target type, selected procedure and observed behavior.
