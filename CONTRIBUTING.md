# Contributing to DiskTest

DiskTest is a storage-testing tool with destructive operations. Changes must preserve the distinction between an observed fact, permission to perform an operation, completed coverage, and acceptance of a drive.

## Development workflow

Work from `dev`, keep commits focused, and explain the concrete problem and resulting behavior. Release changes merge into `main` after review and validation. Do not rewrite a published release tag or replace a release asset with different bytes under the same version.

The deployable runtime remains one Python file using the standard library. Supporting tests, fixtures, documentation, and release tools belong outside `disktest.py`. Preserve Python 3.8 compatibility unless the minimum version is deliberately changed and documented.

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

The runner records the interpreter, results, source/fixture hashes, and whether those inputs changed during execution. Keep generated receipts outside the source tree unless intentionally adding reviewed release evidence.

For a focused regression:

```sh
python3 -B -m unittest discover -s tests -p 'test_startup_082.py' -v
```

Use a real Python 3.8 interpreter for the minimum-version compatibility gate. Passing under a newer interpreter or parsing with an older grammar is not equivalent to executing under 3.8.

Additional harnesses have separate scopes:

```sh
python3 -B tools/validate_cli08.py --output-dir /tmp/disktest-cli
python3 -B tests/native_08/run_native_file_checks.py --output-dir /tmp/disktest-native
```

The native harness requires its listed installed utilities and creates disposable regular files. The Flexible I/O Tester (`fio`) is distinct from similarly named Python commands. A regular-file result does not validate a physical drive's cache barrier, controller, sector format, firmware, or hotplug behavior. Physical qualification must follow [the hardware guide](docs/PHYSICAL_QUALIFICATION.md) on explicitly approved expendable media.

## Review boundaries

| Area | Preserve |
|---|---|
| Target identity | Exact identity and geometry, ownership checks, target-scoped leases, revalidation before effects |
| Approval | Enter must not start destructive work; changed plans invalidate prior approval |
| Requirements | Skipping or losing required evidence must not create a PASS |
| Commands | Code-owned builders and contracts; no arbitrary shell evaluation or executable policy actions |
| Recovery | Bounded, justified alternatives; no automatic retry of an ambiguous partial mutation |
| Evidence | Missing values remain unknown; history, new observations, and target attribution stay distinct |
| Interface | Words accompany color; readable narrow/plain terminals; navigation is separate from editable settings |
| Packaging | Runtime version, tag, source, documented changes, and packaged bytes agree |

Interface-only changes should demonstrate their actual emitted output. Use the real simulator or terminal capture harness; label synthetic hardware and avoid hand-written output presented as an executed session. Retain destructive effects and required-coverage warnings when shortening text.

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

The 0.8.2 asset is `DiskTest-0.8.2-python.zip`, displayed as **DiskTest 0.8.2 (python)**. CI runs the software gates for `dev`, `main`, and pull requests. The release workflow validates the merged `main` commit, then creates its version tag and publishes the package.
