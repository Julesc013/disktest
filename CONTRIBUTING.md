# Contributing to DiskTest

DiskTest is a storage-testing tool with destructive operations. Changes must preserve the distinction between an observed fact, permission to perform an operation, completed coverage, and acceptance of a drive.

## Development workflow

Work from `dev`, keep commits focused, and explain the concrete problem and resulting behavior. Release changes merge into `main` after review and validation. Do not rewrite a published release tag or replace a release asset with different bytes under the same version.

The published RC2 runtime is one Python file using the standard library. Supporting tests, fixtures, documentation, and release tools belong outside `disktest.py`. The active [RC3 amendment 02](docs/0.9.0/rc3/amendment-02/README.md) updates the earlier follow-up: Linux-only through 1.0, default-on selectable logging, coherent source/portable/installed entrypoints and a preference to retain Python 3.8 where safe/practical. Necessary breaking changes need an explicit benefit, migration and validation. Preserve current behavior until its replacement contract is deliberately documented and tested; do not silently drop compatibility or claim a distribution from an import-only result.

Before submitting a change:

1. Reproduce the problem with the smallest relevant synthetic fixture or disposable-file test.
2. Use the existing operation, requirement, policy, and assessment machinery. Avoid introducing a second source of execution authority.
3. Test the intended improvement and the relevant failure boundary.
4. Update user-facing documentation when behavior or defaults change.
5. State exactly which checks ran, which were skipped, and what remains unverified.

## Run the software suite

From the repository root:

```sh
python3 -B tests/run_suite_08.py --report-json /tmp/disktest-suite.json
```

The runner records the interpreter, every method's outcome, source/test/tool/fixture/template hashes, and whether those inputs changed during execution. Failed or skipped subtests cannot become passing evidence. Keep generated receipts in ignored `evidence/` or outside the checkout; the release workflow retains its final receipts as an attached asset.

For a focused regression:

```sh
python3 -B -m unittest discover -s tests -p 'test_startup_082.py' -v
```

Use a real Python 3.8 interpreter for the minimum-version compatibility gate. Passing under a newer interpreter or parsing with an older grammar is not equivalent to executing under 3.8.

Additional harnesses have separate scopes:

```sh
python3 -B tools/validate_cli08.py --output-dir /tmp/disktest-cli
python3 -B tools/qualify_software083.py --suite-report /tmp/disktest-suite.json --output-json /tmp/disktest-qualification.json
python3 -B tests/native_08/run_native_file_checks.py --output-dir /tmp/disktest-native
```

The native harness requires its listed installed utilities and creates disposable regular files. The Flexible I/O Tester (`fio`) is distinct from similarly named Python commands. A regular-file result does not validate a physical drive's cache barrier, controller, sector format, firmware, or hotplug behavior. Physical qualification must follow [the hardware guide](docs/PHYSICAL_QUALIFICATION.md) on explicitly approved expendable media.

## Review boundaries

| Area | Preserve |
|---|---|
| Target identity | Exact identity and geometry, ownership checks, target-scoped leases, revalidation before effects |
| Approval | Enter must not approve or expand a procedure; declining to quit returns to the pending decision; an optional completed-stage pause may use Enter to resume an already approved plan; changed plans invalidate prior approval |
| Requirements | Skipping or losing required evidence must not create a PASS |
| Commands | Code-owned builders and contracts; no arbitrary shell evaluation or executable policy actions |
| Recovery | Bounded, justified alternatives; saved settings enter a fresh procedure with no inherited authority or coverage; no automatic retry of an ambiguous partial mutation |
| Evidence | Missing values remain unknown; history, new observations, and target attribution stay distinct |
| Interface | Words accompany color; readable narrow/plain terminals with program output capped at 100 columns; Result / Why / Next; repeated Ctrl+C retains controls; navigation is separate from editable settings |
| Packaging | Runtime version, tag, source, documented changes, and packaged bytes agree |

Interface-only changes should demonstrate their actual emitted output. Use the real simulator or terminal capture harness; label synthetic hardware and avoid hand-written output presented as an executed session. Retain destructive effects and required-coverage warnings when shortening text.

Run `python3 -B tools/capture_startup.py --help` for the actual PTY capture interface. Regenerate the source-bound manifest after runtime or capture-generator changes, inspect the retained screenshots, and verify the buffers and images with `tools/verify_release08.py`. The gallery includes a pinned historical comparison, terminal sizes/modes, complete HDD/SSD sessions and fault/restriction paths; it is not a hardware qualification record.

## Reports and fixtures

For a bug report, include the DiskTest version, Python/Linux versions, relevant native-tool versions, the exact command with sensitive values replaced, observed behavior, and expected behavior. State whether the evidence came from hardware, simulation, a captured-response replay, or a disposable regular file.

Before posting logs or committing fixtures, remove customer/work-order references, personal paths, hostnames, and real serial numbers or WWNs. Preserve relationships needed by the test using consistent synthetic identifiers. Do not publish internal documents or assume a captured command was an authorized procedure.

For a suspected safety or security defect, describe the affected operation and reproduction scope without posting credentials, private data, or exploit material tied to a live system. Use a private repository-owner contact route when one is available; no dedicated private reporting channel is currently documented here.

## Releases

Validate the exact source revision that will be merged and tagged. Review the package contents, run its safe version/simulation commands, and verify its integrity manifest. Publish a new version rather than changing an existing release's contents. Release notes must distinguish automated validation from physical qualification and must not promote historical test receipts into new test results.

Build the reproducible ZIP and its checksum file with:

```sh
python3 -B tools/build_release.py --output-dir dist
```

The 0.9 software candidate uses an explicit semantic prerelease version and exact `release/disktest-VERSION` branch. Its workflow validates the candidate commit, creates its immutable version tag and publishes with `prerelease=true` and `make_latest=false`. CI runs the software gates for dev and pull requests, and is reused by stable/candidate publication. The stable workflow still validates the merged main commit before publication. Keep named physical/operator qualification open until it has actually been performed; do not merge a candidate into automatic stable publication merely to obtain a download.

The matrix executes Python 3.8, 3.12 and 3.15. Native regular-file checks and same-host software profiling run in the 3.12 job. A final CI job assembles all three jobs' receipts and exercises the complete local publication preflight before merge. `assemble_validation.py` rejects skipped/failed/stale release evidence, checks the complete declared test catalog, rechecks each CLI buffer against code-owned expectations, and independently rebuilds the full ZIP before constructing the permanent `VALIDATION.json` attachment. Package integrity does not assert physical or company acceptance.

`publish_release.py` requires explicit `--publish` for writes. It checks the exact permitted remote source branch (main for stable, the exact product candidate branch for a prerelease), creates an immutable tag only when absent, stages the three assets in a draft, verifies their bytes and metadata, and then publishes. A matching interrupted draft may receive missing assets; existing assets are never replaced. Authentication or network failures are errors, not evidence that a release is absent. Historical publication is a separate dependent job, so it can be retried without republishing the current release.

Historical recovery uses the reviewed immutable allowlist in `build_historical.py`. Its public archives contain exact original runtime bytes and newly generated archival explanation/provenance; they do not import old private fixtures or claim a current regression pass. `publish_historical.py` preflights existing tag/asset identities, refuses replacement and keeps archived versions from becoming the latest release. The missing 0.6.0/0.7.0 originals remain unavailable until authentic bytes are recovered.

Independent companion publication uses `tools/build_companion.py`, `tools/qualify_companion.py` and `tools/publish_companion.py`. It preserves the original archive/member identities, validates the extracted installer and records a separate product receipt. Its exact release branch/tag and make_latest=false rule prevent companion changes from publishing DiskTest or changing its latest stable pointer.
