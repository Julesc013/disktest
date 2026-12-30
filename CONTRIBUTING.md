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

Check the current `dev` tip, read the [current design](docs/ARCHITECTURE.md) and select the first unproved boundary. Use the [historic tree](https://github.com/Julesc013/disktest/tree/v0.9.0-rc.23) to recover a witness. Keep failed input and the independent expected effect when replacing an obsolete test.

## Choose the entry point

`run.py` and the PYZ start the same [application](source/disktest/README.md). Use `--version` with no privileges to check a build. Work with temporary files and emulated targets. Do not run tests against a developer machine's storage. The [former setup and integration tools](https://github.com/Julesc013/disktest/blob/v0.9.0-rc.23/CONTRIBUTING.md) remain relevant to legacy products and the separate companion.

## Run the software suite

```sh
python3 -IB -m unittest discover -s tests/engine -t . -v
python3 -IB tests/engine/fixtures/gpt_probe.py
python3 -B tools/check_public_markdown.py --version 0.9.0-rc.24
python3 -B tools/direct_publish.py --prepare dist
python3 -B tools/verify_companion.py
python3 -B tools/qualify_companion.py --output evidence/companion.json
```

Use a fresh output directory. The last check expects a clean committed tree and the companion's Bash and Zsh dependencies. See the [offline guest](.github/workflows/direct-order.yml) for dependencies and the separate disposable station. Only B15, the future picker, is deferred. Tests outside those paths include historical implementations. Discovering all historical tests together does not exercise a single product.

## Review boundaries

Use [the evidence map](docs/0.9.0/QUALIFICATION-STATUS.md#rc24-software-review) and compare an actual permitted order with its adverse twin. A real workshop order requires an independent hardware decision. Keep private identifiers and complete native diagnostics outside public commits.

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

Validate the exact commit and its runnable files. [The build](tools/direct_archive.py) emits the portable single file and source ZIP without build-time dependencies. The [candidate check](tools/direct_publish.py) creates optional checksums and checks the tested guest bytes. It uses the [immutable draft transaction](tools/publish_release.py) to verify the target commit, latest stable release, draft metadata and every asset.

Record independent G1–G9 decisions on the frozen revision, then commit the evidence. `python3 -B tools/release_readiness.py --fingerprint` covers all tracked inputs except the register. Seal that register separately. Use `python3 -B tools/release_readiness.py --check` before promotion.

**A marked commit on main can publish automatically.** The [candidate workflow](.github/workflows/candidate.yml) requires the exact release route. Check explicit owner authorisation, source, readiness and remote tips before advancing main. Never move an existing tag or replace released bytes. Verify every published file and retain G10 separately. Hardware, operator and company acceptance remain in [G11](docs/0.9.0/STABLE-ACCEPTANCE.md). The earlier release procedures remain [in Git](https://github.com/Julesc013/disktest/blob/v0.9.0-rc.23/CONTRIBUTING.md#releases).

## Adaptive LSBLK release contract

DiskTest and Adaptive LSBLK share a repository and installer. Each product has its own source selection, identity, tests, assets and release decision. Keep the work list in [TODO.md](TODO.md). The table separates current behaviour from the intended stable release.

| Product | Source and release identity | Publication boundary |
| --- | --- | --- |
| DiskTest 0.9 RC20 | `source/disktest/`, `v0.9.0-rc.20` | Authorised marked commit on main. Prerelease only. Keep 0.8.5 latest. |
| DiskTest 0.9 RC16 | `source/disktest/`, `v0.9.0-rc.16` | Exact authorised candidate branch only. Prerelease, never latest. No companion release. |
| DiskTest 0.9 stable | `source/disktest/version.py`, `v0.9.0` | [Stable workflow](https://github.com/Julesc013/disktest/blob/dev/.github/workflows/release.yml) on reviewed `main` after G11. A version-path push can publish. Only DiskTest stable may advance latest. |
| Adaptive LSBLK 2.0 | Runtime 2.0, package 2.0.0, `adaptive-lsblk-v2.0.0` | Preserve the [frozen original](https://github.com/Julesc013/disktest/tree/dev/releases/alsblk/2.0.0), member catalogue, hashes, old installer route and historical tag. No republication. |
| Adaptive LSBLK 2.1 planned | `source/alsblk/`, runtime 2.1, package 2.1.0, `adaptive-lsblk-v2.1.0` | Separate explicit companion dispatch for the same verified post-merge `main` SHA as DiskTest 0.9.0. Independent stable release with `make_latest=false`. This route is not implemented. |

**Current constraints.** The [companion workflow](https://github.com/Julesc013/disktest/blob/dev/.github/workflows/companion.yml) and both `tools/publish_companion.py` and `tools/publish_release.py` pin the 2.0.0 route. `tools/verify_companion.py` compares the two working files with the original 30-member ZIP. `tools/build_companion.py`, `tools/qualify_companion.py` and `install.py` also bind versions, filenames, counts or hashes. A renderer edit alone breaks that contract. DiskTest's distribution excludes the companion inputs through `tools/build_release.py`. Keep the product optional and separately installable.

**Proposed version handling.** Before editing the renderer, separate verification of the immutable 2.0 archive and members from validation of current source. Preserve the original checks against the frozen bytes. Use one versioned companion manifest for reviewed source, package, runtime, archive, installer, catalogue, notes, tag and digests. Consumers must reject unknown or inconsistent values. Independently verify the built bytes against the source and product-specific expectations. Test a clean install, both upgrade directions, removal of either product, shared installer ownership, existing user aliases and settings. Prove DiskTest works without the companion and neither update path accepts the other product.

**Reported live input defect.** The [2.0 entry point](https://github.com/Julesc013/disktest/blob/8c4329cfc15190a751320149c06390ae702e0d80/source/alsblk/lsblk-auto.py) already recognises leading `--live` and `--auto-live`. The failing invocation and cause remain unverified. Preserve the operator's actual arguments, shell resolution, active build and terminal state when available. Compare direct execution, managed `lsblk-auto`, activated Bash and Zsh `lsblk`, pre-existing aliases and explicit native invocation. Capture arguments at a fake backend, exercise terminal input, refresh, resize, interruption, cleanup and redirected output. Extend the [existing terminal tests](https://github.com/Julesc013/disktest/blob/dev/tests/alsblk/independent_live.py) with the installed path. Retain the ordinary snapshot and native option controls.

**Proposed publication sequence.** Stage both products before the stable freeze. Validate shared changes for both, independently rebuild and qualify each on the exact merged SHA and bind each receipt to its product and inputs. Finish and verify DiskTest publication before a separate, version-checked companion invocation so changes to latest cannot race. Recheck the requested SHA, `main` tip, matching DiskTest stable tag and latest pointer before companion writes. If the input moved, stop and reconcile the intended source. Never silently substitute the new tip. Keep separate manifests, checksums, validation receipts, notes and downloads. A companion retry must leave DiskTest untouched. Exercise dry runs with the wrong branch, stale SHA, mixed assets, old receipt, existing tag, interrupted draft and duplicate invocation. Only fill missing identical draft assets. A published correction requires a new version.
