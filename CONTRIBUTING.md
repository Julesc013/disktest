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

Integrate focused commits on `dev`. For the [0.9 restart](TODO.md#next-action), begin on an isolated branch and compare the [new cases](docs/0.9.0/rc14/ACCEPTANCE.md#restart-examples) before integration. Move `main` only for an exact reviewed and authorised release. Keep the latest stable release, tags, earlier candidate branches and published asset bytes unchanged.

[The current application](source/disktest/README.md) lives in `source/disktest/`. Run `run.py` from the root. The [archived RC13 source](https://github.com/Julesc013/disktest/tree/96324e1034fe9fab13fee9b3ad503ff78c84dd06) and [failed verification](docs/0.9.0/rc13/receipts/archive-f57a36cc/README.md) supply historical comparisons. Preserve those records and the separate Adaptive LSBLK product. Follow the [engine contract](docs/0.9.0/rc14/ENGINE.md) when changing behaviour.

Name the W14 task and [acceptance IDs](docs/0.9.0/rc14/ACCEPTANCE.md) in each change. Write the expected action and forbidden effect independently. Map inherited witnesses to preserved facts or a deliberate correction. Test new behaviour in isolation on a work branch and remove old paths at cutover. Keep the [decision register](docs/0.9.0/rc14/DECISIONS.md) current. Report simulated, disposable-file, elapsed and physical results separately.

Use `python3 -IB docs/0.9.0/rc14/cases/check_ranges.py` to reproduce the independent planning examples. Keep the 56–58 column regression as an independent cutover check. Use the application suite below for implementation evidence.

Before submitting a change:

1. Reproduce the problem with the smallest relevant synthetic fixture or disposable-file test.
2. Keep one decision owner in the new implementation. Test the real public path and the smallest boundary that localises failure.
3. Test the intended improvement and the relevant failure boundary.
4. Update user-facing documentation when behavior or defaults change.
5. State exactly which checks ran, which were skipped, and what remains unverified.

For [revision 2 cases](docs/0.9.0/rc10/CONTINUATION-VALIDATION.md#revision-2-fixtures), capture the original settings and effective plan, every material effect, pending work, observation IDs and ordered output through mandatory close. Keep the [baseline reproductions](docs/0.9.0/rc10/CONTINUATION-AUDIT.md#revision-2-baseline) tied to their input. Review the failed case and its successful control together.

## Choose the entry point

| Task | From the checkout root as an ordinary user |
| --- | --- |
| Fictional Verify and transcript | `python3 -IBS run.py --scripted verify --report` |
| Inspect preferences | `python3 -IBS run.py --settings --help` |
| Inspect collection options | `python3 -IBS run.py --collect --help` |
| Explore the managed installer | `python3 -IBS install.py --help` |
| Rebuild all formats twice and exercise them | `python3 -B -m tests.engine.measure_delivery` |
| Exercise managed installation and recovery | `python3 -B -m tests.engine.measure_install` |

The [build configuration](pyproject.toml) uses the [in-tree backend](tools/build/disktest_build.py). Run delivery checks from a clean commit. Use temporary settings and output directories. Public test routes stay offline. Never point an engineering harness at a real device.

## Run the software suite

```sh
python3 -IB -m unittest discover -s tests/engine -t . -v
python3 -B tools/verify_companion.py
python3 -B tools/check_rc14_lineage.py
```

In the Git checkout, also run `python3 -B .github/check_qualification.py`. Packaged source excludes workflow metadata. Test each supported Python interpreter independently, including the minimum version. Record any skipped cases and keep the source SHA with every result. See the [live development workflow](https://github.com/Julesc013/disktest/blob/dev/.github/workflows/workshop.yml) and [recovery commands](docs/0.9.0/rc14/HANDOFF.md). Keep private output outside this checkout.

From a clean Git checkout, create a private directory outside the tree with `directory=$(mktemp -d)`. Run `python3 -IB tests/run_suite_08.py --application --verbose --report-json "$directory/application.json"`. The development workflow supplies `--expected-python` with the exact reported build and keeps each interpreter's receipt for seven days. A skipped test makes this receipt unsuccessful even when unittest exits successfully. Check the observed version, source commit, input hashes and individual outcomes.

Each interpreter also runs [the current CLI](tools/qualify_application_cli.py) independently. Reproduce it from the same clean checkout with `python3 -IB tools/qualify_application_cli.py --expected-python "$(python3 -IB -c 'import platform; print(platform.python_version())')" --output "$directory/cli.json"`. Choose a new output filename each time. This checks the local interpreter. Only the exact versions in the [reviewed matrix](tools/validation_lanes.py) count for their own jobs.

Check a single completed development workflow on its exact, clean Git revision. Use a new directory for each run. The combined check rebuilds the committed formats, verifies every interpreter and test outcome and compares Linux package identities to the rebuilt source ZIP and pyz. On each Linux image the source, pyz and managed install must verify four different fictional orders, reject altered reports and refuse a physical selection argument. Each Linux job includes its generated fictional reports and their temporary journals, including the simulated SAS replies for direct orders. Keep real operator data out of these artifacts. The combined job checks distinct images and sessions, rebuilds the portable application, reconstructs one private evidence directory per report and verifies each report in a new process. Use the same reviewed build environment for byte comparison. The read-only [matrix job](https://github.com/Julesc013/disktest/blob/dev/.github/workflows/workshop.yml) stores the result as `offline-matrix`.

```sh
receipts=$(mktemp -d)
gh run download "$RUN_ID" --dir "$receipts" --pattern 'application-3.*' --pattern 'application-cli-3.*' --pattern 'workshop-linux-*' --pattern 'transfer-controls' --pattern 'delivery-controls'
python3 -B tools/check_application_matrix.py "$receipts"
```

Schema 3 also contains the seven fictional reports and their replay inputs from every Python job. Require the seven deliberately altered reports to fail, the six unsupported or incomplete invocations to return the expected reason and no new record for those refusals. The [independent reader](tools/check_application_matrix.py) checks the selected workload, observed limits, ordered effects and report contents. It reconstructs the evidence under fresh private directories, with fixed filenames and its own executable. Session IDs and report digests cannot repeat within or across the interpreter and Linux sets. This identifies mismatched or incomplete job outputs. It does not authenticate an untrusted runner.

The same check needs the [transfer measurements](docs/0.9.0/rc14/BENCH.md#capacity-and-settlement), complete request and recovery controls and the 3.12 distribution rehearsal. Preserve the exact filenames, one directory per artifact. The workflow includes the four rebuilt file identities and two installed upgrade histories in the offline matrix. A candidate must carry this current matrix in its validation attachment. Check that the verified entries all belong to the selected source.

The unscoped `tests/run_suite_08.py`, `tools/validate_cli08.py` and RC5/RC7 capture commands depend on retired modules. Reproduce those contracts in the [frozen archive](https://github.com/Julesc013/disktest/tree/96324e1034fe9fab13fee9b3ad503ff78c84dd06) only. Keep the qualification workflow blocked until its consumers can verify current receipts together with preserved historical evidence. A successful development run grants no permission to publish.

### Reproduce the operator's task

Write down what the operator should see, which launches must occur, which effects must never recur and what durable record will settle the question. Demonstrate the first wrong observation at a named revision. A test that only checks the planner's own answer can reproduce the planner's mistake.

Use the smallest complete journey that crosses the failing boundary. Keep a paired example that must still refuse work. For a renderer change include the raw event, visible output and retained transcript. For a recovery change inspect launches and resulting data separately from the decision. Challenge the verifier with one damaged witness at a time. Exercise the built package in isolation and report skipped environments and unexecuted paths alongside passes.

The [engineering review](https://github.com/Julesc013/disktest/blob/v0.9.0-rc.13/docs/ARCHITECTURE.md#rc12-review-and-rc13-priorities) gives concrete examples. The [continuation and concurrency controls](docs/0.9.0/rc12/ACCEPTANCE.md#repeat-the-extended-synthetic-controls) and [native receipt challenge](docs/0.9.0/rc12/ACCEPTANCE.md#native-receipt-challenge) are reusable across changes.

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

Exercise the selected application under real pseudo-terminals, then challenge interrupted order storage, ownership changes and fresh-process verification with substituted Linux devices and private files.

```sh
python3 -B -m tests.engine.measure_terminals
python3 -B -m tests.engine.measure_orders
python3 -B -m tests.engine.measure_direct
python3 -B -m unittest tests.engine.test_station_picker tests.engine.test_linux_station tests.engine.test_evidence_growth tests.engine.test_direct_diagnostic tests.engine.test_collect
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

**Review RC20 on dev.** The [application workflow](https://github.com/Julesc013/disktest/blob/dev/.github/workflows/workshop.yml) reads the [versioned matrix](tools/validation_lanes.py). It runs the current engine, fictional CLI orders, disposable transfer checks, Linux userspaces, four distribution formats, managed PTYs and isolated Debian boots. Read the [reproduction steps](docs/0.9.0/rc14/HANDOFF.md#current-checkpoint-and-next-integration), [operator gallery](docs/TERMINAL_GALLERY.md) and [engineering record](docs/WORK_0.9.0.md). The separate historical controller run is a regression witness. It cannot qualify the current application.

The [nonpublishing assembly](tools/qualify_candidate.py) checks the commit, run, source, delivery manifest, predecessor and expected jobs. It replays the guest consoles and terminal evidence, builds the four distributions and checks the supplied files locally. Keep the two JSON summaries and the checksum file with their workflow run. The seven release assets are the installer ZIP, portable pyz, wheel, source tar.zst, `DELIVERY_MANIFEST.json`, `VALIDATION.json` and `SHA256SUMS`. Files from another checkout or workflow cannot be substituted. The [access check](https://github.com/Julesc013/disktest/blob/dev/.github/workflows/publication-preflight.yml) on dev is separate from release verification.

**A marked commit on main can publish automatically.** The [candidate workflow](https://github.com/Julesc013/disktest/blob/dev/.github/workflows/candidate.yml) accepts a main push whose final commit message begins with `Publish DiskTest prerelease ` or a deliberate dispatch on main. Use it only for the reviewed RC20 seal. It reruns the application matrix, checks the [readiness register](docs/0.9.0/rc5/RELEASE-READINESS.json), compares rebuilt checksums and publishes the exact main commit as a prerelease. The stable and historical workflows skip the marked push. Verify the previous main tip is an ancestor, the stable 0.8.5 tag and downloads still match and the earlier candidates are intact. Leave old release branches untouched, including the earlier unpublished RC17 branch at [e2441512](https://github.com/Julesc013/disktest/commit/e24415129a93daef94d5bdea8c0f60b4947890f9). Old branch revisions can still run their own workflows. Never use them for rehearsals.

For guarded prereleases, record independent G1–G9 decisions for the frozen source. Commit the evidence before sealing the register in its own commit. `python3 -B tools/release_readiness.py --fingerprint` includes every tracked file except the register. Run `python3 -B tools/release_readiness.py --check` and verify the sealed revision. A matching interrupted draft may receive missing assets. Never replace existing assets or infer that a release is absent from an authentication or network failure. After publication, verify the seven fresh downloads and retain G10 separately. Hardware, operator and company acceptance belong to [G11](docs/0.9.0/STABLE-ACCEPTANCE.md).

Historical recovery uses the reviewed immutable allowlist in `build_historical.py`. Its public archives contain exact original runtime bytes and newly generated archival explanation/provenance; they do not import old private fixtures or claim a current regression pass. `publish_historical.py` preflights existing tag/asset identities, refuses replacement and keeps archived versions from becoming the latest release. The missing 0.6.0/0.7.0 originals remain unavailable until authentic bytes are recovered.

## alsblk release contract

DiskTest and Adaptive LSBLK share a repository. Each has its own source, checks, distribution and publication decision. Keep the work list in [TODO.md](TODO.md#alsblk-21). Changes under `source/alsblk/` require no DiskTest installation or release.

| Product | Source and release identity | Publication boundary |
| --- | --- | --- |
| DiskTest 0.9 RC20 | `source/disktest/`, `v0.9.0-rc.20` | Authorised marked commit on main. Prerelease only. Keep 0.8.5 latest. |
| DiskTest 0.9 RC16 | `source/disktest/`, `v0.9.0-rc.16` | Exact authorised candidate branch only. Prerelease, never latest. No companion release. |
| DiskTest 0.9 stable | `source/disktest/version.py`, `v0.9.0` | [Stable workflow](https://github.com/Julesc013/disktest/blob/dev/.github/workflows/release.yml) on reviewed `main` after G11. A version-path push can publish. Only DiskTest stable may advance latest. |
| Adaptive LSBLK 2.0 | Runtime 2.0 and package 2.0.0 | Preserve the [original distribution](releases/alsblk/2.0.0), 30 members, historical tag and installer support. No republication. |
| Adaptive LSBLK 2.1 | [Original tag](https://github.com/Julesc013/disktest/releases/tag/alsblk-v2.1.0) | Preserve both downloads and the [2.1 checks](docs/alsblk/validation.json). |
| Adaptive LSBLK 2.2 | [Published 2.2.0](https://github.com/Julesc013/disktest/releases/tag/alsblk-v2.2.0) | Preserve both downloads and the [2.2 checks](docs/alsblk/validation-2.2.0.json). |
| Adaptive LSBLK 2.3 | Unpublished `2.3.0-rc.2` on `work/alsblk-2.3.0` | Run the [qualification workflow](.github/workflows/alsblk.yml) on the review branch. The write job requires the dedicated product branch and separate, explicit approval. |

**Product boundary.** The technical name is `alsblk`. Use Adaptive LSBLK on screen and Adaptive List Block Devices as the full name. Use the [standalone installer and guide](docs/alsblk/README.md). Leave native `lsblk`, shell preferences and the DiskTest installer alone. Keep old 2.0 names only where historical archives, identities, compatibility tests and readers require them. `tools/verify_companion.py` pins the historical catalogue and ZIP independently of current working files. The historical companion workflow and tools serve the original distribution only.

**Setup design.** Maintain one readable `source/alsblk/alsblk.py`. The released script must equal the checkout file and the program in the setup ZIP. Dispatch maintenance before configuration and backend lookup. The ZIP checks its contents, the shell bridge preserves existing commands and Python owns the decisions and writes. Keep bare operands native. Use `--setup ACTION` and retain `--auto-setup`. No command requires another DiskTest product, alters aliases or contacts an update service.

**Ownership.** A local upgrade is initiated by the new media. A rollback swaps verified active and previous selections. A recovery settles a recorded version change. A repair restores recorded bytes, permissions or a missing link without selecting a new version. Exact repair inputs are data and must never be executed. Keep the existing receipt readable by 2.2. Neither the installer nor a future package may take over unrelated installations.

**Candidate.** On the product work branch, start the commit subject with `Verify alsblk`. Run the [documented checks](docs/alsblk/README.md#reproduce-the-software-checks). Verify the source and installed command, synthetic PTY sessions, 2.0 presentation fixtures, user and simulated system installation, adverse cases and two deterministic rebuilds. Require independent runtime and delivery review of the same commit. Rehearse upgrades with both historical ZIPs pinned to their existing receipts. Keep the 2.3 candidate unpublished. After approval, update the program, workflow version and examples to stable 2.3.0, replace the candidate notice and use absolute stable-tag guide links in the publication notes, test RC-to-final upgrade and qualify the exact new bytes on `alsblk` using the same verification prefix. Repeat independent reviews and record each reviewer's identifier, scope, commands, result, qualification run, frozen commit and both SHA-256 digests in `docs/alsblk/validation-2.3.0.json`. Document simulated cases as such. Recheck changed inputs before publication.

**Publication.** Only an explicitly authorised push to `alsblk` with the exact message `Release alsblk 2.3.0` can run the write job. That single commit must follow the reviewed candidate and change only the validation record. Requalify the exact release commit. Check the repository, ref, tip, tag absence, candidate jobs, reviews, digests and existing DiskTest latest release before writing. A changed input or existing public tag stops publication. Resume only an identical draft and fill only missing assets. Compare downloads byte for byte before publishing and again afterwards. Keep exactly `alsblk.py` and `alsblk-setup-v2.3.0.zip` as uploaded assets. Check the final tag target, published status and unchanged latest pointer. Correct a published defect with a new version.
