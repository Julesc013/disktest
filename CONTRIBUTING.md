# Contributing to DiskTest

DiskTest is a storage-testing tool with destructive operations. Changes must preserve the distinction between an observed fact, permission to perform an operation, completed coverage, and acceptance of a drive.

## One work queue

Use the product name and version for development and release work. [TODO.md](TODO.md) is the one place to identify the next job, what remains, what closed and what depends on a decision. Keep planning in the existing files. A new release number is no reason to create another planning directory. Historical records remain attached to their inputs. Bring any newly actionable finding into the queue once with a link to its source.

| Information | Where it belongs | Update rule |
| --- | --- | --- |
| Scope, priority, dependency, blocked reason, acceptance IDs, status | [Root queue](TODO.md) | Give a job one stable reference. Keep the next action first. Link the tested commit and outcome when closing. Mark replacements and deferrals explicitly. |
| Checkout recovery, unfinished refs, reproduction commands and expected first divergence | [Handoff](docs/0.9.0/rc14/HANDOFF.md) | Replace stale recovery instructions. Point to the queue for order and status. Verify the commands on a fresh tree. |
| Policy and rationale, execution rules, counterexamples | [Decision register](docs/0.9.0/rc14/DECISIONS.md), [procedure](docs/0.9.0/rc14/PROCEDURE.md), [engine](docs/0.9.0/rc14/ENGINE.md) and [cases](docs/0.9.0/rc14/ACCEPTANCE.md) | Change the affected rule and example together. Keep actual implementation status in the queue. |
| Shipped and unreleased changes | [Changelog](CHANGELOG.md) | Summarise the observable change once under the correct product and version. Keep plans out of release claims. |
| Experiments and verification | [Engineering record](docs/WORK_0.9.0.md) and [qualification record](docs/0.9.0/QUALIFICATION-STATUS.md) | Record exact source, command, result, limitations and evidence link. Keep old instructions in history. Independent gate decisions belong in the existing release register. |

Commit a failing witness and counterexample on a work branch, the smallest coherent correction, then its verified result. Include work and case IDs, why the change is needed, observed effect, checks and omissions. Push useful increments and verify the remote SHA independently. At integration update the relevant queue item, changed contract and changelog together. Record evidence against a tested input, never an invented future commit. If interrupted, preserve the unfinished branch, first failure and restart command in the handoff. A clean worktree, a green suite or a PR closure alone cannot close a job.

Before handoff check the root links, run the recovery commands and compare open findings with the queue. Resolve contradictions where the rule lives. Use the [guide index](docs/README.md) to separate the installed version from proposed behaviour. Keep a single release history and link to older Git revisions when replacing obsolete instructions.

## Development workflow

Work on dev with focused commits. Publish an RC from its exact release/disktest-VERSION branch after candidate validation. Main is the stable publication route. Preserve published tags and asset bytes.

[RC14 starts with the workshop outcome](docs/0.9.0/rc14/README.md). The checked-in `source/disktest/` package remains the [RC13 reference](docs/0.9.0/rc13/receipts/archive-f57a36cc/README.md). Its verification failed. The old runtime and its operator guide are for simulation and comparison only. Read the [new engine and reuse rules](docs/0.9.0/rc14/ENGINE.md) before porting any code. No compatibility requirement applies to old internal APIs, flags, settings or history. Preserve archived evidence and the separate Adaptive LSBLK product.

Name the W14 task and [acceptance IDs](docs/0.9.0/rc14/ACCEPTANCE.md) in each change. Write the expected action and forbidden effect independently. Map inherited witnesses to preserved facts or a deliberate correction. Test new behaviour in isolation on a work branch and remove old paths at cutover. Keep the [decision register](docs/0.9.0/rc14/DECISIONS.md) current. Report simulated, disposable-file, elapsed and physical results separately.

Run the independent [RC14 model](https://github.com/Julesc013/disktest/blob/dev/rc14/README.md) using `python3 -IB -m unittest discover -s rc14/checks -t .`. Check the design-only reference using `python3 -IB docs/0.9.0/rc14/cases/check_ranges.py`. The following runtime commands and test harnesses describe the existing implementation until cutover. Keep its failures visible. Retain the 56–58 column regression as an independent cutover check.

Before submitting a change:

1. Reproduce the problem with the smallest relevant synthetic fixture or disposable-file test.
2. Keep one decision owner in the new implementation. Test the real public path and the smallest boundary that localises failure.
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

The [verification workflow](https://github.com/Julesc013/disktest/blob/dev/.github/workflows/ci.yml) reads the [versioned matrix](tools/validation_lanes.py). Each Python job checks the suite, synthetic CLI and extracted package. The designated integration job also covers terminal text, real tools on disposable files, paired performance measurements and managed installation. Linux userspace jobs have explicit scopes. The assembly job checks all required receipts and rebuilds the ZIP before constructing `VALIDATION.json`. Read the [engineering record](docs/WORK_0.9.0.md) for exact inputs and skipped checks, and [TODO.md](TODO.md) for open acceptance. Keep source and extracted checks separate. Compare the runtime tree digest to identify the program across distributions. A matching launcher digest alone only identifies `run.py`.

`publish_release.py` requires explicit `--publish` for writes. For RC5 and subsequent guarded releases it also requires [RELEASE-READINESS.json](docs/0.9.0/rc5/RELEASE-READINESS.json): exact version, reviewed tracked-input fingerprint and gate-specific evidence for G1–G9; stable additionally needs G11. The fingerprint excludes only the register, so commit reviewed inputs/evidence first, seal the register in a separate commit, then run final exact-commit CI/build/assembly. The guard checks binding and reviewed declarations, not the truth of physical measurements. Open readiness does not prevent ordinary software CI/dry-run; it prevents publication. See [completion](docs/0.9.0/rc5/COMPLETION-PLAN.md) and [stable acceptance](docs/0.9.0/STABLE-ACCEPTANCE.md). It checks the exact permitted remote source branch (main for stable, the exact product candidate branch for a prerelease), creates the corresponding version tag only when absent, stages the four distributions, DELIVERY_MANIFEST.json, VALIDATION.json and SHA256SUMS (seven assets) in a draft, verifies their bytes and metadata, and then publishes. A matching interrupted draft may receive missing assets; existing assets are never replaced. Authentication or network failures are errors, not evidence that a release is absent. Historical publication is a separate dependent job, so it can be retried without republishing the current release.

Historical recovery uses the reviewed immutable allowlist in `build_historical.py`. Its public archives contain exact original runtime bytes and newly generated archival explanation/provenance; they do not import old private fixtures or claim a current regression pass. `publish_historical.py` preflights existing tag/asset identities, refuses replacement and keeps archived versions from becoming the latest release. The missing 0.6.0/0.7.0 originals remain unavailable until authentic bytes are recovered.

## Adaptive LSBLK release contract

DiskTest and Adaptive LSBLK share a repository and installer. Each product has its own source selection, identity, tests, assets and release decision. Keep the work list in [TODO.md](TODO.md). The table separates current behaviour from the intended stable release.

| Product | Source and release identity | Publication boundary |
| --- | --- | --- |
| DiskTest 0.9 RC14 | `source/disktest/` after cutover, `v0.9.0-rc.14` | Exact authorised candidate branch only. Prerelease, never latest. No companion release. |
| DiskTest 0.9 stable | `source/disktest/version.py`, `v0.9.0` | [Stable workflow](https://github.com/Julesc013/disktest/blob/dev/.github/workflows/release.yml) on reviewed `main` after G11. A version-path push can publish. Only DiskTest stable may advance latest. |
| Adaptive LSBLK 2.0 | Runtime 2.0, package 2.0.0, `adaptive-lsblk-v2.0.0` | Preserve the [frozen original](https://github.com/Julesc013/disktest/tree/dev/releases/alsblk/2.0.0), member catalogue, hashes, old installer route and historical tag. No republication. |
| Adaptive LSBLK 2.1 planned | `source/alsblk/`, runtime 2.1, package 2.1.0, `adaptive-lsblk-v2.1.0` | Separate explicit companion dispatch for the same verified post-merge `main` SHA as DiskTest 0.9.0. Independent stable release with `make_latest=false`. This route is not implemented. |

**Current constraints.** The [companion workflow](https://github.com/Julesc013/disktest/blob/dev/.github/workflows/companion.yml) and both `tools/publish_companion.py` and `tools/publish_release.py` pin the 2.0.0 route. `tools/verify_companion.py` compares the two working files with the original 30-member ZIP. `tools/build_companion.py`, `tools/qualify_companion.py` and `install.py` also bind versions, filenames, counts or hashes. A renderer edit alone breaks that contract. DiskTest's distribution excludes the companion inputs through `tools/build_release.py`. Keep the product optional and separately installable.

**Proposed version handling.** Before editing the renderer, separate verification of the immutable 2.0 archive and members from validation of current source. Preserve the original checks against the frozen bytes. Use one versioned companion manifest for reviewed source, package, runtime, archive, installer, catalogue, notes, tag and digests. Consumers must reject unknown or inconsistent values. Independently verify the built bytes against the source and product-specific expectations. Test a clean install, both upgrade directions, removal of either product, shared installer ownership, existing user aliases and settings. Prove DiskTest works without the companion and neither update path accepts the other product.

**Reported live input defect.** The [2.0 entry point](https://github.com/Julesc013/disktest/blob/8c4329cfc15190a751320149c06390ae702e0d80/source/alsblk/lsblk-auto.py) already recognises leading `--live` and `--auto-live`. The failing invocation and cause remain unverified. Preserve the operator's actual arguments, shell resolution, active build and terminal state when available. Compare direct execution, managed `lsblk-auto`, activated Bash and Zsh `lsblk`, pre-existing aliases and explicit native invocation. Capture arguments at a fake backend, exercise terminal input, refresh, resize, interruption, cleanup and redirected output. Extend the [existing terminal tests](https://github.com/Julesc013/disktest/blob/dev/tests/alsblk/independent_live.py) with the installed path. Retain the ordinary snapshot and native option controls.

**Proposed publication sequence.** Stage both products before the stable freeze. Validate shared changes for both, independently rebuild and qualify each on the exact merged SHA and bind each receipt to its product and inputs. Finish and verify DiskTest publication before a separate, version-checked companion invocation so changes to latest cannot race. Recheck the requested SHA, `main` tip, matching DiskTest stable tag and latest pointer before companion writes. If the input moved, stop and reconcile the intended source. Never silently substitute the new tip. Keep separate manifests, checksums, validation receipts, notes and downloads. A companion retry must leave DiskTest untouched. Exercise dry runs with the wrong branch, stale SHA, mixed assets, old receipt, existing tag, interrupted draft and duplicate invocation. Only fill missing identical draft assets. A published correction requires a new version.
