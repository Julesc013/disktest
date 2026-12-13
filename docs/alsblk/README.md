# Adaptive LSBLK

The independent `lsblk-auto` renderer lives in `source/alsblk/` alongside its example configuration. DiskTest can use an existing provider and will leave its configuration and ownership intact. The integrated installer supports an explicit local archive. See `docs/INSTALLATION.md` for installation and removal.

The original release is `releases/alsblk/2.0.0/lsblk-auto-2.0.zip` with SHA-256 `7f82119bb3205ba2aec1347e3e357f8c99d2eae5e7a885449b75d1fc0a32c367`. The adjacent catalogue lists the hashes and lengths of all 30 original members, including `README.md`, `docs/NOTES.md`, compatibility reports, validation records and original tests. Extract into an empty temporary directory to reproduce that layout. Preserve the archive, catalogue and existing tag `adaptive-lsblk-v2.0.0`. The package version is 2.0.0 and the runtime version is 2.0. A future renderer change needs its own version. Keep DiskTest's latest-release pointer independent.

From a clean checkout run the following checks. Write outputs outside the checkout.

```sh
python3 -B tools/verify_companion.py
python3 -B tools/qualify_companion.py --output ../alsblk-validation.json
python3 -B tools/build_companion.py --output-dir ../alsblk-package
```

The qualification command collects renderer tests from `tests/alsblk/`, packaging checks from `tests/delivery/alsblk/`, installation checks from `tests/integration/alsblk/` and shared installer cases. Preserved golden data lives in `tests/fixtures/alsblk/`. The separate benchmark lives in `tools/measure/alsblk/`. Run live probes only on an authorised host.
