# Contributing to DiskTest

DiskTest is a storage-testing tool with destructive operations. Changes must preserve the distinction between an observed fact, permission to perform an operation, completed coverage, and acceptance of a drive.

## Development workflow

Use the [release checklist](TODO.md) for open work and the [development checkpoint](docs/WORK_0.9.0.md) to resume an interrupted change. The [guide index](docs/README.md) separates operating instructions from developer and release evidence.

Work on dev with focused commits. Publish an RC from its exact release/disktest-VERSION branch after candidate validation. Main is the stable publication route. Preserve published tags and asset bytes.

The current runtime lives in `source/disktest/`. The engine composes the workflow. Import and test the actual module owner; do not establish a hidden monkey-patching or reexport contract. Keep the source launcher, executable pyz and managed entry on the common bootstrap. Use the authored package, installer, tests and source-identity tools together. Retain Python 3.8 coverage and record named Linux image results. [Current RC10 specification](docs/0.9.0/rc10/README.md) · [Acceptance register](docs/0.9.0/rc10/README.md#acceptance-register) · [Baseline evidence](docs/0.9.0/rc10/CONTINUATION-AUDIT.md#final-health-and-shared-load) · [Published RC6 status](docs/0.9.0/rc6/STATUS.md) · [Adopted RC5 contracts](docs/0.9.0/rc5/README.md) · [Current module owners](docs/ARCHITECTURE.md#4-source-navigation)

Before changing the structure, consult the [source map](docs/ARCHITECTURE.md#target-layout), [integration handoff](docs/0.9.0/rc10/CONTINUATION-PLAN.md#integration-handoff) and [structural checks](docs/0.9.0/rc10/CONTINUATION-VALIDATION.md#structural-acceptance). Move one decision or one set of paths per review. A pre-1.0 change can remove obsolete interfaces. Identify the old caller, replacement or retirement reason, affected operator data and rollback. Preserve the original field case, independent expected evidence and forbidden actions when merging tests. Record old and new test IDs in the migration review.

For RC10 changes, cite the requirement and test IDs in the commit. Preserve the failing trace, independently expected actions, forbidden effects, final-health source and actual completion differences. Record planned, simulated, elapsed and physical evidence separately. Update the [register](docs/0.9.0/rc10/README.md#acceptance-register) when the requirement or its evidence changes.

Before submitting a change:

1. Reproduce the problem with the smallest relevant synthetic fixture or disposable-file test.
2. Use the existing operation, requirement, policy, and assessment machinery. Avoid introducing a second source of execution authority.
3. Test the intended improvement and the relevant failure boundary.
4. Update user-facing documentation when behavior or defaults change.
5. State exactly which checks ran, which were skipped, and what remains unverified.

For [revision 2 cases](docs/0.9.0/rc10/CONTINUATION-VALIDATION.md#revision-2-fixtures), capture the original settings and effective plan, every material effect, pending work, observation IDs and ordered output through mandatory close. Keep the [baseline reproductions](docs/0.9.0/rc10/CONTINUATION-AUDIT.md#revision-2-baseline) tied to their input. Review the failed case and its successful control together.

## Choose the entry point

| Task | From the checkout root |
| --- | --- |
| Preview a synthetic procedure | `python3 -I -S run.py --simulate sata-hdd --plan-only --no-log` |
| Explore the managed installer | `python3 -I -S install.py --help` |
| Check a sample policy | Follow the [private example check](docs/SETTINGS_AND_POLICY.md) as an ordinary user. |
| Build all four release formats from a clean commit | `python3 -B tools/build_formats.py --output-dir dist` |

The [build configuration](pyproject.toml) points to the [in-tree backend](tools/build/disktest_build.py). Standard Python frontends import its hooks. Run the release builder above for committed provenance and the public formats. Keep personal settings outside this checkout. Only the reviewed policy and preferences templates are included from `examples/`.

## Run the software suite

From the repository root:

```sh
python3 -B tests/run_suite_08.py --report-json /tmp/disktest-suite.json
```

The runner records the interpreter, every method's outcome, source/test/tool/fixture/template hashes, and whether those inputs changed during execution. Failed or skipped subtests cannot become passing evidence. Keep generated receipts in ignored `evidence/` or outside the checkout; the release workflow retains its final receipts as an attached asset.

To check the first screen and review controls, run this from the checkout root. The search path selects this checkout’s runtime, test helpers and verification tools. No local installation is needed.

```sh
PYTHONPATH=source:tests:tools:. python3 -B -m unittest -v test_startup_082
```

Use a real Python 3.8 interpreter for the minimum-version compatibility gate. Passing under a newer interpreter or parsing with an older grammar is not equivalent to executing under 3.8.

Additional harnesses have separate scopes:

```sh
python3 -B tools/validate_cli08.py --output-dir /tmp/disktest-cli
python3 -B tools/qualify_software083.py --suite-report /tmp/disktest-suite.json --output-json /tmp/disktest-qualification.json
python3 -B tests/native_08/run_native_file_checks.py --output-dir /tmp/disktest-native
```

The native harness requires its listed installed utilities and creates disposable regular files. The Flexible I/O Tester (`fio`) is distinct from similarly named Python commands. A regular-file result does not validate a physical drive's cache barrier, controller, sector format, firmware, or hotplug behavior. Physical qualification must follow [the hardware guide](docs/PHYSICAL_QUALIFICATION.md) on explicitly approved expendable media.

### Reproduce the operator's task

Write down what the operator should see, which launches must occur, which effects must never recur and what durable record will settle the question. Demonstrate the first wrong observation at a named revision. A test that only checks the planner's own answer can reproduce the planner's mistake.

Use the smallest complete journey that crosses the failing boundary. Keep a paired example that must still refuse work. For a renderer change include the raw event, visible output and retained transcript. For a recovery change inspect launches and resulting data separately from the decision. Challenge the verifier with one damaged witness at a time. Exercise the built package in isolation and report skipped environments and unexecuted paths alongside passes.

The [engineering review](docs/ARCHITECTURE.md#rc12-review-and-rc13-priorities) gives concrete examples. The [continuation and concurrency controls](docs/0.9.0/rc12/ACCEPTANCE.md#repeat-the-extended-synthetic-controls) and [native receipt challenge](docs/0.9.0/rc12/ACCEPTANCE.md#native-receipt-challenge) are reusable across changes.

## Review boundaries

| Area | Preserve |
|---|---|
| Target identity | Exact identity and geometry, ownership checks, target-scoped leases, revalidation before effects |
| Approval | Enter must not approve or expand a procedure; declining to quit returns to the pending decision; an optional completed-stage pause may use Enter to resume an already approved plan; changed plans invalidate prior approval |
| Requirements | Skipping or losing required evidence must not create a PASS |
| Commands | Code-owned builders and contracts; no arbitrary shell evaluation or executable policy actions |
| Recovery | Bounded, justified alternatives; localized remediation stays inside the approved effect scope, retains the original incident and must prove stability and coverage; saved settings confer no prior authority or coverage; no automatic replay of an ambiguous mutation |
| Evidence | Missing values remain unknown; history, new observations, and target attribution stay distinct |
| Interface | Words accompany color; readable narrow/plain terminals with cell-aware actual-width wrapping and exact copyable tokens; Result / Why / Next; repeated Ctrl+C retains controls; navigation is separate from editable settings |
| Packaging | Runtime version, tag, source, documented changes, and packaged bytes agree |

Interface-only changes should demonstrate their actual emitted output. Use the real simulator or terminal capture harness; label synthetic hardware and avoid hand-written output presented as an executed session. Retain destructive effects and required-coverage warnings when shortening text.

### Verify the terminal and recovery paths

The current acceptance tests capture actual terminal bytes, user inputs and rendered text. Use a fresh output directory outside the checkout. Run these commands from the same clean source, in order, and stop if any step fails.

```sh
evidence=$(mktemp -d) &&
python3 -B tools/capture_transcripts_rc7.py --output "$evidence/transcripts" --workers 4 &&
python3 -B tools/capture_startup.py --text-only --retain-failures --output "$evidence/startup" &&
python3 -B tools/capture_control_rc5.py --text-only --output "$evidence/control" &&
python3 -B tools/capture_routes_rc5.py --text-only --output "$evidence/route" &&
python3 -B tools/verify_rc7_text.py --evidence "$evidence" --output "$evidence/verification.json"
```

Inspect failures in the retained terminal text. Regenerate affected evidence after runtime or generator changes. Historical screenshot galleries stay in Git. They cannot qualify a new source revision. Run the following focused checks to exercise real supervised I/O on temporary files, synthetic fault recovery and simultaneous CLI jobs.

```sh
PYTHONPATH=source:tests:tools:. python3 -B -m unittest test_rc10_disposable_faults test_rc10_recovery test_rc10_state
```

Run as an ordinary user. For each new field case keep the original failure, a matching healthy control and a persistent or contradictory control. Specify the expected effect, byte range, disposition and outstanding work independently of the implementation. Distinguish a synthetic errno from a real kernel failure and a disposable file from a drive.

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

## Independent review for every non-stable release

Use independent review bots or subagents for every non-stable release, including development builds offered for release, alphas, betas and release candidates. The implementer cannot approve their own gates. Assign reviewers a read-only frozen commit, require reproducible positive and negative checks and retain their findings. Resolve blockers and have the independent reviewers recheck the affected input before publication. A CI success alone does not count as an independent decision.

For each new DiskTest prerelease gate, record the reviewer under `independent_review` with `kind` set to `bot` or `subagent`, the reviewer’s `id`, the full frozen `source_commit` and `independent` set to true. Link the actual records and hashes. The publication guard checks the declaration and evidence binding. The maintainer remains responsible for confirming independence. Preserve historical receipts. Stable releases follow their existing human, physical, operator and company acceptance rules.

## Releases

Validate the exact source revision that will be merged and tagged. Review the package contents, run its safe version/simulation commands, and verify its integrity manifest. Publish a new version rather than changing an existing release's contents. Release notes must distinguish automated validation from physical qualification and must not promote historical test receipts into new test results. GitHub release immutability is not required; preserve previously published releases and publish corrections as a new version.

Build all four reproducible distribution formats and their delivery/checksum manifests from a clean exact committed source with:

```sh
python3 -B tools/build_formats.py --output-dir dist
```

The 0.9 software candidate uses an explicit semantic prerelease version and exact `release/disktest-VERSION` branch. Its workflow validates the candidate commit, creates the version tag and publishes with `prerelease=true` and `make_latest=false`. CI runs the software gates for dev and pull requests, and is reused by stable/candidate publication. The stable workflow still validates the merged main commit before publication. Its main push filter watches the actual source/disktest/version.py owner; the corrected trigger and declared stable settings compatibility were independently reviewed at c8c48ea. Actual stable package rehearsal and qualification remain separate from that structural check. Keep named physical/operator qualification open until it has actually been performed; do not merge a candidate into automatic stable publication merely to obtain a download.

The [verification workflow](https://github.com/Julesc013/disktest/blob/dev/.github/workflows/ci.yml) reads the [versioned matrix](tools/validation_lanes.py). Each Python job checks the suite, synthetic CLI and extracted package. The designated integration job also covers terminal text, real tools on disposable files, paired performance measurements and managed installation. Linux userspace jobs have explicit scopes. The assembly job checks all required receipts and rebuilds the ZIP before constructing `VALIDATION.json`. Read the [current checkpoint](docs/WORK_0.9.0.md) for exact commits, skipped work and open acceptance. Keep source and extracted checks separate. Compare the runtime tree digest to identify the program across distributions. A matching launcher digest alone only identifies `run.py`.

`publish_release.py` requires explicit `--publish` for writes. For RC5 and subsequent guarded releases it also requires [RELEASE-READINESS.json](docs/0.9.0/rc5/RELEASE-READINESS.json): exact version, reviewed tracked-input fingerprint and gate-specific evidence for G1–G9; stable additionally needs G11. The fingerprint excludes only the register, so commit reviewed inputs/evidence first, seal the register in a separate commit, then run final exact-commit CI/build/assembly. The guard checks binding and reviewed declarations, not the truth of physical measurements. Open readiness does not prevent ordinary software CI/dry-run; it prevents publication. See [completion](docs/0.9.0/rc5/COMPLETION-PLAN.md) and [stable acceptance](docs/0.9.0/STABLE-ACCEPTANCE.md). It checks the exact permitted remote source branch (main for stable, the exact product candidate branch for a prerelease), creates the corresponding version tag only when absent, stages the four distributions, DELIVERY_MANIFEST.json, VALIDATION.json and SHA256SUMS (seven assets) in a draft, verifies their bytes and metadata, and then publishes. A matching interrupted draft may receive missing assets; existing assets are never replaced. Authentication or network failures are errors, not evidence that a release is absent. Historical publication is a separate dependent job, so it can be retried without republishing the current release.

Historical recovery uses the reviewed immutable allowlist in `build_historical.py`. Its public archives contain exact original runtime bytes and newly generated archival explanation/provenance; they do not import old private fixtures or claim a current regression pass. `publish_historical.py` preflights existing tag/asset identities, refuses replacement and keeps archived versions from becoming the latest release. The missing 0.6.0/0.7.0 originals remain unavailable until authentic bytes are recovered.

Independent companion publication uses `tools/build_companion.py`, `tools/qualify_companion.py` and `tools/publish_companion.py`. It preserves the original archive/member identities, validates the extracted installer and records a separate product receipt. Its exact release branch/tag and make_latest=false rule prevent companion changes from publishing DiskTest or changing its latest stable pointer.
