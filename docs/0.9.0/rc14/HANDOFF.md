# DiskTest 0.9 application handoff

## Restart checkout

**30 December 2026 · W14-01–08.** Resume on `work/0.9/direct-order`. It descends from [the approved plan at a0a437d8](https://github.com/Julesc013/disktest/commit/a0a437d8a28ade51d06bb1586503b70585945958). The [reviewed decisions](DECISIONS.md#restart-decisions) and [application outlines](https://github.com/Julesc013/disktest/tree/1c25af47d520f7f4fee2e7d3c8d3a974fb8a66c9/direct) include the final clarifications. [TODO.md](../../../TODO.md#next-action) is the only active queue. The [first cases](ACCEPTANCE.md#restart-examples) and [procedure](PROCEDURE.md#restart-procedure) specify expected behaviour. Qualification results require execution.

### Get the correct files

Use a fresh checkout or resume the existing branch after inspecting changes. Do not recreate the work branch from an older `dev` or reset an existing worktree. The repository-root `run.py`, `source/disktest`, `install.py` and `tests/engine` belong to RC23 until cutover.

```sh
git clone --single-branch --branch work/0.9/direct-order https://github.com/Julesc013/disktest.git disktest-direct
cd disktest-direct
git status --short --branch
git rev-parse HEAD
git log -4 --oneline
git ls-remote --heads origin dev main work/0.9/direct-order disktwin
```

Read `AGENTS.md`, `TODO.md` and `direct/README.md`. Check intervening changes before editing. Branch-only documentation links into the new code use GitHub because the current release archive excludes that tree. Use the checked-out files when developing.

```sh
cd direct
python3 -IB -m unittest discover -s tests -t . -v
python3 -IB tests/fixtures/gpt_probe.py
```

At the planning checkpoint the direct suite has seven passing structure and input checks and sixteen deliberately pending behaviours. The separate GPT experiment needs Linux `wipefs`. It accepts no target. The disabled entry will refuse all invocations. Do not treat that message, the experiment or the previous suite as an implemented journey.

### First implementation commit

1. On owner Go, replace the explicit skip in `direct/tests/test_journey.py` with B01. Use `direct/tests/fixtures/intake.json` and supply target observations from the test boundary. Use the actual argument reader and order sequence. A fake identity must terminate at a disposable regular file that the harness owns. No host block devices or runtime demo switch. Include B02 and B03 from `test_device.py`. Run from `direct/` using `python3 -IB -m unittest discover -s tests -t . -p test_journey.py -v` and the full direct suite.
2. Require a meaningful failure at the first missing operation, with expected command, observed action, original error and forbidden effect. Missing imports or solely observing the planning refusal are insufficient. Capture the expected script of external observations, justifiable actions, ranges and checks independently. Commit the failing witness on the work branch and push it before the correction.
3. Wire the smallest structure that carries a typed reference through initial facts, policy, one reviewed Start, one covered extent, final health and assessment. Replace the relevant `NotImplementedError` bodies. Remove each temporary refusal assertion when its replacement case is live. Recheck the unmodified positive and adverse inputs. Keep the import-origin test.
4. Follow the [implementation order](../../../TODO.md#implementation-and-verification) to include mounted data, interruptions, GPT, ext4, per-order isolation and packaging. Preserve the last known-good commit and first unexpected transition after each increment. Keep unanswered hardware-specific issues visible.
5. Before interpreting a guest result, verify the guest actually received `direct/source/disktest` or the corresponding newly built PYZ. The [old build script](https://github.com/Julesc013/disktest/blob/a0a437d8a28ade51d06bb1586503b70585945958/tools/guest/build.sh) explicitly archives the old root application. Verify the exact loaded package origin and contents, run the same journey and adverse controls using only synthetic targets, and distinguish elapsed, simulated and tool evidence. Avoid dispatching an old release workflow as a replacement test.

### Cutover and recovery

The work tree is independently testable. No release workflow automatically runs for a push to this branch. Do not point the public launcher at unfinished source. At cutover replace the root runtime and its matching test/build inputs together, remove the temporary nesting, recheck actual imports from an empty directory and repeat the complete order with identical evidence. Retain prior revisions in Git. Keep Adaptive LSBLK, DiskTwin, unrelated work and past releases separate. No old test discovery or release packaging may silently pick a different program. Independent prerelease review, owner authorisation and physical acceptance are separate.

### What the previous investigation established

The RC23 workshop record included an accepted order followed by loss of authority at baseline roughly 12 seconds after approval. There was no credited long transfer. The underlying exception at that transition was not retained. Other attempts exposed missing process descriptors. Scripted observations reproduced the ability of an unrelated disappearing descriptor to block a baseline. Preserve a real writer as the adverse control. Neither a new menu nor a generic catch-and-continue fixes both cases.

The first execution error needs its actual failing boundary, operation, target snapshot, status or error, elapsed time, last completed fact, unresolved effect and next action. Record these before converting to a high-level outcome. Keep customer identifiers, raw sessions, order text, photographs and device captures private. Never publish raw media.

## Historical handoffs through RC23

Read [AGENTS.md](../../../AGENTS.md) and [the root queue](../../../TODO.md) on current `dev`. The queue owns the order and status of every job. This page explains how to resume, reproduce the evidence and check a completed change. The [findings](REVIEW.md), [decisions](DECISIONS.md), [engine contracts](ENGINE.md#integration-decisions-after-the-restart-review) and [acceptance cases](ACCEPTANCE.md) are in the same checkout.

**Review input, 29 December 2026.** The launcher uses the single `source/disktest` package. Keep the controller archive and release authority separate from this application.

## RC21 baseline for RC22

Use the [published source](https://github.com/Julesc013/disktest/tree/52d5859a1bfa9739858e446cf8b31788d253322e), [focused verification](receipts/publication-52d5859a/README.md) and [one active plan](../../../TODO.md#next-action). Check live refs before editing. The publication and guest experiments on the station work branch are separate from the release payload. Do not merge their one-off workflows into dev. Record the exact starting commit and the first divergent event before changing behaviour.

```sh
git rev-parse HEAD 'v0.9.0-rc.21^{commit}'
python3 -B -m unittest tests.engine.test_{mount_coverage,station_recovery,station_picker,station_mounts,intake_views,output_contract,installed_orders,skip_boundary,failure_closeout,application,distribution_entry}
python3 -B -m unittest tests.engine.test_{direct_order,order_matrix,diagnostic_order,sat_order,procedure,order_obligations,order_menu}
(cd docs/0.9.0/rc14/receipts/publication-52d5859a && sha256sum -c SHA256SUMS)
```

The commands use Bash brace expansion and disposable targets. Run the receipt comparison on dev. For package reproduction make a separate clean checkout of the tag and build outside it. On the physical station first compare the version and initial private diagnostic stage. A scan failure, a completed scan without a supported row, a refusal after choice and a drive health failure require different action. Keep the raw log private.

## Reproduce station admission

**W14-01/03/04/05/06/07/08 · A04–A31.** The [queue](../../../TODO.md#physical-station-recovery) owns release order. These checks are engineering work on fictional targets. Start at [RC19](https://github.com/Julesc013/disktest/commit/8d7a935f38259489ebce7d1e5975914ebbfec466) for history and [69ef74f5](https://github.com/Julesc013/disktest/commit/69ef74f586036d25b2f1d0777265aaf6cd32bd02) for the original distribution worktree. The station work is isolated on `work/rc21/physical-station`. Check live `dev`, `main`, tags and the setup owner's active release before reconciling. Preserve the distribution changes when integrating the queue and work log. The branch name does not reserve the next version.

1. Inspect the [failing expectations](https://github.com/Julesc013/disktest/commit/decd4df2926af149a2ea6b42c835538fbd21bea0). On that commit the first command below exposes the missing diagnostic distinctions, misleading names, disappearing panel and old rank. The [coverage message](https://github.com/Julesc013/disktest/commit/c37f61fc74d7b6a7493ee04f211e5376f6d12ec0) changes no permission. The [picker change](https://github.com/Julesc013/disktest/commit/7ee9d68a99322254754de5d2861f16a3e74e3ac9) changes presentation and input navigation.
2. In a clean checkout run these commands as an ordinary user with the repository test dependencies. Keep reports outside the tree. The foreground tests substitute a fictional host, firmware and controlled I/O on private temporary files. They do not use the workstation's physical targets.
3. Compare the first missing event against the [ownership table](ENGINE.md#station-admission-and-the-first-command). If the only events are open, station, scan-failed, cancelled and close, stop investigating the drive's SMART command. The drive was never selected. If scan-complete is present with zero eligible rows, examine per-device exclusions, unsupported routes and first-boot setup. If selected appears without acquired, inspect the station binding and native preflight. If acquired appears, follow intake, approval, the first actual command, settlement and review in order.

```sh
python3 -B -m unittest tests.engine.test_station_recovery.Observation tests.engine.test_station_recovery.DriveChoice tests.engine.test_intake_views
python3 -B -m unittest tests.engine.test_station_recovery tests.engine.test_station_picker tests.engine.test_intake_views tests.engine.test_station_mounts tests.engine.test_installed_orders tests.engine.test_output_contract
python3 -B -m unittest tests.engine.test_linux_view tests.engine.test_linux_owner tests.engine.test_linux_station tests.engine.test_station_continuity tests.engine.test_station_recheck tests.engine.test_topology
python3 -B -m unittest tests.engine.test_live_interrupt tests.engine.test_skip_boundary tests.engine.test_order_menu tests.engine.test_held_terminals tests.engine.test_sat_order tests.engine.test_direct_order tests.engine.test_direct_recovery tests.engine.test_direct_ssd
python3 -IB docs/0.9.0/rc14/cases/check_ranges.py
```

**First new guest comparison.** In the [installed guest](https://github.com/Julesc013/disktest/blob/8d7a935f38259489ebce7d1e5975914ebbfec466/tools/guest/init.sh#L72-L106), preserve the existing live service confined under `/empty`. Repeat the same workload with a confined directory below a separate, identified non-target filesystem. Verify zero bytes for the service throughout. Change only the mount arrangement or task namespace in each variant. For the adverse counterpart put an independently observable use on the test device or partition and verify an unchanged image. Test a non-empty complete namespace peer and an unproved empty namespace separately. The existing guest called `namespaces` checks NVMe namespace identifiers and cannot answer a task mount question.

**First full path.** Retain [installed operator input](https://github.com/Julesc013/disktest/blob/8d7a935f38259489ebce7d1e5975914ebbfec466/tools/guest/terminal.py) and the [independent image checks](https://github.com/Julesc013/disktest/blob/8d7a935f38259489ebce7d1e5975914ebbfec466/tools/guest/boot.sh#L112-L158). Exercise orderread with designation and Refresh, orderwrite, ordersat, ordersatbad, orderssd, orderbusy, orderpeer, orderpause, ordersmart and orderfault. Retain independent controller counters, neighbouring image hashes, post-shutdown target bytes and opposite-grade rejection. Add the verified temporary entry to that journey. Do not replace real terminal interaction with a supplied device or automatic consent. An unpublished candidate cannot prove the public online handoff. Record any controlled substitution, then repeat on the actual published bytes.

**Release boundary.** Reconcile the final source with the current version, [active queue](../../../TODO.md#next-action), application fingerprint, required evidence and supported paths. Run the complete suite, package checks, clean and edited upgrades, rollback and companion checks. Review one frozen application independently for station, operator and delivery behaviour. Use the [development workflow](https://github.com/Julesc013/disktest/blob/48564c2103b91da2d04dcef8edd47bfe0601afe4/.github/workflows/workshop.yml) for engineering checks. The [main candidate workflow](https://github.com/Julesc013/disktest/blob/48564c2103b91da2d04dcef8edd47bfe0601afe4/.github/workflows/candidate.yml) can publish. Never use it to probe a change. Follow the release protocol only with explicit release authority. Keep any unverified hardware claim open.

## RC20 delivery checkpoint

The [release](https://github.com/Julesc013/disktest/releases/tag/v0.9.0-rc.20) is complete. Reproduce [the public verification](receipts/publication-d32136ae/README.md) on the tag. The exact release register is sealed there. Development has new evidence and an open register. Resume at [the active plan](../../../TODO.md#next-action). Keep the original edited tree while testing a new installation in a separate prefix. Leave the release, historical tags and stable assets unchanged.

## RC20 verification

Start from [69ef74f5](https://github.com/Julesc013/disktest/commit/69ef74f586036d25b2f1d0777265aaf6cd32bd02) for the reviewed application and [the underlying reviews](receipts/69ef74f5/README.md) for independent findings. The seal covers the tracked evidence and the current documentation as separate inputs. Check the final readiness register, public release metadata and fresh downloads before recording G10. Preserve the earlier stable release, tags and operator files.

Use [the active plan](../../../TODO.md#next-action) and [operator journey](../../INSTALLATION.md#use-the-menu-or-a-command). Source changes cover setup, formats and entry only. Run `python3 -IB -m unittest discover -s tests/engine -t .` in a clean checkout. Build all formats with `python3 -B tools/build_formats.py --expect-version 0.9.0-rc.20 --output-dir ../candidate`. Verify each version, installation and fictional order in disposable prefixes. Verify the published [RC19](https://github.com/Julesc013/disktest/releases/tag/v0.9.0-rc.19) predecessor and earlier baselines before promotion.

The reproduction below documents the earlier failure. Use the new downloaded entry on the same synthetic edited prefix to check that the new installation succeeds, the old bytes survive cleanup and the new smoke result agrees. Never exercise the station hardware to test setup.

## RC19 verification

Read [the current engineering record](../../WORK_0.9.0.md#30-december-2026-aedt--rc19-controls-and-recovery) and [the work queue](../../../TODO.md#next-action). Reproduce the live cases with `python3 -B -m unittest tests.engine.test_live_interrupt tests.engine.test_order_menu tests.engine.test_feasibility tests.engine.test_overnight_routes`. Run the full engine suite from a clean checkout. For the hosted equivalent, use `python3 -IB tests/run_suite_08.py --application --jobs 3 --report-json /tmp/disktest-rc19-results.json` with the test utilities installed. Confirm no missing methods, skips or failures. Check the guest orders console for both interrupted settings and Resume. Verify a system upgrade from RC18 and the five managed rollback paths.

Require the three independent reviews on one application commit. Recheck any change to the application. Verify all fingerprints, workflow conclusions, tag targets and the previous stable release before moving main. Publication requires a marked commit and a successful rerun on main. Record public verification separately. Do not use the previous release as evidence for these changes.

## Reproduce the setup refusal

**W14-08 · A30/A31 · Historical witness.** Read the [queue](../../../TODO.md#disktest-09-rc22-setup-plan), [audit](../../WORK_0.9.0.md#setup-audit-on-the-rc19-source) and [proposed cases](ACCEPTANCE.md#setup-acceptance). Reconcile the current remote refs and preserve any ongoing release work. Use a clean disposable checkout of `8d7a935f38259489ebce7d1e5975914ebbfec466` for the observations below. The old result is expected only for the named commit. Keep the first failing and paired passing tests on a work branch before implementing changes.

Run the focused suites from that checkout as an ordinary user with the release tools available. Store reports outside the source tree.

```sh
python3 -IBS -c 'import sys,unittest;sys.path[:0]=[".","tests"];unittest.main(module=None)' tests.engine.test_install_sources tests.test_rc10_installer tests.test_install_090 tests.integration.alsblk.test_install
python3 -B tools/verify_companion.py
python3 -B tools/qualify_companion.py --output ../companion.json
python3 -B tools/build_formats.py --expect-version 0.9.0-rc.19 --output-dir ../built
```

For the minimal witness have the verified [RC15](https://github.com/Julesc013/disktest/releases/tag/v0.9.0-rc.15) and [RC16](https://github.com/Julesc013/disktest/releases/tag/v0.9.0-rc.16) full ZIPs in `../assets`. Use the local RC19 rebuild. The example creates one new ordinary temporary prefix. Never substitute an existing installation.

```sh
python3 -IBS - <<'PY'
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZipFile
import io, json, os, subprocess, sys
assert os.getuid() == os.geteuid() != 0
def asset(rc, expected):
    data = Path("../assets/DiskTest-0.9.0-rc.%d-python.zip" % rc).read_bytes()
    assert sha256(data).hexdigest() == expected
    return ZipFile(io.BytesIO(data))
with TemporaryDirectory() as temp:
    root = Path(temp)
    env = dict(HOME=temp, TMPDIR=temp, PATH=os.defpath, LC_ALL="C.UTF-8")
    prefix = root / "prefix"
    installer = root / "DiskTest-0.9.0-rc.15-python/install.py"
    with asset(15,"bfef1784559fa332885fb063ece0b4e93645f596c9505c4f611981e6ea3dd8ed") as old:
        old.extractall(root)
    def setup(script, *extra):
        return subprocess.run([sys.executable, "-IBS", script, "setup", "--prefix", prefix,
                               "--scope", "user", "--apply", "--json", *extra], env=env,
                              stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=90)
    assert setup(installer).returncode == 0
    receipt = prefix / "share/disktools/disktest.json"
    original = receipt.read_bytes()
    rel = "source/disktest/version.py"
    target = prefix / json.loads(original)["active_version_directory"] / rel
    with asset(16,"8ac70b50dbd35da04d12b3ad645991703a15e48e2f20a0e81232e42c652351e2") as later:
        changed = later.read("DiskTest-0.9.0-rc.16-python/" + rel)
    target.write_bytes(changed)
    result = setup("install.py", "../built/DiskTest-0.9.0-rc.19-python.zip")
    assert result.returncode == 2 and "locally modified" in result.stderr, result.stderr
    assert receipt.read_bytes() == original and target.read_bytes() == changed
    print("Confirmed refusal after a single version-file change")
PY
```

The first new positive test must change that refusal into a verified fresh activation while leaving the old tree untouched. Pair it with an edited common launcher that must remain untouched even if activation cannot proceed. Exercise the same cases in [the installed guest](https://github.com/Julesc013/disktest/blob/882460358f681b897b8ae86f185a045b445a1718/tools/guest/installed.py), [managed delivery](../../../tests/engine/measure_install.py) and public archive checks. Verify actual selected application and setup paths, preserved files and refusal of a wrong release. Keep software proof separate from hardware work.

## RC18 delivery complete

[Public downloads](https://github.com/Julesc013/disktest/releases/tag/v0.9.0-rc.18) and [delivery evidence](receipts/publication-afc33640/README.md) cover the [sealed commit](https://github.com/Julesc013/disktest/commit/afc3364070cf15d91c1fee1544459ab5254437a6). Reproduce readiness on the tag. The evidence added afterwards changes the tracked inputs on dev. Its development register is open. Keep the published revision intact and follow the [active queue](../../../TODO.md#next-action). The earlier instructions below refer to the named inputs only.

## RC18 reviewed software

[Review record](receipts/9d1b20da/README.md) and [hosted checks](https://github.com/Julesc013/disktest/actions/runs/52528427770) bind `9d1b20da`. Check the sealed register with `python3 -B tools/release_readiness.py --check` on the actual release revision. Verify the tag, downloads and G10 receipt separately. Preserve the stable and earlier candidate tags and all public files.

## RC18 review

Start with the [engineering checkpoint](../../../TODO.md#next-action), [command boundaries](../../ARCHITECTURE.md#which-observation-can-a-command-use) and [engineering record](../../WORK_0.9.0.md#29-december-2026-aedt--rc18-engineering). Use `python3 -B -m tests.engine.measure_transitions` and `python3 -B -m tests.engine.measure_transitions --mutate` for exact-range examples. Run `python3 -B -m tests.engine.measure_startup` and `python3 -B -m tests.engine.measure_mounts` for synthetic inspections and checkpoints. Keep expired observations in the results. Verify the GitHub candidate and its downloaded files separately from application testing.

## Current checkpoint and next integration

**RC17 application approved.** [Final review](receipts/8a116fe7/README.md) and [hosted checks](https://github.com/Julesc013/disktest/actions/runs/52493339634) refer to [8a116fe7](https://github.com/Julesc013/disktest/commit/8a116fe7917361de8ade708a0e851fd15ca50c78). Only the registry, review records and related documentation may differ at sealing. The publisher must use the exact authorised main revision. Preserve v0.8.5 as latest stable.

**29 December · RC17 release input changed.** [First attempt](https://github.com/Julesc013/disktest/actions/runs/52480631866) stopped on close acknowledgement before any tag. The installer and field diagnostics have since changed. See the [integration record](../../WORK_0.9.0.md#29-december-2026-aedt--integration-before-the-rc17-tag) and [promotion procedure](../../../CONTRIBUTING.md#development-workflow). Do not rerun that earlier publisher. Retain its source and decisions as evidence for that input only.

**29 December · RC17 software review.** All [nine independent decisions](receipts/8a039609/README.md) cover [8a039609](https://github.com/Julesc013/disktest/commit/8a0396090a5426e46d76c689e07a4929e44c2410). Use the exact publication tag, release job and public ZIP digest to identify an installation. A private rehearsal digest cannot identify a later release built after the review records are added.

**29 December · RC17 integration.** The [frozen application](https://github.com/Julesc013/disktest/commit/8a0396090a5426e46d76c689e07a4929e44c2410) includes the [public RC16 receipts](receipts/publication-eb4113e0/README.md). Run `python3 -B -m unittest tests.engine.test_station_recovery tests.engine.test_closing_inventory tests.engine.test_retired_group tests.engine.test_skip_boundary tests.engine.test_link_recovery`. Repeat the [installed order boots](https://github.com/Julesc013/disktest/blob/8a0396090a5426e46d76c689e07a4929e44c2410/tools/guest/boot.sh) with the SunRPC and NFS controls mounted and the confined service alive. Use the [operator checklist](../../QUICKSTART.md#choose-a-real-drive). The fixture can reproduce an empty task table, but the exact workshop input is unknown.

**29 December · RC17 station repair.** [Work plan](../../../TODO.md#next-action) and [regressions](../../../tests/engine/test_station_recovery.py). The mixed station lost the whole RC16 menu on a host read failure. The offending file was never recorded. Reproduce using `python3 -B -m unittest tests.engine.test_station_recovery tests.engine.test_station_mounts tests.engine.test_skip_boundary`. Run the installed guest with RPC services and an empty chroot. Retain the late-mount and busy-device controls. Verify upgrade, rollback, distinct simultaneous orders and skipped coverage. Only the managed system launcher can acquire a physical disk. No workshop pass has been observed.

**29 December · RC16 software review.** [G1–G9](receipts/7dbb4554/README.md) cover [7dbb4554](https://github.com/Julesc013/disktest/commit/7dbb4554b65b413a9b316841b23f23b200c5eab5). See [the measured matrix](receipts/7dbb4554/verification.json) and [ten boots with both RPC services mounted](receipts/7dbb4554/rpc.json). Confirm the tracked input fingerprint and all receipt hashes before sealing. Run `python3 -B tools/release_readiness.py --check` on the sealed checkout, check the application workflow and publication preflight, then check the exact candidate branch and public downloads. Treat the installer hash from a development build as local to that build.

**29 December · RC16 station regression.** Run `python3 -B -m unittest tests.engine.test_station_mounts tests.engine.test_installed_orders.StationScope tests.engine.test_linux_view tests.engine.test_station_picker.Selection tests.engine.test_prompt_contract`. RC15 classified a kernel RPC interface as unknown storage before adapter setup. Check the first-boot selector and a later mounted target together. Keep the [queue](../../../TODO.md) and exact release register in sync. The earlier reviews apply only to their recorded commits.

**29 December · RC15 public release verified.** [v0.9.0-rc.15](https://github.com/Julesc013/disktest/releases/tag/v0.9.0-rc.15) is bound to [9d52240c](https://github.com/Julesc013/disktest/commit/9d52240cc18a4c16b79e86676a89d9a2988d95ba). Read [G1–G9](receipts/06dad1c0/README.md) and [G10](receipts/publication-9d52240c/README.md). Run `python3 -B tools/release_readiness.py --check` on the clean tagged checkout. The development register is open because the receipts change the tracked input. Preserve the release branch, tag and downloads. Keep the no-flag installed launcher and the Read guest without a preconfigured station in the regression set. See the [current action](../../../TODO.md#next-action) before using earlier instructions.

**29 December · RC14 public release verified.** [v0.9.0-rc.14](https://github.com/Julesc013/disktest/releases/tag/v0.9.0-rc.14) is bound to [e7d6543e](https://github.com/Julesc013/disktest/commit/e7d6543e1805d2fcb1d8da092d28b7f2e39a2127). Read [G1–G9](receipts/6eec4298/README.md) and [G10](receipts/publication-e7d6543e/README.md). Run `python3 -B tools/release_readiness.py --check` on the clean tagged checkout to reproduce the sealed decision. The additional receipts change the tracked inputs on `dev`, where the register is open. Continue with the [field evidence queue](../../../TODO.md#field-evidence-and-stable-09). Keep real identifiers and logs private. Preserve the tag, release branch and downloads. The [earlier investigation](../../WORK_0.9.0.md#29-december-2026-aedt--ordered-tests-and-report-delivery) records the original divergence and fixes.

Keep the [managed command](../../../source/disktest/README.md#dedicated-workshop-entry) inside the disposable station. It can change media. Start with the commands below from the repository root in a private test account. Use distinct temporary homes for parallel processes. The tests supply all input devices and responses. The alternate module invocation uses the repository root on the import path.

```sh
python3 -IB -m unittest discover -s tests/engine -t . -v
python3 -B -m unittest -v tests.engine.test_installed_orders tests.engine.test_operator_files tests.engine.test_held_terminals tests.engine.test_station_picker tests.engine.test_station_diagnostics tests.engine.test_direct_diagnostic tests.engine.test_sas_activity tests.engine.test_ocp_spare tests.engine.test_verify_challenge tests.engine.test_sas_protection tests.engine.test_sat_order
python3 -IBS tools/test_qualification.py
python3 -IBS tools/guest/test_receipt.py
python3 -IBS tools/guest/test_check.py
python3 -IBS tools/guest/test_terminal.py
bash tools/guest/boot.sh --list
python3 -IB tests/engine/measure_held_terminals.py
python3 -IB tests/engine/measure_terminals.py
python3 -IB tests/engine/measure_sessions.py --supervised
python3 -IB tests/engine/measure_sessions.py
python3 -IB tests/engine/measure_orders.py
python3 -IB tests/engine/measure_orders.py --inherited-output
python3 -B -m tests.engine.measure_workshop
python3 -B -m tests.engine.measure_path
python3 -B -m tests.engine.measure_issuer
python3 -B -m tests.engine.measure_held_orders
python3 -B -m tests.engine.measure_direct
python3 -B -m tests.engine.measure_capacity --all
python3 -B -m tests.engine.measure_capacity --recorded-verify
python3 -B -m tests.engine.measure_requests --repeat 1
python3 -B tools/check_public_markdown.py --version 0.9.0-rc.17
```

Inspect each job in the [guest workflow](https://github.com/Julesc013/disktest/actions/workflows/guest.yml). Require all ten managed cases, eleven recovery cases and seventeen transport cases from one revision. Read orders must cover all 65,536 distinct sectors in the emulated controller after the first protocol observation. A zero pass must replace the complete nonzero payload behind the received MBR. SMART must use its own result. Check both Linux SAT and Linux SAS journal origins. Compare the complete image outside the guest and verify saved reports against the independent journal. A kernel refusal, a prior descriptor refusal, the image lock and the identity of the designated initiator prove different things. Check the missing and conflicting controls too. Leave unproven physical topologies unavailable. Check the ordinary package matrix and publication preflight independently. A development run is never the frozen candidate or a G1–G9 approval.

For a local repeat of the hosted installation, use a clean checkout in a disposable build environment. The image build needs Debian packages. The three executions use different temporary image directories and no network, host devices, mounts or interactive input. The [driver](https://github.com/Julesc013/disktest/blob/dev/tools/guest/terminal.py) installs the tracked program, sets up a fictional technician, chooses the operation, reviews the proposed order and checks the report independently after exit. The same commands are in the [workflow](https://github.com/Julesc013/disktest/blob/dev/.github/workflows/guest.yml).

```sh
bash tools/guest/build.sh || exit 1
for batch in orders recovery transport
do
    docker run --rm --read-only --network none --cap-drop ALL --security-opt no-new-privileges \
        --tmpfs /tmp:rw,nosuid,nodev,noexec,size=128m disktest-guest "$batch" || exit 1
done
```

The [image builder in the reviewed checkout](https://github.com/Julesc013/disktest/blob/43fe79e3889b30a072b07a107309d62932e835aa/tools/guest/build.sh) requires the tracked RC13 tag and checks its commit before extracting either tree. The last transport boot runs the predecessor installer, previews and applies the upgrade, tests rollback and reinstallation, interrupts removal and verifies recovery before checking Bash, dash, Zsh and fish. The [receipt reader](../../../tools/guest_receipt.py) brackets the boot consoles, rechecks each digest and rejects missing, reordered or substituted results. Inspect the three original artifacts from the same run. Only the summaries enter the public attachment.

**Earlier checkpoints**

**27 December · Installed output and order replay.** Reproduce [the installed failure and controls](../../WORK_0.9.0.md#27-december-2026-aedt--installed-output-and-order-replay) with a supplied pipe, a full reader, a closed reader and a multibyte report. Match each [parallel order](BENCH.md) to its own approval and returned bytes. For the two installed access profiles require both metadata sizes, the operator’s files, the independent role check, uninstall and the subsequent survey on the same boot. Keep the per-boot image and summary checks unchanged.

```sh
python3 -B -m unittest -v tests.engine.test_inventory.InventoryOutput.test_launcher_can_pass_a_writer_without_permission_to_reopen_its_pipe tests.engine.test_rehearsal.Rehearsal.test_inherited_pipe_keeps_the_full_utf8_report_and_original_flags
python3 -B -m unittest -v tests.engine.test_inventory tests.engine.test_rehearsal tests.engine.test_operator_io tests.engine.test_output_contract tests.engine.test_diagnostics tests.engine.test_operator_files tests.engine.test_progress_layout tests.engine.test_station_picker tests.engine.test_held_terminals tests.engine.test_terminal_width tests.engine.test_output_storage tests.engine.test_activity_scale tests.engine.test_ssd_rehearsal
python3 -B -m unittest -v tests.engine.test_parallel_orders tests.engine.test_ssd_rehearsal tests.engine.test_inventory tests.engine.test_rehearsal tests.engine.test_portable_trial
python3 -IB tests/engine/measure_orders.py
python3 -IB tests/engine/measure_orders.py --inherited-output
python3 -B -m tests.engine.measure_requests --large
python3 -IB tests/engine/measure_direct.py
```

**27 December · Mixed versions and guest admission.** Follow [the recovery and guest comparison](../../WORK_0.9.0.md#27-december-2026-aedt--mixed-versions-and-guest-admission). Use separate temporary `HOME`, `XDG_STATE_HOME` and `XDG_CONFIG_HOME` directories per checkout for simultaneous full runs. Share only the private fixture directory inside the rollback test. For a separate reproduction, interrupt a schema 5 writer with a partial final line. Compare automatic scans from a reader limited to schema 4 and a reader supporting schema 5. Check both the raw session and the pending encoder file after each close, and the explicit error on unsupported replay.

```sh
python3 -B -m unittest -v tests.engine.test_diagnostics tests.engine.test_activity_scale tests.engine.test_ssd_rehearsal tests.engine.test_rehearsal tests.engine.test_inventory tests.engine.test_operator_files tests.engine.test_output_contract tests.engine.test_output_storage tests.engine.test_held_terminals
python3 -IBS tools/guest/test_check.py -v
python3 -IBS tools/guest/test_terminal.py -v
python3 -B -m unittest -v tests.engine.test_delivery_links tests.engine.test_block_counters tests.engine.test_station_continuity tests.engine.test_station_picker
```

The two guest scripts run only in the repository. They use private files and simulated terminal data. Check the [hosted guest](https://github.com/Julesc013/disktest/actions/workflows/guest.yml) separately. Require one success marker and the independently checked image for each of 28 boots. In both `virtio` and `sas`, the other process must keep the sample busy through the last read. Only the two original opens and the two additional identity descriptors belong to the probe. Check the unaffected neighbour, release, installed metadata, ordinary operator output and uninstall before crediting either boot.

**27 December · Inventory delivery and workshop controls.** Recheck [the public result and separate log](../../WORK_0.9.0.md#27-december-2026-aedt--inventory-delivery-and-workshop-controls) on a fictional two-device tree. Distinguish a partial class scan, lost listing, unavailable directory and blocked warning channel. The [fresh subprocesses](../../../tests/engine/test_inventory.py) run the actual metadata branch with a fixture as its sole source. Then exercise interruptions and the independent operator and report checks. Use the full discovery and held order commands below as well.

```sh
python3 -B -m unittest -v tests.engine.test_inventory.InventoryOutput
python3 -B -m unittest -v tests.engine.test_inventory tests.engine.test_rehearsal tests.engine.test_operator_io tests.engine.test_output_contract tests.engine.test_diagnostics tests.engine.test_operator_files tests.engine.test_progress_layout tests.engine.test_station_picker tests.engine.test_held_terminals tests.engine.test_terminal_width tests.engine.test_output_storage tests.engine.test_activity_scale
python3 -B -m tests.engine.measure_issuer
python3 -B -m tests.engine.measure_diagnostic --overnight
python3 -B -m tests.engine.measure_path
python3 -B -m tests.engine.measure_workshop
python3 -B -m tests.engine.measure_orders
python3 -B -m tests.engine.measure_terminals
python3 -B -m tests.engine.measure_sessions --supervised
python3 -B -m tests.engine.measure_mounts
python3 -B -m tests.engine.measure_archives
```

**27 December · Receipt confirmation and diagnostic replay.** Start with [the observed failures and controls](../../WORK_0.9.0.md#27-december-2026-aedt--receipt-confirmation-and-diagnostic-replay). In the [last handoff](../../../tests/engine/test_checkpoint_dispatch.py), edit a receipt while the closing port response is pending. Compare a matching receipt and a disconnected observer. Count writes, partition removals and firmware starts separately. Reopen the saved journal. Then compare raw activity and complete SAS batches before recording and after Exit, including changed timings, a new approval, a changed target count and a separate operator process. The [six dispatch cases](BENCH.md) and the sequential models use different loads.

```sh
python3 -B -m unittest -v tests.engine.test_checkpoint_dispatch tests.engine.test_last_poll tests.engine.test_direct_diagnostic tests.engine.test_station_continuity tests.engine.test_parent_checkpoint tests.engine.test_inflight.FinishDuringLink tests.engine.test_sas_writes
python3 -B -m unittest -v tests.engine.test_activity_scale tests.engine.test_diagnostics tests.engine.test_operator_files tests.engine.test_sas_phy tests.engine.test_output_contract tests.engine.test_output_storage tests.engine.test_delivery_links
python3 -B -m tests.engine.measure_recording --dispatch
python3 -B -m tests.engine.measure_recording
python3 -B -m tests.engine.measure_held_orders
python3 -B -m tests.engine.measure_held_terminals
python3 -B -m tests.engine.measure_repair --large
python3 -B -m tests.engine.measure_sparse --large
python3 -IB -m unittest discover -s tests/engine -t .
```

**27 December · Last SAS observation.** Check [the late port and control cases](../../WORK_0.9.0.md#27-december-2026-aedt--last-sas-observation) with the two broad commands below. On both closing link reads interrupt a pending write before the first call and again after a returned request. Recheck the same sequence on Finish and Resume. End drains only the submitted prefix. For an unissued self-test compare a clean cancellation and a simultaneous second initiator. Inspect the [saved trace](../../../tests/engine/test_sas_phy.py) for both ordinary observations and checks against a pending change.

```sh
python3 -B -m unittest -v tests.engine.test_inflight tests.engine.test_native_order tests.engine.test_sat_order tests.engine.test_diagnostic_order tests.engine.test_direct_recovery tests.engine.test_lease_break tests.engine.test_native_record tests.engine.test_retained_report
python3 -B -m unittest -v tests.engine.test_output_contract tests.engine.test_sas_phy tests.engine.test_linux_station.LocalStation.test_real_lease_lifetime_and_current_activity_around_a_complete_order
```

**27 December · Received blocks and recovery.** Follow [the measured comparisons](../../WORK_0.9.0.md#27-december-2026-aedt--received-blocks-and-recovery). In the [guest runner](https://github.com/Julesc013/disktest/blob/dev/tools/guest/boot.sh) compare `traffic` and `metered` on separate image copies. Both start at 700 blocks. The first reports 702 after one 512-byte sample. Require refusal of the second sample and compare the entire image with a single changed sector. The second must finish with 65,538 additional blocks, full comparison and a verified PASS. For `verify`, confirm all four alternate names and retain the original child’s device number through final review. Keep the original interrupted prefix separate from a recovered copy with a live return. Use these commands alongside full discovery.

```sh
python3 -B -m unittest -v tests.engine.test_sas_writes tests.engine.test_sas_phy tests.engine.test_direct_diagnostic tests.engine.test_station_continuity tests.engine.test_received_partitions tests.engine.test_block_counters tests.engine.test_last_poll tests.engine.test_linux_station tests.engine.test_write_progress tests.engine.test_checkpoint_dispatch
python3 -B -m unittest -v tests.engine.test_direct_recovery tests.engine.test_parent_process tests.engine.test_parent_checkpoint tests.engine.test_failure_closeout
python3 -B -m unittest -v tests.engine.test_linux_owner tests.engine.test_device_access tests.engine.test_delivery_links
python3 -B -m tests.engine.measure_path
python3 -B -m tests.engine.measure_diagnostic --overnight
python3 -B -m tests.engine.measure_requests --large
```

**27 December · Direct returns and partial health.** Start at [the current evidence](../../WORK_0.9.0.md#27-december-2026-aedt--direct-returns-and-partial-health) and [the remaining queue](../../../TODO.md#critical-path-to-an-rc14-trial). Compare the installed `restored` and `returned` orders in [the guest](https://github.com/Julesc013/disktest/blob/dev/tools/guest/verify.py). Each moves the same evidence directory away and back. Require respectively zero issued bytes with a superseded intent checkpoint and 33,554,432 returned bytes with unconfirmed persistence. Independently compare the image after power down. Recheck each report in a fresh process and refuse a changed grade. Reproduce the file and provider comparisons from the repository root.

```sh
python3 -B -m unittest -v tests.engine.test_received_partitions tests.engine.test_closing_inventory tests.engine.test_checkpoint_dispatch tests.engine.test_direct_order.Submission tests.engine.test_block_counters tests.engine.test_evidence_growth tests.engine.test_reservation tests.engine.test_station_continuity tests.engine.test_write_progress tests.engine.test_output_storage.OutputStorage
python3 -B -m unittest -v tests.engine.test_health_provider tests.engine.test_sas_disk tests.engine.test_sas_capture tests.engine.test_acquisition_owner tests.engine.test_independent_recheck tests.engine.test_direct_ssd tests.engine.test_ssd_rehearsal tests.engine.test_field_ata tests.engine.test_wear tests.engine.test_retained_report tests.engine.test_workshop_drives tests.engine.test_output_contract
python3 -B -m tests.engine.measure_workshop
python3 -B -m tests.engine.measure_held_orders
python3 -B -m tests.engine.measure_held_terminals
python3 -IB -m unittest discover -s tests/engine -t .
```

**Partial readings.** In the SAS replay assert which named replies actually changed. Count health observations separately from firmware activity. Compare a damaged page alone with a damaged page and independent growth, and a missing supplemental measurement with intact and contrary values from the drive. Keep an explicit change in VERIFY scope visible through a clean retry. Check the saved native evidence, explanatory text, grade and independent report verifier together.

**27 December · Command access and evidence continuity.** Reproduce [the two failures](../../WORK_0.9.0.md#27-december-2026-aedt--station-continuity) with `python3 -IB -m unittest discover -s tests/engine -t . -p test_station_continuity.py`. Compare the clean and contrary cases at Start, the final control poll, and Exit. In the [isolated guest](https://github.com/Julesc013/disktest/blob/dev/tools/guest/boot.sh), require the installed `restored` case to record a single absent write, reject a changed grade and verify all 32 MiB unchanged after power down. Compare with `verify` on a fresh boot. These checks cover local observations. Continue the [remaining ownership work](../../../TODO.md#critical-path-to-an-rc14-trial) before exposing a device path.

**26 December · Workshop replay and issuer loss.** Start with [the current dependency order](../../../TODO.md#critical-path-to-an-rc14-trial) and the [observed outcomes](../../WORK_0.9.0.md#26-december-2026-aedt--workshop-replay-and-issuer-loss). Compare the [original experiment](https://github.com/Julesc013/disktest/commit/7f3913ffd9199c017b1eccc0fe1e35ca66901b5c) with the [paired submission cuts](https://github.com/Julesc013/disktest/commit/2db9c037d75e5b8d0dd72653cd3eff43073d3527), [checkpoint reader](https://github.com/Julesc013/disktest/commit/0b0d544c9d51ba3e31e5f69f24097ceccafabafe) and [extended test](https://github.com/Julesc013/disktest/commit/cf23bb9a3324fb49ae17b9795e7fc07909aad2fa). Inspect the current remote dev and work refs before editing. Run from the repository root on Linux with a temporary filesystem suitable for the disposable file tests.

```sh
python3 -IBS run.py --help
python3 -B -m tests.engine.measure_issuer
python3 -B -m unittest -v tests.engine.test_checkpoint_observer tests.engine.test_checkpoint_command tests.engine.test_checkpoint_dispatch
python3 -B -m unittest -v tests.engine.test_parent_checkpoint tests.engine.test_failure_closeout tests.engine.test_self_test tests.engine.test_decisions
python3 -B -m unittest -v tests.engine.test_sas_activity tests.engine.test_sas_history tests.engine.test_direct_diagnostic
python3 -B -m tests.engine.measure_diagnostic --overnight
python3 -B -m tests.engine.measure_path
python3 -B -m tests.engine.measure_held_orders
python3 -B -m tests.engine.measure_held_terminals
python3 -B -m unittest -v tests.engine.test_direct_recovery.DirectRecovery.test_withdrawn_diagnostic_keeps_the_whole_confirmed_history_on_a_copy
python3 -B -m unittest -v tests.engine.test_workshop_drives tests.engine.test_sas_protection.Protection.test_partial_write_closes_with_a_verified_incomplete_report
python3 -B -m tests.engine.measure_workshop
python3 -B -m tests.engine.measure_orders
```

**First divergence.** Compare `before` with `returned` in [the experiment](../../../tests/engine/measure_issuer.py). Both have five journal frames and three native observations. The station counted zero and one submissions respectively. In the second case even the full native file did not change during the call. Both require an unknown submission. After `submitted` there is a separate acceptance row. The terminal response, settlement and review are still three separate facts.

**Expected result.** Across the 18 short-test exits expect `verified_checkpoint` true, `verified_incomplete` without the separate checkpoint false, and no grade. In the [extended control](../../../tests/engine/test_parent_process.py) require the exact sample charge and no final issuer message. The extra valid acceptance or review must make a stale checkpoint fail without partial output. The [attribution case](../../../tests/engine/test_direct_diagnostic.py) must preserve a confirmed in-range media FAIL with final health still outstanding. A changed sense key or an out-of-range address must remain ungraded. Reproduce the two focused groups with the same source.

```sh
python3 -B -m unittest -v tests.engine.test_parent_process tests.engine.test_direct_recovery tests.engine.test_native_record tests.engine.test_direct_diagnostic tests.engine.test_custody_evidence tests.engine.test_native_attribution tests.engine.test_retained_report tests.engine.test_final_evidence tests.engine.test_diagnostic_order tests.engine.test_sat_order tests.engine.test_evidence_growth tests.engine.test_revised_report tests.engine.test_review_boundary tests.engine.test_review_history tests.engine.test_direct_order
python3 -B -m unittest -v tests.engine.test_station_picker tests.engine.test_station_recheck tests.engine.test_native_order tests.engine.test_linux_station tests.engine.test_writer_custody tests.engine.test_write_overlap tests.engine.test_topology tests.engine.test_overnight_routes tests.engine.test_workshop_drives tests.engine.test_field_ata tests.engine.test_attribution tests.engine.test_decisions tests.engine.test_self_test_controls tests.engine.test_wear tests.engine.test_sas_logs tests.engine.test_sas_sense tests.engine.test_sat tests.engine.test_sas_protection
```

**Surviving observer.** Compare the original pipe experiment with the [separate receiver](../../../source/disktest/diagnostic_checkpoint.py). The [short-test cases](../../../tests/engine/test_checkpoint_observer.py) send no closing witness. The [extended test](../../../tests/engine/test_checkpoint_command.py) kills the command process at the fictional transport, before acceptance is recorded. A fresh invocation of [the recovery commands](../../../source/disktest/README.md#recover-an-interrupted-direct-sas-write-or-self-test) must describe the uncertainty and reject an edited report. The observer retires its own receipt on a confirmed Exit. Use the `issuer` profile of the disposable guest workflow to compare a real kernel response through the installed package. Expect one recorded acceptance and one active poll. The launcher must reject a closed claim and the emulator must verify an unchanged drive image after shutdown.

**Receipt boundaries.** The [observer](../../../source/disktest/diagnostic_checkpoint.py) synchronises and reads back a fixed 204-byte receipt before acknowledgement. Test loss of both processes, visible but unacknowledged data, a torn update and a changed file or directory. The [reader](../../../source/disktest/report.py) requires matching journal and [native responses](../../../source/disktest/sas_record.py). A later observation can make the last receipt unusable. Do not reconstruct it from the remaining files. No recovered state supplies authority to resume.

**Parent and child.** In the [interruption checks](../../../tests/engine/test_parent_checkpoint.py) compare the command counts, image bytes and kernel child against the saved report. An issued write may be uncertain, a settled one may lack persistence and an acknowledged flush cannot certify partition removal. The 512-byte Write and 4096-byte Verify short requests expose one block inside a two-block call. Only earlier complete calls earn credit. Replacing the child must not improve the report. Copying the evidence to another store must prevent confirmation.

**Completed failures.** In [the controlled direct order](../../../tests/engine/test_failure_closeout.py) vary only the last valid address, the first invalid address, the sense key or success. Check one terminal result, both samples, full comparison, layout, a single current post and review without End when the failure is conclusive. Unattributed responses must not receive a verdict. The [overnight run](../../../tests/engine/measure_diagnostic.py) pairs an extended PASS and an addressed failure at 12, 24 and 64 virtual hours.

**SAS continuity.** Repeat the [address and history checks](../../WORK_0.9.0.md#26-december-2026-aedt--sas-history-and-attribution). Preserve zero as an address. A consistent new fault can fail the drive only after confirmed completion. A contradictory address or an erased medium signal must give no credit. The installed `media` profile also compares the unchanged older rows while their slot numbers advance. In [the full-page controls](../../../tests/engine/test_sas_history.py), compare all 19 older positions, including eviction of position twenty. A truncated page must be unreadable and changing any retained bit must never preserve equality.

**SSD counter changes.** Repeat the [archive-shaped examples](../../../tests/engine/test_workshop_drives.py) and [delayed path events](../../../tests/engine/measure_path.py). At 12, 24 and 64 virtual hours only a matching event followed by a new final health check may reach PASS. The adverse event refers to a different counter interval on the same unit. Confirm the unchanged media samples and verify the ungraded report after End. The private file uses an injected spare reading. The Linux picker still excludes this route.

**Installed comparison.** Require four separate outcomes from the same source in the [disposable guest](https://github.com/Julesc013/disktest/blob/dev/tools/guest/verify.py). The `verify` profile must refuse disk, partition, sg and bsg readers before intake and produce a verified PASS after release. The `media` profile must retain a FAIL through full comparison and final health. The `issuer` profile must reproduce a verified interrupted report without a grade. The `writer` profile stops before the Verify flush. Require the full principal byte count, no readback and unconfirmed persistence and child removal. Compare the complete images again after shutdown. These fixtures use independent file-backed devices and explicit diagnostic capabilities. They do not establish continuous exclusion on a physical station. For the two closed results and the technician terminal report, reverse the grade on a copy and recompute its digest. The installed verifier must reject the copy, verify the original and leave both evidence files unchanged. In the same Verify guest count twelve denied opens before approval and nine at review. After the owner exits require successful read-only opens of the original three surviving nodes. Separate pre-existing readers, competing opens, substitution, stale ownership and a physical second initiator.

The [live-owner test](../../../tests/engine/test_direct_recovery.py) is the opposite control. Only the original worker retains the exact terminal reply. Keep partial effects, confirmed findings and outstanding obligations separately visible. Never relax the ordinary closed-report verifier to accept an interrupted history. Compare the independent user-visible status and byte counts with the journal at each interruption. The experiment checks for a false grade or closed order and reports recovery availability separately. A zero process exit alone does not establish recovered reports.

**Focused field and ownership checks.** The two groups can run together. Keep the existing [full verification](#verify-a-slice) and [candidate workflow](#cutover-and-delivery) separate.

```sh
python3 -B -m unittest -v tests.engine.test_workshop_drives tests.engine.test_field_ata tests.engine.test_attribution tests.engine.test_decisions tests.engine.test_overnight_routes tests.engine.test_self_test_controls tests.engine.test_scripted_closure tests.engine.test_wear tests.engine.test_sas_logs tests.engine.test_sas_sense tests.engine.test_sat tests.engine.test_control_traces tests.engine.test_review_controls tests.engine.test_progress_layout
python3 -B -m unittest -v tests.engine.test_sas_protection tests.engine.test_linux_station tests.engine.test_native_order tests.engine.test_direct_recovery tests.engine.test_writer_custody tests.engine.test_write_overlap tests.engine.test_last_poll tests.engine.test_store_custody tests.engine.test_parent_process tests.engine.test_scratch_custody tests.engine.test_diagnostic_order tests.engine.test_final_evidence tests.engine.test_retained_report
```

**Public verifier control.** Run these commands from the root with a fresh temporary directory. Repeat with `--fixture sas-direct-ssd --scripted read` and `--fixture sas-direct-ssd-extended --scripted smart --short-test` in place of the first fixture and its options. Verify each original before and after the adverse cases. Require exit 3 for a changed grade both with and without updating the report checksum, a truncated final line, each of the two other valid reports, and a closed report presented as incomplete. Check that every saved byte remains unchanged. These examples keep the untouched originals in the new directory.

```sh
trial=$(mktemp -d) || exit 1
python3 -IBS run.py --fixture sas-direct-pi2 --scripted verify --tail-sample --keep-evidence "$trial/evidence" --keep-native --report >"$trial/report"
python3 -IBS run.py --verify-report "$trial/evidence" <"$trial/report"
sed 's/Result  PASS/Result  FAIL/' "$trial/report" | python3 -IBS run.py --verify-report "$trial/evidence"
python3 -IBS run.py --verify-incomplete "$trial/evidence" <"$trial/report"
```

**Device boundary.** Trace [the public entry](../../../source/disktest/engine.py), [the internal foreground](../../../source/disktest/workshop.py) and [the station](../../../source/disktest/linux_station.py) independently. Do not make the internal entry public to satisfy a test. The first combined demonstration needs an actual installed launcher in the disposable guest with a matching, exclusive route, an independent checker and the closest competing-writer control. Check all unsupported forms before approval. Use the [provider notes](#provider-boundaries) below.

<details>
<summary>Earlier integration commands and historical controls through 26 December</summary>

**26 December · Interrupted diagnostic recovery.** The application change ends at [88491481](https://github.com/Julesc013/disktest/commit/884914813c042c6d97e3c89c3f11feabb3109643). Repeat the [recovery checks](../../WORK_0.9.0.md#26-december-2026-aedt--interrupted-diagnostic-recovery) on the integrated source.

```sh
python3 -B -m unittest -v tests.engine.test_direct_recovery tests.engine.test_native_record tests.engine.test_direct_diagnostic tests.engine.test_custody_evidence tests.engine.test_native_attribution tests.engine.test_retained_report tests.engine.test_final_evidence tests.engine.test_diagnostic_order tests.engine.test_sat_order
```

Compare the original native phases with the copied journal before and after withdrawing approval. The active session may settle its retained receipt. A different process can verify an incomplete report but cannot recreate that receipt. In a new interruption exercise, stop the issuing process before the terminal response is acknowledged and compare the original and replacement stores. Retain missing or partial captures as unresolved. Check the integrated application, guest and preflight jobs on the same source.

**26 December · Bounded mount and swap reads.** The latest application change is [c962e1e3](https://github.com/Julesc013/disktest/commit/c962e1e3dda6ab42acfd3b3078b375b5c0607ed9). Read the [timing evidence](../../WORK_0.9.0.md#26-december-2026-aedt--bounded-mount-and-swap-reads) and [comparison](BENCH.md#bounded-mount-and-swap-reads). Run from the integrated checkout.

```sh
python3 -B -m unittest -v tests.engine.test_linux_view tests.engine.test_linux_owner tests.engine.test_retired_group tests.engine.test_closing_inventory tests.engine.test_last_poll tests.engine.test_station_picker tests.engine.test_last_observation
python3 -IB tests/engine/measure_mounts.py
python3 -IBS tools/guest/test_terminal.py -v
```

For every guest attempt retain the profile name, scan and held timing rows, first refusal or expiry and the image result. The delayed profile needs three observations while the sample is pending. Refusing a stale view is required behavior, but does not demonstrate that control journey. Use the application, guest and preflight results for the exact integrated revision.

**26 December · Health evidence after withdrawal.** Read the [engineering results](../../WORK_0.9.0.md#26-december-2026-aedt--health-evidence-after-withdrawal) and repeat the checks on the integrated revision. The application change for that check is [24fe4731](https://github.com/Julesc013/disktest/commit/24fe4731cd4d38652f321967eff0fb316be788d3). The [process tests](https://github.com/Julesc013/disktest/commit/4113e3d12ed24c9e6d0626f5318ce51ea460b278) also stop the worker before and after acknowledgement in the second checkpoint.

```sh
python3 -B -m unittest -v tests.engine.test_direct_recovery tests.engine.test_custody_evidence tests.engine.test_native_record tests.engine.test_final_evidence tests.engine.test_native_attribution tests.engine.test_retained_report
python3 -B -m unittest -v tests.engine.test_parent_process tests.engine.test_write_progress
```

Compare the original journal prefix with the replacement and with the independently retained native stream. Confirm that a current reading is credited only while its order holds the drive. A rejected reading stays outside the grade. A lost acknowledgement must never be reconstructed from file length. Repeat the application, guest and preflight workflows on the same input before drawing a conclusion about the integration.

**26 December · Delayed and contradictory write receipts.** Read the [engineering record](../../WORK_0.9.0.md#26-december-2026-aedt--delayed-and-contradictory-write-receipts). Repeat the following checks on the integrated source. The application change for that check is [895cbfb9](https://github.com/Julesc013/disktest/commit/895cbfb9eb84e9a54f483043858015b75730784b).

```sh
python3 -B -m unittest -v tests.engine.test_direct_resolution tests.engine.test_write_progress tests.engine.test_direct_conflict
python3 -B -m unittest -v tests.engine.test_direct_recovery tests.engine.test_parent_process tests.engine.test_resolution_history tests.engine.test_store_custody tests.engine.test_segments
python3 -IB -m unittest discover -s tests/engine -t . -v
```

Count actual file calls, confirmed bytes, the uncertain request and unsubmitted bytes independently. Repeat conflicts during cleanup and across a failed evidence sync. Compare both the active decision and independently verified incomplete report. Keep the original witness. Recovery on a copy requires the matching native evidence for a full report. A different process can inspect that evidence but cannot inherit approval. Continue with the remaining [root queue](../../../TODO.md#next-action).

**26 December · Recovery copies and interrupted parent writes.** Read the [engineering record](../../WORK_0.9.0.md#26-december-2026-aedt--recovery-copies-and-current-advice). Application changes end at [e17cc5ad](https://github.com/Julesc013/disktest/commit/e17cc5ad834fc7a2ce3e451368ea41141fba2b3e). The paired checks through [97d2f658](https://github.com/Julesc013/disktest/commit/97d2f65831fd13f3f8a243cb11c4c48c1c81f311) use disposable files and simulated child removal. Reproduce them with Python from the repository root.

```sh
python3 -B -m unittest -v tests.engine.test_parent_process tests.engine.test_direct_recovery tests.engine.test_received_partitions
python3 -B -m unittest -v tests.engine.test_linux_station.LocalStation.test_one_dispatch_gate_and_a_closing_link_check_per_write_request tests.engine.test_direct_diagnostic.StreamCost
python3 -B -m tests.engine.measure_workshop
python3 -IB -m unittest discover -s tests/engine -t . -v
```

Keep the corrected station counter and count actual dispatches. Compare the independent bytes, remaining child, receipt, charged span, persisted span and next action. A later process lacking the retained receipt must leave the disputed span outstanding until reconciled. Repeat at the boundary of a failed request, a partial response and a contradictory observation. Retain the original deadline. Check guest timing by phase before drawing conclusions about the intermittent terminal delay.

**26 December · Late changes before submission.** Read the [engineering results](../../WORK_0.9.0.md#26-december-2026-aedt--late-partition-changes-and-journal-custody) for [ec5340c5](https://github.com/Julesc013/disktest/commit/ec5340c529891ba66a6288e9c1fc0cca70ea071a). Start with the controls below. Check the number of actual requests and the bytes left on the private image independently of the decision and the replay. A disappearing child can hide removal of the wrong object.

```sh
python3 -B -m unittest -v tests.engine.test_closing_inventory tests.engine.test_last_poll tests.engine.test_received_partitions tests.engine.test_retired_group tests.engine.test_linux_owner tests.engine.test_linux_view tests.engine.test_block_counters
python3 -IBS tools/guest/test_terminal.py -v
python3 -IB -m unittest discover -s tests/engine -t . -v
```

For the guest, compare the `Observation-us` rows with the profile, original exception and image check. Require a scan and held peak for alias, installed terminal and Verify. Count all boots and verify the expected refusal or completion of each. Retain failed attempts. After an interrupted parent request, distinguish a known absence from an uncertain effect before attempting the next child operation or granting persistence.

**25 December · Guest task observation and terminal evidence.** Read the [two guest failures](../../WORK_0.9.0.md#25-december-2026-aedt--guest-observation-failures-and-terminal-diagnostics) and check the workflow runs attached to the exact integrated revision. From a complete repository checkout, exercise the [guest recorder](https://github.com/Julesc013/disktest/blob/f203977563eca33ea2dde8e731c6d52aefe350ee/tools/guest/test_terminal.py) with Python 3.12 or later and then check the application. The Debian build runs the two recorder controls before boot.

```sh
python3 -IBS tools/guest/test_terminal.py -v
python3 -B -m unittest -v tests.engine.test_retired_group tests.engine.test_delivery_links
python3 -IB -m unittest discover -s tests/engine -t . -v
```

For the alias case require the specific conflict between the SAS port and logical unit identity. For the terminal case require the entire installed order, both denied readers, review, saved report and independent image comparison. Preserve the first reported code location when a run fails. Do not infer the cause from another profile or accept an expired pair of observations. A later success cannot close the original timing question.

**25 December · Delayed partition visibility and worker time.** Start with the [source and results](../../WORK_0.9.0.md#25-december-2026-aedt--delayed-partition-visibility-and-worker-time). Reproduce the two Linux access masks, the response to a late diagnostic and both observation modes from a clean checkout.

```sh
python3 -B -m unittest -v tests.engine.test_reader_access tests.engine.test_station_recheck.IdleHistory.test_exit_agrees_with_the_saved_review_after_a_late_diagnostic tests.engine.test_scratch_visibility tests.engine.test_last_observation tests.engine.test_supervision
python3 -IB -m unittest discover -s tests/engine -t . -v
```

Use the [isolated workflow](https://github.com/Julesc013/disktest/blob/dev/.github/workflows/guest.yml) for the kernel checks. The [guest fixture](https://github.com/Julesc013/disktest/blob/66a1e6654f8e973e8b54a7a2810c610efbbd81cc/tools/guest/partition.py) runs only inside the matching boot. Require six distinct confirmation rows for each of `scratch` and `scratchfs`, two unchanged neighbouring image hashes per profile and all 21 boot confirmations. Compare the child read through Linux with the stored filesystem digest. Keep the four whole-image comparisons, interrupted orders, installed terminal and both discovery refusals. Return to [the queue](../../../TODO.md#next-action) for the outstanding station work.

**25 December · Private image custody and primary recovery.** Start with the [tested source and results](../../WORK_0.9.0.md#25-december-2026-aedt--private-image-custody-and-primary-recovery). Check current GitHub refs and the status of each workflow on the integrated commit. Reproduce from the root of a complete clean checkout.

```sh
python3 -B -m unittest -v tests.engine.test_lease_break tests.engine.test_scratch_exclusion tests.engine.test_leased_reader tests.engine.test_write_overlap tests.engine.test_last_poll tests.engine.test_final_input tests.engine.test_front_snapshot tests.engine.test_window_recovery tests.engine.test_last_observation
python3 -IB -m unittest discover -s tests/engine -t . -v
```

Compare actual write counts, the first adverse observation, the stored charges and the independently verified report. Preserve the cases where another opener appears, End arrives in the final poll, the first primary read is short or interrupted, or the first readback contradicts an exact sync. Keep a lost return and a dead worker unresolved. Compare the independent read-only guest views with these private-file results. Use the [active queue](../../../TODO.md#next-action).

**25 December · Journal replacement and file submission.** Start with the [paired results](../../WORK_0.9.0.md#25-december-2026-aedt--journal-replacement-and-custody). Run these checks from the root on one clean revision.

```sh
python3 -B -m unittest -v tests.engine.test_store_custody tests.engine.test_file_submission tests.engine.test_scratch_short tests.engine.test_scratch_receipts tests.engine.test_scratch_closeout tests.engine.test_scratch_process tests.engine.test_ext4_order tests.engine.test_intent_gate tests.engine.test_resolution_history tests.engine.test_custody_evidence
python3 -IB -m unittest discover -s tests/engine -t . -v
```

Compare actual submissions with the witnessed prefix, including a three-byte short return, a failed first read, an unacknowledged child erase and a rejected replacement. For the installed terminal, require the expected Review action, both competing readers refused, a verified report and PASS. Record the first failing profile and the remaining unrun profiles. Recent guest exceptions give code locations only. A handled exception alone does not establish causation. Check the [next work](../../../TODO.md#next-action) before starting another integration.

**25 December · Discovery deadline and partition persistence.** Repeat the [paired cases](../../WORK_0.9.0.md#25-december-2026-aedt--process-departure-and-final-partition-checks) on a clean checkout. Exercise an uninterrupted slow scan and a confirmed departure in each sweep. Keep the deadline fixed. At expiry, require an empty picker state and a withdrawn held inspection. Keep the [persistent profile failure](https://github.com/Julesc013/disktest/actions/runs/51606371488) visible. Require all 19 guest boots, the specific message `Refused before layout persistent closing SAS log did not confirm the disabled phy` and the unchanged image. Also require the generation result below. An unrelated early stop cannot satisfy either test.

```sh
python3 -B -m unittest -v tests.engine.test_retired_group tests.engine.test_linux_owner tests.engine.test_discovery tests.engine.test_acquisition_owner tests.engine.test_station_recheck tests.engine.test_scratch_receipts tests.engine.test_scratch_file tests.engine.test_ext4_order
```

Keep a final persistence error separate from a missed notification. Verify the first replay before supplying the later mapping. The recorded conflict must survive restoration. For the clean lag control, complete the original ticket without another write or notification. Retain the original pending intent after worker loss and continue the [priority work](../../../TODO.md#next-action).

**25 December · Final observations.** Reproduce [the paired checks](../../WORK_0.9.0.md#25-december-2026-aedt--final-observations-and-interruption) below. Include the first and second process sweeps, a newly mounted peer and a vanished group. In the isolated guest require the generation profile to reach the intended change in the SAS port map and withdraw before the first write. A process observation error cannot stand in for that outcome. Retain the [earlier failed run](https://github.com/Julesc013/disktest/actions/runs/51599315504).

**25 December · One disposable filesystem order.** Read the [engineering record](../../WORK_0.9.0.md#25-december-2026-aedt--temporary-filesystem-and-child-ownership) and the [partition example](PROCEDURE.md#the-partition-example). Reproduce the focused checks on a fresh checkout. Keep native filesystem checks separate from scripted observations. An unavailable tool may skip a local experiment. Require every native method on the hosted application lanes.

```sh
python3 -B -m unittest -v tests.engine.test_ext4_order tests.engine.test_ext4_file tests.engine.test_scratch_history tests.engine.test_scratch_file tests.engine.test_scratch_custody tests.engine.test_scratch_receipts tests.engine.test_resolution_history tests.engine.test_evidence tests.engine.test_guarded_dispatch tests.engine.test_scratch_closure tests.engine.test_topology tests.engine.test_scratch_closeout tests.engine.test_store_comparison tests.engine.test_controls tests.engine.test_linux_owner tests.engine.test_linux_view tests.engine.test_discovery tests.engine.test_acquisition_owner tests.engine.test_inventory tests.engine.test_scratch_process tests.engine.test_scratch_short tests.engine.test_disposable
```

Continue from [the ordinary-file worker](../../../source/disktest/scratch.py) and [the append-only history](../../../source/disktest/evidence.py). Interrupt at every parent submission and distinguish no call, missing receipt, confirmed backup only, verified copies with a delayed child view and lost custody. Retain the exact byte interval and original approval, never repeat a confirmed effect and never infer ownership from restored bytes. The separate checker can be run on another extraction only with a verified parent, unchanged bytes and no tool verdict. A journal alone cannot authorise a write. Keep the launcher offline and use the existing disposable guest for subsequent kernel observation tests.

**24 December · Mixed inventory guest.** Follow the [19-boot run](https://github.com/Julesc013/disktest/actions/runs/51581075137). In the first boot use the unprivileged account and stock emulator for passive inventory. Expect both SCSI rows, one shared NVMe parent, exported IDs 7 and 19 and the [exact sector counts](../../WORK_0.9.0.md#24-december-2026-aedt--peer-arrival-and-correction-evidence). Require four unchanged hashes before interpreting the remaining 18 boots. This is separate from direct command capability.

**24 December · Peer arrival and correction evidence.** Reproduce the [guest profiles](https://github.com/Julesc013/disktest/actions/runs/51580021297) in the isolated workflow. The unchanged and changed peer both leave exactly one sample after shutdown. Only the unchanged case credits the write. Check [the two decisions](../../WORK_0.9.0.md#24-december-2026-aedt--peer-arrival-and-correction-evidence) independently of the file contents. For the transfer evidence run `python3 -B -m unittest tests.engine.test_capacity tests.engine.test_transfer_receipts` and `python3 -B -m tests.engine.measure_repair --large`. Check each request, the three independent byte counts and the [reader](../../../tools/transfer_controls.py) before accepting the development matrix. Never populate an old summary with inferred checks.

**24 December · Attachment observations and private files.** Run `python3 -B -m unittest tests.engine.test_inventory tests.engine.test_discovery tests.engine.test_ext4_file tests.engine.test_layout_bytes tests.engine.test_layout_intake`. Keep one case with a SCSI unit and no block class, one with contradictory PI, one with a foreign open and the original link restored and one with equal namespace IDs on separate parents. Require the [recorded outcomes](../../WORK_0.9.0.md#24-december-2026-aedt--attachment-observations-and-private-filesystem-checks). Inspect skipped tests explicitly. The two native filesystem methods require mke2fs and e2fsck. Preserve the [no-path private trial](../../../source/disktest/ext4.py) when developing the order. Neither the trial nor a namespace row can grant device access.

**24 December · Kernel settlement and interpreter evidence.** Reproduce [17 isolated boots](https://github.com/Julesc013/disktest/actions/runs/51574726733) using the guest workflow. Check four complete Verify images, one exact first sample after End and twelve unchanged images independently of the console. Require the five current observations in the [engineering record](../../WORK_0.9.0.md#24-december-2026-aedt--kernel-settlement-and-interpreter-evidence). Keep the entire real-device launcher closed. Run `python3 -B -m unittest tests.engine.test_evidence tests.engine.test_application_cli tests.engine.test_application_receipt`. Verify each stored interpreter against its producing job even when a different interpreter reads the journal. For the next inventory change, keep metadata rows separate from eligibility and repeat the protection and missing-queue cases.

**24 December · File stations and CLI evidence.** Run `python3 -B -m unittest tests.engine.test_image_recheck tests.engine.test_direct_diagnostic tests.engine.test_scripted_closure tests.engine.test_workflow tests.engine.test_station_recheck`. Check a quiet, changed and busy provider at the final command and both review decisions. A failed result that disappears still withdraws approval. Reproduce the [current receipts](../../../CONTRIBUTING.md#run-the-software-suite) with the separate application and CLI directories for each Python job. Run `python3 -B -m unittest tests.engine.test_application_cli tests.engine.test_application_receipt tests.engine.test_delivery_links` and `python3 -B .github/check_qualification.py`. A schema 2 summary cannot replace the current reports.

**24 December · Late change on a held disk.** Run `python3 -B -m unittest tests.engine.test_station_recheck tests.engine.test_workflow tests.engine.test_linux_station tests.engine.test_activity_scale`. Keep the kernel view unchanged and vary the wire replies after approval, before dispatch and at review. Require an incomplete report for lost custody, no new writes after a failed continuation, and a successful control. The [record](../../WORK_0.9.0.md#24-december-2026-aedt--late-sas-identity-and-recovery) includes the failing inputs. A temporarily busy external observer with no contrary device history still has a recovery path. Current schema 4 also restores eight- and ten-command groups.

**24 December · Corroborating a port.** Run `python3 -B -m unittest tests.engine.test_sas_phy tests.engine.test_sas_wire tests.engine.test_sas_link tests.engine.test_linux_station tests.engine.test_activity_scale`. Compare the original disagreement with the full MODE SENSE response and the subsequent log. A second dispute or missing corroboration after acquisition must withdraw before a diagnostic callback. The [trace reader](../../../source/disktest/diagnostics.py) restores all five durations in schema 3. Earlier schemas still read their original groups.

**24 December · Lost first responses and approval.** Run `python3 -B -m unittest tests.engine.test_station_recheck tests.engine.test_sat_order tests.engine.test_linux_station tests.engine.test_sas_link tests.engine.test_transfer_receipts` before changing [the order of observations](../../WORK_0.9.0.md#24-december-2026-aedt--reopen-identity-and-independent-reconciliation). The independent `/root/sat_review` recheck at [bf4f5d65](https://github.com/Julesc013/disktest/tree/bf4f5d65337e04657109d40eaf2eb213c39bcdc4) passed 12 supplied and 61 independent cases. All 18 adverse start and retry cases left the image untouched. Both continuation checks retained a 511-byte IDENTIFY and prevented SMART. All four transient transport controls recovered with fresh checks and all 16 continuation reports verified. The 27 observation controls preserved the intended ownership state before callbacks. This covers the stated cases only. The [four unresolved secondary ports](../../../TODO.md#next-action) still require independent evidence.

**24 December · Real kernel checks.** Reproduce the [guest workflow](https://github.com/Julesc013/disktest/blob/dev/.github/workflows/guest.yml) from a tracked checkout. Use the exact archive permissions and both container commands there. The [launcher](https://github.com/Julesc013/disktest/blob/dev/tools/guest/boot.sh) runs a private initramfs without host drives, shared folders or network. Never run guest scripts on the host. Keep both read-only controls. A VirtIO disk must lack a direct SAS route. A stock emulated SAS disk must retain all five live identity observations yet stay out of the picker because the target port differs. The state drive must be excluded as both mounted and in use for records. Check both original image digests after shutdown. Reproduce port and VPD decisions locally with `python3 -B -m unittest tests.engine.test_sat_order tests.engine.test_linux_station tests.engine.test_station_picker tests.engine.test_discovery tests.engine.test_sas_link tests.engine.test_sas_wire tests.engine.test_native_order tests.engine.test_sas_protection`.

**24 December · Full Verify in a separate guest.** The [isolated order](https://github.com/Julesc013/disktest/blob/dev/tools/guest/verify.py) uses a dedicated VM identity. The [test target](https://github.com/Julesc013/disktest/blob/dev/tools/guest/target.h) is compiled into a separate QEMU executable. Require the eight command lengths, one rejected page, two distinct ends of the link, actual Linux ownership and partition checks, persistence and valid exports. Compare both entire images after power down to the independent generator. The two stock controls keep the distribution emulator. See [results and exact commands](../../WORK_0.9.0.md#24-december-2026-aedt--controller-and-port-evidence).

The [installed workflow](https://github.com/Julesc013/disktest/blob/dev/tools/guest/terminal.py) adds another boot with a real technician account, a foreground terminal and a system install. Only the guest harness calls the internal supervised entry point. Require denial of competing opens at approval and review and verify the user report against administrator evidence. Keep these VM fixtures out of every operator archive. Include `python3 -B -m tests.engine.measure_recording` in the [storage comparison](BENCH.md#what-gets-written-during-a-long-verify).

**24 December · Held orders and terminal loss.** Reproduce [8d754894](https://github.com/Julesc013/disktest/tree/8d754894ec781ea0ec16cecb950cc95f5cca08e8) or its successor in a clean Linux checkout as an ordinary user. Run `python3 -B -m unittest tests.engine.test_sat tests.engine.test_sat_order tests.engine.test_device_access tests.engine.test_operator_files tests.engine.test_held_terminals tests.engine.test_station_picker`. Follow with `python3 -IB tests/engine/measure_held_orders.py` and `python3 -IB tests/engine/measure_held_terminals.py`. These require real private files, PTYs and process groups. The disk and controller are substituted. The public launcher cannot perform destructive testing. Follow the [queue](../../../TODO.md#next-action) for the remaining virtual kernel, transport and delivery work. Do not grant release credit from an interpreter pass or a decoded historical log.

**24 December · Operator fields, site rules and received partitions.** Start from [cb1dc0f2](https://github.com/Julesc013/disktest/tree/cb1dc0f22763b261fcf3d34f2a9b7aad1b34fdc5) or its successor. Run `python3 -B -m unittest tests.engine.test_operator_fields tests.engine.test_settings_menu tests.engine.test_site_rules tests.engine.test_station_picker tests.engine.test_received_partitions tests.engine.test_linux_station tests.engine.test_block_counters`. Compare the [order defaults](../../../source/disktest/README.md#order-and-brand-defaults), [policy contract](PROCEDURE.md#one-policy-resolver) and [current provider](PROCEDURE.md#current-direct-sas-development-route) with the queue. Use the held order and substituted kernel throughout. A replacement trial does not qualify partition creation or external exclusion.

**24 December · Operator and write boundaries.** Read [the results and limits](../../WORK_0.9.0.md#24-december-2026-aedt--operator-input-and-write-custody). Run `python3 -B -m unittest tests.engine.test_action_meter tests.engine.test_progress_layout tests.engine.test_prompt_contract tests.engine.test_settings_menu tests.engine.test_write_overlap tests.engine.test_block_counters tests.engine.test_sas_writes` and `python3 -IB tests/engine/measure_terminals.py`. Keep the foreground test attached to its own pseudoterminal. Use a private home and the disposable providers. Independent opens and injected media changes exercise different failure paths. A lost order's incomplete report must pass only the incomplete verification path. Continue with the ownership and delivery items in [the queue](../../../TODO.md#next-action).

**23 December · Capacity, review and delivery.** Start with the [size sweep](BENCH.md#capacity-and-settlement) and [measurements](../../WORK_0.9.0.md#23-december-2026-aedt--capacity-and-delivery). Run `python3 -B -m unittest tests.engine.test_capacity tests.engine.test_activity_scale tests.engine.test_sas_writes tests.engine.test_progress_layout tests.engine.test_transfer_receipts tests.engine.test_application_receipt` from a clean checkout. Reproduce the multi-request failure independently of the aligned end and one-byte-short journal controls. The file change check applies to simulated regular files only. Rechecking timestamps does not establish exclusive physical access.

Use [the complete receipt download](../../../CONTRIBUTING.md#run-the-software-suite) for a single development run. Include both control artifacts alongside the interpreter and Linux lanes. The application matrix carries those controls and both installed predecessor histories into candidate assembly. The older workflow remains a separate prerequisite with retired scenario consumers. Reconcile each requirement before replacing those consumers. Keep the public hardware path closed until continuous exclusion, complete procedure evidence and independent release review are established.

**23 December · Request sizes and late review.** From an ordinary account run `python3 -B -m unittest tests.engine.test_requests tests.engine.test_block_counters tests.engine.test_sas_writes tests.engine.test_station_picker tests.engine.test_application_receipt`. Use [the measurement commands](BENCH.md#request-size-and-recovery) for actual large transfers. The [hosted workflow](https://github.com/Julesc013/disktest/blob/1afde8624652e43edcabc82d49a8fa40ee2f1d38/.github/workflows/workshop.yml) retains separate utility, provider and recovery files. The application receipts now include the Linux interpreter in each invocation digest. Rebuild the exact same revision when reconciling the receipts.

The [latest review](../../WORK_0.9.0.md#23-december-2026-aedt--request-size-and-late-review) requires two different controls. Change only the drive count after a settled PASS and expect withdrawal at review. Then model a change invisible to both the drive and host. The second case demonstrates the remaining ownership gap. Do not promote the direct provider until it prevents that competing access. An isolated local download rehearsal cannot certify the candidate publisher.

Start with the [direct station results](../../WORK_0.9.0.md#23-december-2026-aedt--direct-sas-station-and-evidence-recovery) and [current queue](../../../TODO.md#next-action). From a clean tree run `python3 -B -m unittest tests.engine.test_station_picker tests.engine.test_linux_station tests.engine.test_evidence_growth tests.engine.test_direct_diagnostic tests.engine.test_operator_account tests.engine.test_collect`. Continue with the full suite. Use synthetic proc, sysfs, endpoint and command observations only. No operator-supplied qualification is needed to develop the candidate.

**Command control and late withdrawal.** Run `python3 -B -m unittest tests.engine.test_inflight tests.engine.test_live_interrupt tests.engine.test_direct_diagnostic tests.engine.test_native_record tests.engine.test_review_controls tests.engine.test_self_test_controls`. Compare a withdrawn intent to an uncertain submission and a newly mounted target. Prove final layout and fresh health when authority survives. Exercise the visible helper with and without shared file table proof. Measure time to acknowledge a control separately from time to settle the actual command.

**23 December, W14-01–08.** Reproduce the [overnight behaviour](PROCEDURE.md#what-runs-until-morning) and [keyboard workflow](WORKSHOP.md#keyboard-and-approval-contract) from a clean frozen tree. Run `python3 -B -m unittest tests.engine.test_order_menu tests.engine.test_overnight_routes tests.engine.test_native_order tests.engine.test_workflow tests.engine.test_direct_order tests.engine.test_streaming tests.engine.test_portable_trial tests.engine.test_resolution_history tests.engine.test_review_boundary tests.engine.test_rehearsal`. Verify the four distributions on ordinary disk-backed temporary storage and tmpfs. Keep scripted exhaustion separate from live observation. Test late conflict after a quiet preview, unconfirmed evidence, EOF, Ctrl+C, reopen and all eight standard descriptor combinations. The same operator workflow now accepts a held Linux order in a substituted host test. The physical CLI and the production owner remain unavailable. See [Next action](../../../TODO.md#next-action).

**22 December, W14-05–07.** Inspect [settings, migration and installation scope](../../../source/disktest/README.md#settings-and-private-output). Run `python3 -B -m unittest tests.engine.test_install_locations tests.engine.test_defaults tests.engine.test_progress_layout tests.engine.test_streaming` in a disposable account. Recheck `python3 -B -m tests.engine.measure_install` and `python3 -B -m tests.engine.measure_delivery` on clean tracked source. Preserve the distinction between a managed portable tree and loose read-only distribution files. A reported byte marker has no settlement authority.

**22 December, W14-03–06.** [Updated operator and storage checks](../../WORK_0.9.0.md#22-december-2026-aedt--terminal-and-storage-recheck) cover four selectable levels, per-operation command summaries, permanent progress rows, activity observations, verified archives and pinned output directories. Run `python3 -B -m tests.engine.measure_archives` on Linux for isolated pressure checks. The direct SAS transport remains image-only. Next connect the same output checks to the real host observation boundary. Physical qualification follows a released candidate.

**Earlier on 22 December, W14-05/06.** The [scrolling console and private debug archive](../../../source/disktest/README.md#scrolling-console-and-automatic-diagnostics) are in the application. See [capture, crash and timing checks](../../WORK_0.9.0.md#22-december-2026-aedt--scrolling-console-and-verified-archives). Use a disposable home for automated runs. Exercise both a colour TTY and redirected output. Help, version and report verification remain read-only. The full-screen idea is deferred. Keep the next production-provider work focused on one verified path through discovery, preview, ownership, effects and final evidence.

Start with [TODO.md](../../../TODO.md) and the [active guide](../../../source/disktest/README.md). Review [the current tests](../../../tests/engine), [the engine](ENGINE.md) and [the measurements](../../WORK_0.9.0.md). The operator entry and managed formats now share one authored package. Verify both the negative inventory boundary and disposable end-to-end execution after changes.

```sh
python3 -IBS run.py --version
python3 -IBS run.py --fixture sas-direct-pi2 --scripted verify --tail-sample --report
python3 -IBS run.py --fixture sas-direct-ssd --scripted read --report
python3 -IB -m unittest discover -s tests/engine -t . -p 'test_workshop*.py' -v
python3 -B -m tests.engine.measure_workshop
python3 -B -m tests.engine.measure_requests
```

Do not infer physical capability from an inventory row or a fictional pass. The next integration must connect a held live attachment to complete observed protocol and health capabilities before review. Keep unhandled protections and unknown ownership explicit. Never substitute the simulated exclusion, idle or spare responses in a real route. Physical workshop acceptance follows a separately authorised RC and precedes stable release.

</details>

### Provider boundaries

Trace [observation](../../../source/disktest/inventory.py), [selection](../../../source/disktest/discovery.py), [holding the selected scope](../../../source/disktest/linux_owner.py) and [order acquisition](../../../source/disktest/sas_order.py) separately. `acquire` accepts only an image transport. `acquire_native` uses the Linux owner and requires a live exclusion lease before opening the selected disk. It accepts no image, alternate host or caller-supplied command transport. The [native entry tests](../../../tests/engine/test_native_order.py) replace the kernel boundary with fictional observations and an ordinary file. The internal [station](../../../source/disktest/linux_station.py) now holds the generic device and observes activity and the peer at dispatch. The [workshop foreground](../../../source/disktest/workshop.py) is exercised through kernel substitutions. The public entry has no physical path. Next prove exclusion across submission and completion, including transient independent clients, and connect the narrow device owner to the ordinary operator process. Never allow the application to turn a user preference into device authority.

A live order that exhausts its approved health methods can reconsider them on the existing observation schedule. Keep unknown effects, changed attachments, explicit skips and active firmware separate. A fixed script can finish when it has exhausted its observations. The [overnight cases](../../../tests/engine/test_overnight_routes.py) and [nested order cases](../../../tests/engine/test_route_isolation.py) exercise these differences.

## Verify a slice

Run from the appropriate root. The first command covers the model. The four reference checks exercise examples and an independent file harness. Use a second supported interpreter where available. The worker and journal checks use temporary files and up to sixteen worker processes.

```sh
python3 -IB -m unittest discover -s tests/engine -t . -v
python3 -IB docs/0.9.0/rc14/cases/check_ranges.py
python3 -IB docs/0.9.0/rc14/cases/check_journeys.py
python3 -IB docs/0.9.0/rc14/cases/check_controls.py
python3 -IB docs/0.9.0/rc14/cases/check_workers.py
python3 -IB docs/0.9.0/rc14/cases/compare_journals.py
python3 -IB tests/engine/measure_sessions.py
python3 -IB tests/engine/measure_sessions.py --supervised
python3 -IB tests/engine/measure_orders.py
python3 -IB tests/engine/measure_direct.py
python3 -IB tests/engine/measure_diagnostic.py
python3 -IB tests/engine/measure_terminals.py
python3 -IB tests/engine/measure_install.py
python3 -IB tests/engine/measure_delivery.py
python3 -IB run.py --scripted verify
python3 -IB run.py --scripted verify --report
python3 -IB run.py --fixture hpe-ssd --scripted read --report
python3 -IB run.py --fixture sas-direct-ssd-extended --scripted verify --short-test --tail-sample --report
python3 -IB tools/check_rc14_lineage.py
PYTHONPATH=source:tools:tests python3 -B -m unittest test_rc10_delivery test_rc11_delivery test_rc5_validation_lanes
```

Use the [historical driver](REVIEW.md#reproduce-without-a-drive) only for its frozen inputs. Never make a historical defect the success condition. Follow the actor, actual launches, effect ranges, synced prefix, next wake, current assessment and operator explanation to the end. A matching method label alone cannot demonstrate safe execution.

Follow the [remote checkpoint protocol](../rc10/CHECKPOINTS.md) with current work IDs. Commit the paired failing witness first, then a focused fix, then the verified result. Record the W14 unit, cases, evidence, exclusions and first remaining difference. Confirm remote SHAs after each push. Integrate passing slices into current `dev` after reconciling intervening commits. Update the [same queue](../../../TODO.md) at integration. Use actual Git history to identify the latest checkpoint.

## Cutover and delivery

W14-07 and W14-08 use the [release controls](../../../CONTRIBUTING.md#releases). These are technical references for those jobs.

- [Predecessor policy](../../../tools/validation_lanes.py) now binds the RC13 comparison to `f57a36cc15bc15c604267685e5ee5c15dfbd0603`. The [archived tree](../rc13/receipts/archive-f57a36cc/check_archive.txt) SHA-256 was independently reproduced as `f6ca21b31de9905a65ad7ba48b4f3beedeb300a19d86a3424751474ce7994462`. Preserve prior input rejection checks. Distinguish the installed predecessor and verify the new lifecycle and settings schema before cutover. The failed archive supplies no qualification credit.
- Review [discovery](../../../tools/source_metadata.py), [packaging](../../../tools/build_release.py), [application receipts](../../../tools/qualify_candidate.py), [local and supplied-file checks](../../../tools/verify_published_release.py) and the [candidate trigger](https://github.com/Julesc013/disktest/blob/dev/.github/workflows/candidate.yml). The active source is `source/disktest`. Keep the historical controller and published receipts intact. Testing a candidate branch can trigger publication. Use dev for review.
- Independently rebuild installer ZIP, portable pyz, wheel and source tar.zst. Verify actual PATH winners, clean and managed installations, upgrade, rollback and removal under both user and administrator scope. Exercise Bash, dash, Zsh and fish, supported interpreters and Linux userspaces. Keep booted platforms and physical results separate. Verify companion isolation and unchanged historical bytes.
- [Readiness](../../../tools/release_readiness.py) uses the [existing register](../rc5/RELEASE-READINESS.json). Bind independent review records and hashes for G1–G9 to the frozen source. Recheck every adverse finding, seal only the register, then run exact-source verification and publication preflight. The [candidate workflow](https://github.com/Julesc013/disktest/blob/dev/.github/workflows/candidate.yml) is a publication path. No rehearsal on a release branch.
- G10 checks the new tag and source, prerelease flag, unchanged latest stable and all seven downloads including delivery manifest, validation and checksums. Preserve public receipts. A material correction requires a new candidate. [A32 and G11](../STABLE-ACCEPTANCE.md) are separate from software publication. Use [the companion contract](../../../CONTRIBUTING.md#adaptive-lsblk-release-contract) for any future coordinated stable release.
