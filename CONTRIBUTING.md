# Contributing to DiskTest

DiskTest is a storage-testing tool with destructive operations. Changes must preserve the distinction between an observed fact, permission to perform an operation, completed coverage, and acceptance of a drive.

## Development workflow

Work on dev with focused commits. Publish an RC from its exact release/disktest-VERSION branch after candidate validation. Main is the stable publication route. Preserve published tags and asset bytes.

The runtime lives in disktest_core. The former engine is now a composition root. Import and test the actual module owner; do not establish a hidden monkey-patching or reexport contract. Keep the source launcher, executable pyz and managed entry on the common bootstrap. Use the authored package, installer, tests and source-identity tools together. Retain Python 3.8 coverage and record named Linux image results. [Current RC10 corrective plan](docs/0.9.0/rc10/POSTMORTEM-AND-PLAN.md) · [RC10 audit and test design](docs/0.9.0/rc10/SOURCE-AUDIT-AND-VALIDATION.md) · [Published RC6 status](docs/0.9.0/rc6/STATUS.md) · [Adopted RC5 contracts](docs/0.9.0/rc5/README.md) · [Current module owners](docs/ARCHITECTURE.md#4-source-navigation)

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
| Recovery | Bounded, justified alternatives; RC10 planned localized remediation must be within deliberately approved effect scope, retain original incident and prove stability/coverage; saved settings confer no prior authority or coverage; no automatic replay of an ambiguous mutation |
| Evidence | Missing values remain unknown; history, new observations, and target attribution stay distinct |
| Interface | Words accompany color; readable narrow/plain terminals with cell-aware actual-width wrapping and exact copyable tokens; Result / Why / Next; repeated Ctrl+C retains controls; navigation is separate from editable settings |
| Packaging | Runtime version, tag, source, documented changes, and packaged bytes agree |

Interface-only changes should demonstrate their actual emitted output. Use the real simulator or terminal capture harness; label synthetic hardware and avoid hand-written output presented as an executed session. Retain destructive effects and required-coverage warnings when shortening text.

Run `python3 -B tools/capture_startup.py --help` for the actual PTY capture interface. Regenerate the source-bound manifest after runtime or capture-generator changes, inspect the retained screenshots, and verify the buffers and images with `tools/verify_release08.py`. The gallery includes a pinned historical comparison, terminal sizes/modes, complete HDD/SSD sessions and fault/restriction paths; it is not a hardware qualification record. Use the exact source/manifest and reviewed screen map for current counts. RC5 has 82 registered software states and 416 semantic bindings, with actual native/admin supplementary command evidence. Runtime/generator changes invalidate affected binding; regenerate and independently verify. The small [RC5 intake gallery](docs/0.9.0/rc5/receipts/gallery-intake.json) remains historical evidence. See the [current test plan](docs/0.9.0/rc5/TEST-PLAN.md) for focused versus final reruns and invalidation.

## Reports and fixtures

For a bug report, include the DiskTest version, Python/Linux versions, relevant native-tool versions, the exact command with sensitive values replaced, observed behavior, and expected behavior. State whether the evidence came from hardware, simulation, a captured-response replay, or a disposable regular file.

Before posting logs or committing fixtures, remove customer/work-order references, personal paths, hostnames, and real serial numbers or WWNs. Preserve relationships needed by the test using consistent synthetic identifiers. Do not publish internal documents or assume a captured command was an authorized procedure.

For a suspected safety or security defect, describe the affected operation and reproduction scope without posting credentials, private data, or exploit material tied to a live system. Use a private repository-owner contact route when one is available; no dedicated private reporting channel is currently documented here.

## Mandatory public Markdown and release formatting

- Use one uninterrupted source line per prose paragraph and per prose list item. Never insert hard wraps at 72, 80, 100, 120 or any other column limit; let GitHub, browsers and editors wrap visually.
- Preserve paragraph boundaries, headings, lists, tables, fenced/indented code, commands, deliberate semantic line breaks and original audit evidence; do not blindly join structured lines. Terminal output width limits do not apply to documentation source.
- GitHub release bodies must begin with substantive content, not a heading repeating the release title, product/version or release name. Subsequent meaningful section headings are welcome.
- Apply these rules to README files, guides, roadmaps, changelogs, release notes, public issues/PR text and generated public Markdown. Review changed Markdown source and the rendered release body before committing or publishing; remove unnecessary existing hard wraps in edited documentation without changing meaning. Reject formatting regressions even when generated by an agent or formatter.
- Preserve published tags, package bytes and original qualification receipts; make formatting-only repairs to maintained source, not historical evidence.

## Releases

Validate the exact source revision that will be merged and tagged. Review the package contents, run its safe version/simulation commands, and verify its integrity manifest. Publish a new version rather than changing an existing release's contents. Release notes must distinguish automated validation from physical qualification and must not promote historical test receipts into new test results. GitHub release immutability is not required; preserve previously published releases and publish corrections as a new version.

Build all four reproducible distribution formats and their delivery/checksum manifests from a clean exact committed source with:

```sh
python3 -B tools/build_formats.py --output-dir dist
```

The 0.9 software candidate uses an explicit semantic prerelease version and exact `release/disktest-VERSION` branch. Its workflow validates the candidate commit, creates the version tag and publishes with `prerelease=true` and `make_latest=false`. CI runs the software gates for dev and pull requests, and is reused by stable/candidate publication. The stable workflow still validates the merged main commit before publication. Its main push filter watches the actual disktest_core/version.py owner; the corrected trigger and declared stable settings compatibility were independently reviewed at c8c48ea. Actual stable package rehearsal and qualification remain separate from that structural check. Keep named physical/operator qualification open until it has actually been performed; do not merge a candidate into automatic stable publication merely to obtain a download.

The RC6 integrated qualification at `91f190e` passed the complete 2,219-method suite and 44 synthetic CLI scenarios in each of eight pinned stable Python series (3.8–3.15) and the separate 3.16.0a2 preview, plus twelve named Linux userspaces with declared reduced-tool scopes. [Current qualification](docs/0.9.0/QUALIFICATION-STATUS.md) records the exact source and retained receipts. RC4 and RC5 results remain historical to their recorded sources; final candidate publication reruns the required lanes against its exact committed source. Native regular-file checks and same-host software profiling run in the 3.12 job. The final CI job assembles the required lane receipts and exercises nonpublishing software/package preflight. `assemble_validation.py` rejects skipped/failed/stale release evidence, checks the complete declared test catalog, rechecks each CLI buffer against code-owned expectations, and independently rebuilds the full ZIP before constructing the permanent `VALIDATION.json` attachment. Package integrity does not assert physical or company acceptance.

`publish_release.py` requires explicit `--publish` for writes. For RC5 and subsequent guarded releases it also requires [RELEASE-READINESS.json](docs/0.9.0/rc5/RELEASE-READINESS.json): exact version, reviewed tracked-input fingerprint and gate-specific evidence for G1–G9; stable additionally needs G11. The fingerprint excludes only the register, so commit reviewed inputs/evidence first, seal the register in a separate commit, then run final exact-commit CI/build/assembly. The guard checks binding and reviewed declarations, not the truth of physical measurements. Open readiness does not prevent ordinary software CI/dry-run; it prevents publication. See [completion](docs/0.9.0/rc5/COMPLETION-PLAN.md) and [stable acceptance](docs/0.9.0/STABLE-ACCEPTANCE.md). It checks the exact permitted remote source branch (main for stable, the exact product candidate branch for a prerelease), creates the corresponding version tag only when absent, stages the four distributions, DELIVERY_MANIFEST.json, VALIDATION.json and SHA256SUMS (seven assets) in a draft, verifies their bytes and metadata, and then publishes. A matching interrupted draft may receive missing assets; existing assets are never replaced. Authentication or network failures are errors, not evidence that a release is absent. Historical publication is a separate dependent job, so it can be retried without republishing the current release.

Historical recovery uses the reviewed immutable allowlist in `build_historical.py`. Its public archives contain exact original runtime bytes and newly generated archival explanation/provenance; they do not import old private fixtures or claim a current regression pass. `publish_historical.py` preflights existing tag/asset identities, refuses replacement and keeps archived versions from becoming the latest release. The missing 0.6.0/0.7.0 originals remain unavailable until authentic bytes are recovered.

Independent companion publication uses `tools/build_companion.py`, `tools/qualify_companion.py` and `tools/publish_companion.py`. It preserves the original archive/member identities, validates the extracted installer and records a separate product receipt. Its exact release branch/tag and make_latest=false rule prevent companion changes from publishing DiskTest or changing its latest stable pointer.
