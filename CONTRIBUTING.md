# Contributing to DiskTest

DiskTest is a storage-testing tool with destructive operations. Changes must preserve the distinction between an observed fact, permission to perform an operation, completed coverage, and acceptance of a drive.

## One work queue

Use the product name and version for development and release work. [TODO.md](TODO.md) is the one place to identify the next job, what remains, what closed and what depends on a decision. Keep planning in the existing files. A new release number is no reason to create another planning directory. Historical records remain attached to their inputs. Bring any newly actionable finding into the queue once with a link to its source.

| Information | Where it belongs | Update rule |
| --- | --- | --- |
| Scope, priority, dependency, blocked reason, acceptance IDs, status | [Root queue](TODO.md) | Give a job one stable reference. Keep the next action first. Link the tested commit and outcome when closing. Mark replacements and deferrals explicitly. |
| Release purpose, scope, optional capabilities | [Roadmap](docs/ROADMAP.md) | Update the affected release row in place. Keep status and scheduling in the root queue. |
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
python3 -B tools/check_public_markdown.py --version 0.9.0-rc.26
python3 -B tools/direct_publish.py --prepare dist
python3 -B tools/verify_companion.py
python3 -B tools/qualify_companion.py --output evidence/companion.json
```

Use a fresh output directory. The last check expects a clean committed tree and the companion's Bash and Zsh dependencies. See the [offline guest](.github/workflows/direct-order.yml) for dependencies and the separate disposable station. Only B15, the future picker, is deferred. Tests outside those paths include historical implementations. Discovering all historical tests together does not exercise a single product.

## Review boundaries

Use [the evidence map](docs/0.9.0/QUALIFICATION-STATUS.md#rc26-software-review) and compare an actual permitted order with its adverse twin. A real workshop order requires an independent hardware decision. Keep private identifiers and complete native diagnostics outside public commits.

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

Validate the exact commit and its runnable files. [The build](tools/direct_archive.py) emits the portable single file, setup ZIP and curated source ZIP without build-time dependencies. The [candidate check](tools/direct_publish.py) creates optional checksums and checks the tested guest bytes. It uses the [immutable draft transaction](tools/publish_release.py) to verify the target commit, latest stable release, draft metadata and every asset.

When changing the candidate version, check the workflow trigger, release notes, filenames, version, channel and [branch choice](tools/publish_release.py) together. Run `python3 -IB -m unittest discover -s tests -p test_product_publication_090.py -v` against the simulated service. Check refusal on the wrong branch, a complete draft on the intended branch, a repeat without modification and unchanged stable selection. The access preflight only establishes access and draft visibility.

Record independent G1–G9 decisions on the frozen revision, then commit the evidence. `python3 -B tools/release_readiness.py --fingerprint` covers all tracked inputs except the register. Seal that register separately. Use `python3 -B tools/release_readiness.py --check` before promotion.

**A marked commit on main can publish automatically.** The [candidate workflow](.github/workflows/candidate.yml) requires the exact release route. Check explicit owner authorisation, source, readiness and remote tips before advancing main. Never move an existing tag or replace released bytes. Verify every published file and retain G10 separately. Hardware, operator and company acceptance remain in [G11](docs/0.9.0/STABLE-ACCEPTANCE.md). The earlier release procedures remain [in Git](https://github.com/Julesc013/disktest/blob/v0.9.0-rc.23/CONTRIBUTING.md#releases).

## Adaptive LSBLK release contract

Each product has its own release authority, source inventory, version, commands, package builder, qualification evidence and uninstall boundary. An installer or runtime for one product must work without the others. Preserve the [older contract](https://github.com/Julesc013/disktest/blob/fe94c79c863d17a7993e0ec16ed2c2202032ec1e/CONTRIBUTING.md#adaptive-lsblk-release-contract) for historical reproduction. The old joint installer and coordinated release assumption no longer define the plan.

| Product | Product release references | Source boundary for integration |
| --- | --- | --- |
| DiskTest | [0.8.5 stable](https://github.com/Julesc013/disktest/releases/tag/v0.8.5) and [0.9 RC26](https://github.com/Julesc013/disktest/releases/tag/v0.9.0-rc.26) | `source/disktest/`, its own entry, delivery and tests. Release family `vX.Y.Z` with an explicit channel. |
| Adaptive LSBLK | [2.3.0](https://github.com/Julesc013/disktest/releases/tag/alsblk-v2.3.0) on the dedicated branch | `source/alsblk/` and product tests, docs and builders. Preserve the original [2.0.0 archive](releases/alsblk/2.0.0) separately. New tags use `alsblk-vX.Y.Z`. |
| DiskTwin | [0.5.0](https://github.com/Julesc013/disktest/releases/tag/disktwin-v0.5.0) on the dedicated branch | `source/disktwin/` and product tests, docs and builders. Use `disktwin-vX.Y.Z`. |

## Source and release ownership

**Current hazard.** The [candidate](.github/workflows/candidate.yml) and [stable](.github/workflows/release.yml) publishers have main push triggers. The direct publisher and existing receipt checks also bind publication to their current input and branch. Keep the present checks effective until their replacements pass. The following is the target model. The transition belongs to [the queue](TODO.md#release-governance-and-scope).

1. Make branch pushes run checks only. Prove that an ordinary push, version edit, old marker message or wrong channel cannot publish. Require explicit product, channel, tag, frozen commit and authority for a publication. Verify the publisher, workflow, branch restrictions, candidate identity and negative controls as one change.
2. Put integrated development on `dev`. Use short product branches for unfinished work. Import only reviewed product files and reconcile shared docs, workflows and builders explicitly. Keep one editable copy per product on each integration branch. Recheck old product tips before retiring them. Leave published tags, archives and historical receipts untouched.
3. Promote only the reviewed stable product and necessary shared inputs on a main-based staging revision. Recheck all affected products on the actual composition. Publish and verify the approved stable revision before advancing the stable source view. If the base moves, re-evaluate the composed result. Correct a bad promotion with a forward product change. Never promote unrelated experiments or reset published history.
4. For each public branch snapshot, identify each product’s entry, actual version, release status and documentation in the root guide. Exercise the downloaded tree without Git and with siblings removed. A repository snapshot includes other projects. Curated product source ZIPs must be independently complete.
5. Keep GitHub’s repository-wide latest designation for DiskTest stable. Use explicit product tag families and numeric version order for any future online selector. Exclude drafts and unintended channels. Never automatically install another product. Record the exact commit, selected files and package digests for reproducibility.

**Integration checks.** The [combined build trial](docs/WORK_0.9.0.md#1-january-2027--inline-picker-and-command-review) exposed a dependency on the frozen alsblk layout in the old companion verifier. Before updating that directory, verify the original 2.0.0 ZIP and catalogue independently of active source and keep the altered-member rejection. Port the matching tests and tools with each product. Review every remaining reference to `install.py`, `lsblk-auto.py`, old version constants, product validation records and workflow branch filters. Never combine two source inventories by copying over a populated package directory.

Keep the complete release records alongside their exact published input. A source-only rebuild can reproduce the deliverables while a release-only validation record and its associated checksum list differ. Verify the two kinds separately. Rebuild each sibling with and without the product under change, compare its payload, start it in an isolated directory and test removal in both orders under one prefix. Prove unrelated changes cannot trigger publishing or change another product's selected executable.

**Setup ownership.** DiskTest owns `source/disktest/setup/`. DiskTwin assembles its separate `source/disktwin/setup.py` into its portable script. Adaptive LSBLK keeps the implementation in `alsblk.py`, with a small shell entry in the setup ZIP. See the [source and delivery boundaries](docs/ARCHITECTURE.md#why-setup-stays-separate). Each accepts complete local media without either sibling. Start with the same external checks for offline install, update, failed update, rollback or documented recovery, relocation where supported and product-only removal. Repeat with an absent or damaged sibling. Share a test fixture after two uses. Share shipped code only when two products need exactly the same operation and can carry and verify their own copy without a shared installation, import or release. Keep acceptance criteria independent.

Reuse test helpers outside the shipped programs when two consumers need the same thing, for example a recording executable, temporary software prefix, fake clock, terminal driver or package inspector. Keep expected effects and grade decisions independent of production code. Run focused product checks on a local edit and all affected suites on a shared change. Verify both that a sibling-only edit leaves a package unchanged and that a shared build input is detected. Continue sealing the whole reviewed revision until independent scoping has been demonstrated.
