# Disktest 0.4.0 — historical Python runtime

This is a recovered historical release, superseded by the current release.
The executable Python source is unchanged. This ZIP was assembled from the
retained original runtime on 2026-12-01; it is not the original complete
development/evidence archive. SHA-256 provenance is in `PROVENANCE.json`.

## Contents

- `disktest.py` — original Python source for version 0.4.0.
- `PROVENANCE.json` — source identity and recovery verification.
- `SHA256SUMS` — checksums for this runtime package.

This package intentionally contains only the runtime and recovery documentation.
Private internal company documents, captured customer/workshop disk identifiers
and original field logs are not included. No new license is asserted by this
repackaging.

## Inspect the version

Run `python3 disktest.py --version` or `python3 disktest.py --help`.
The runtime requires Python 3.8+ and Linux for actual disk procedures; applicable
native utilities must be installed separately. Use the current release for
workshop operation. Historical versions retain their original limitations and
have not been retrospectively fixed or newly qualified on hardware.

Recovery verified source bytes, recorded checksum, Python syntax and the actual
`--version` invocation. It did not rerun that release's full suite or test a disk.
