# DiskTest development instructions

**Start with [TODO.md](TODO.md).** It is the only active plan for DiskTest 0.9 and the independent Adaptive LSBLK work. Read the [recovery commands](docs/0.9.0/rc14/HANDOFF.md) on current `dev` and inspect remote refs before editing. Follow the [planning rules](CONTRIBUTING.md#one-work-queue). Update existing records in place. No new per-candidate planning folders, competing lists or chat-only instructions. Use product and version names throughout.

**0.9 restart, 30 December 2026.** For the replacement follow the [current decisions](docs/0.9.0/rc14/DECISIONS.md#restart-decisions), [source design](docs/ARCHITECTURE.md) and [paired examples](docs/0.9.0/rc14/ACCEPTANCE.md#restart-examples). Start on an isolated work branch. The earlier package and test command below apply to the earlier tree. Keep receipt history and current release protections. A simulated pass supplies no hardware or release authority.

**RC14 application development.** Run `python3 -IB -m unittest discover -s tests/engine -t .` from the root. Use the single [authored application](source/disktest/README.md). Keep every test on fake hosts, scripted observations and disposable files. The prior controller is preserved in [Git](https://github.com/Julesc013/disktest/tree/archive/rc13-runtime). Its behaviour supplies historical witnesses only. Preserve concurrent work.

## How to change a decision

1. Name a W14 task and the [acceptance examples](docs/0.9.0/rc14/ACCEPTANCE.md) it changes. Describe one complete operator journey, the first divergent event, expected effect and a counterexample. Record any site decision still needed. Keep the old transcript as a witness, never assume the old grade is correct.
2. Commit the failing case and a paired adverse control on a work branch before changing behaviour. Use fakes, simulated clocks and disposable regular files for engineering checks. Do not publish real order numbers, identifiers, customer data, internal work instructions or private logs.
3. Start with the [new engine contract](docs/0.9.0/rc14/ENGINE.md). Keep one session owner, one policy resolver and one assessor. No imports, adapters or stored authority from the old controller. Prove any transplanted pure routine on an independent corpus. Keep the launchable program coherent through cutover. Delete superseded paths when switching.
4. Use `python3 -IB docs/0.9.0/rc14/cases/check_ranges.py` for the planning examples only. Preserve old cases with an explicit decision to retain, replace or retire each expectation. For the frozen controller, run `python3 -B tools/check_rc13_plan.py --baseline PATH` against the named predecessor. An inventory check does not demonstrate acceptance.
5. Follow the [remote checkpoint protocol](docs/0.9.0/rc10/CHECKPOINTS.md) with current refs. Commit recoverable increments and confirm the remote SHA independently. Record the input, result, failed or skipped checks, remaining work and next concrete action. Never overwrite intervening changes.

## Standing constraints

- Follow the [procedure](docs/0.9.0/rc14/PROCEDURE.md) and [workshop contract](docs/0.9.0/rc14/WORKSHOP.md). Distinguish observed facts, permission, settled effects, current coverage and drive grade. Unknown or changed identity, use, ownership or writer settlement cannot authorise another effect. Retain attributable failures until resolved by their own rule. A host error alone cannot condemn a drive. Temperature alone is advisory with thermal safeguards disabled.
- Replace rigid settlement order with explicit dependencies. Pursue independent safe work, revisit gaps, preserve exact ranges and collect fresh final evidence. No HOLD grade, manual-retry dependency or new FAST grade. Never introduce low-level formatting, PI changes, speculative ownership clearing or firmware and security changes as fallbacks. Test-drive failure grants no extra authority.
- Preserve the [Adaptive LSBLK 2.0.0 distribution](https://github.com/Julesc013/disktest/tree/dev/releases/alsblk/2.0.0) byte for byte. Leave `source/alsblk/` at runtime 2.0 during RC14. Follow the [separate companion contract](CONTRIBUTING.md#adaptive-lsblk-release-contract) for 2.1. Verify current bytes with `tools/verify_companion.py` and `tools/qualify_companion.py`. Keep the shared-target protection effective during transition. Do not import previous operator choices as approval or require old internal APIs.
- Preserve private off-target diagnostic evidence and independent screen and operator-file controls. Record actual command, time, memory, byte costs, adverse controls and unexecuted paths. Separate simulation, native disposable files, userspace compatibility and physical evidence.
- No real devices, unattended deployment or publication are authorised by a plan. Preserve main, historical tags, assets and receipts. Inspect automatic publication and use distinct exact-source checks for each future release. [Stable qualification](docs/0.9.0/STABLE-ACCEPTANCE.md) remains separate. The RC13 archive is a historical failure, never a validation precedent.

## Independent review for every non-stable release

Use independent review bots or subagents for every non-stable release, including development builds offered for release, alphas, betas and release candidates. The implementer cannot approve their own gates. Assign reviewers a read-only frozen commit, require reproducible positive and negative checks and retain their findings. Resolve blockers and have the independent reviewers recheck the affected input before publication. A CI success alone does not count as an independent decision.

For each new DiskTest prerelease gate, record the reviewer under `independent_review` with `kind` set to `bot` or `subagent`, the reviewer’s `id`, the full frozen `source_commit` and `independent` set to true. Link the actual records and hashes. The publication guard checks the declaration and evidence binding. The maintainer remains responsible for confirming independence. Preserve historical receipts. Stable releases follow their existing human, physical, operator and company acceptance rules.

## Mandatory public Markdown and release formatting

- Use one uninterrupted source line per prose paragraph and per prose list item. Never insert hard wraps at 72, 80, 100, 120 or any other column limit; let GitHub, browsers and editors wrap visually.
- Preserve paragraph boundaries, headings, lists, tables, fenced/indented code, commands, deliberate semantic line breaks and original audit evidence; do not blindly join structured lines. Terminal output width limits do not apply to documentation source.
- GitHub release bodies must begin with substantive content, not a heading repeating the release title, product/version or release name. Subsequent meaningful section headings are welcome.
- Apply these rules to README files, guides, roadmaps, changelogs, release notes, public issues/PR text and generated public Markdown. Review changed Markdown source and the rendered release body before committing or publishing; remove unnecessary existing hard wraps in edited documentation without changing meaning. Reject formatting regressions even when generated by an agent or formatter.
- Preserve published tags, package bytes and original qualification receipts; make formatting-only repairs to maintained source, not historical evidence.
