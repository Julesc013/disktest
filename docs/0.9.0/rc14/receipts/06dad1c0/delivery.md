# Distribution, compatibility and operator instructions

Reviewer `/root/publication_review` passed G6 and G9 on [06dad1c0](https://github.com/Julesc013/disktest/commit/06dad1c00bc79643b98073f6e582929a589f03f2), tree `2dd7f411dee2056b416cb96f5471499d451d1bba`. All 800 local Git blobs (9,988,302 bytes) matched the remote including the 53 changed files. The remote executable bit on `run.py` was absent in the local mirror, where the reviewer invoked it via Python. All 78 runtime hashes matched every hosted delivery manifest. The [source job](https://github.com/Julesc013/disktest/actions/runs/52406537462/job/162107802599) covered 3,708 inputs excluding the register with fingerprint `b23842a6f398235a8b92af319f1a04619a34f1fed2b91bced95d98318f3191f0`.

## G6 · Delivery and maintenance

Use an ordinary account and a temporary private home, prefix and XDG directories. From a clean checkout set `d=$(mktemp -d)` and run the following in Bash. Use the transaction printed by setup for rollback.

```bash
python3 -B tools/build_formats.py --output-dir "$d/dist" --expect-version 0.9.0-rc.15
python3 -IB tests/engine/measure_delivery.py --downloads "$d/dist"
mkdir "$d/old"
git archive e7d6543e1805d2fcb1d8da092d28b7f2e39a2127 -- run.py install.py tools/disktest_launcher.py tools/inventory_custody.py source/disktest | tar -xf - -C "$d/old"
prefix="$d/prefix path"
python3 -IBS "$d/old/install.py" setup --scope user --prefix "$prefix" --source "$d/old" --apply --json
manager="$prefix/bin/disktest-manage"
entry="$prefix/bin/disktest"
archive="$d/dist/DiskTest-0.9.0-rc.15-python.zip"
digest=$(sha256sum "$archive" | cut -d ' ' -f 1)
"$manager" setup --scope user --source "$archive" --expected-sha256 "$digest"
"$entry" --version
"$manager" status --json
"$manager" doctor --smoke --json
```

The reviewer matched all 81 relevant predecessor inputs to the published commit. A wrong digest, a tag without a digest, a request for latest and an unelevated system request all failed. Blank input cancelled setup and kept RC14 active. APPLY switched to RC15. Version, settings, status and doctor passed. Running `"$manager" rollback --transaction "$transaction" --apply --json` restored RC14. Upgrade, repeat setup and recovery preserved user preferences. Omitting scope on the installed shortcut kept the recorded user scope. Uninstall retained the settings.

The prior installer's exact-tag acquisition accepted the expected named ZIP through an in-memory opener. It rejected wrong tag, missing or duplicate asset, wrong URL, draft, unapproved prerelease, absent or mismatched digest, wrong size and changed bytes. The reviewer verified live metadata for 54 assets across RC7–14 with the prior tags, branches, main and latest stable. Eleven independent mutations of the RC14 metadata failed.

All six local outputs reproduced. The installer ZIP, pyz, wheel and source archive each returned two expected passes, one expected stop and nine refusals. The partial mirror did not include the entire frozen ZIP. The remote filter selected 1,360 authored source members totalling 24,910,280 bytes. Independent staging of the runtime, README, Python metadata and build backend reproduced the three portable payloads byte for byte with the remote build identity. The reviewer checked all 82 wheel RECORD rows. The pyz identified RC15 and refused bare and workshop invocations.

The [hosted package job](https://github.com/Julesc013/disktest/actions/runs/52406537462/job/162107940700) passed 13 custom-prefix transitions, eight reports and both wrong-input controls with Bash, Zsh and dash. Its private ZIP of 6,602,216 bytes matched a [separate interactive upgrade](https://github.com/Julesc013/disktest/actions/runs/52407275894) from the actual published RC14 ZIP. The release archive has a separate identity.

## G7 · Compatibility checks

```bash
python3 -IBS tools/qualify_application_cli.py --expected-python 3.12.16 --output "$d/cli.json"
/usr/bin/python3 -IBS tools/qualify_application_cli.py --expected-python 3.13.5 --output "$d/cli-alt.json"
python3 -IBS tools/test_qualification.py
python3 -B .github/check_qualification.py
python3 -B tools/validation_lanes.py --github-output "$d/catalog"
```

Both local interpreters ran seven orders, rejected seven changed reports and refused six invalid commands apiece. The qualification checks passed four and nine tests. Requesting 3.8.20 from 3.12.16 produced no receipt. Twenty mutations failed in `check_application_matrix.validate_cli_lane`, including recomputed false grades, false samples, incomplete native replies, exchanged journals, duplicated sessions, substituted invocation, interpreter and runtime, and false successes on altered reports. None altered the accepted records.

The twelve Linux userspaces included eleven image identities and SystemRescue 13.03. All emitted the same manifest with SHA-256 `1e5613b48636582bcbeff7310f3f519b7e265b006a88e05fb6cae969da500a56`. The reviewer checked the twelve Linux uploads and the package and terminal artifacts against API digests and commit identities. The full archive replay is separate.

## G9 · Instructions and captures

```bash
python3 -B -m unittest -v tests.engine.test_{application,install_locations,installer_closure,installed_orders,operator_entry,rehearsal,operator_guides,candidate_history,lineage,delivery_links}
python3 -B -m unittest tests.engine.test_{console,delivery_result,terminal_width,held_terminals,operator_io,operator_fields,operator_files,operator_account}
python3 -B tools/check_public_markdown.py --version 0.9.0-rc.15
PYTHONPATH=tools python3 -B -c 'from pathlib import Path; import operator_gallery as g; g.verify_gallery(g.capture(Path.cwd()))'
```

The first group passed 51 of 52 locally in 79.924 seconds. The partial mirror lacked 151 guide targets referenced 240 times. The exact remote tree resolved 1,612 references across 64 documents including four release-tag links and three anchors. The missing-target check passed in the complete hosted checkout. The second group passed 44 of 44 in 47.581 seconds. Markdown and release formatting passed.

The guide's first-install Python body ran without elevation under a private user prefix. An incorrect digest and an extra source argument failed. Preview made no changes and Apply installed RC15. The scripted Read and verification instructions ran verbatim in a POSIX shell. The installed user command refused bare, `--workshop`, `--workshop --scripted read`, `--display normal` and `--demo --scripted read` with statuses 2, 125, 2, 2 and 2. Five explicit scripted modes produced verified reports. All five reports truncated to 70 bytes returned status 3.

Eight local terminal journeys across 40–160 columns produced 58,499 bytes in the first run. The [hosted terminal check](https://github.com/Julesc013/disktest/actions/runs/52406537462/job/162107802765) produced 70 reports and three intentional output interruptions. The reviewer rejected twelve changes to totals, output sizes, gallery order, widths, unique screen and report identities, approval and grade consistency. This does not resolve visual flicker.

| Repeat check | Wall s | User s | System s | Peak child RSS in KiB |
| --- | ---: | ---: | ---: | ---: |
| Installed shortcut and five orders | 20.555 | 16.304 | 3.416 | 39,320 |
| CLI qualification | 24.240 | 21.110 | 2.978 | 27,332 |
| Eight terminal captures and adverse cases | 37.096 | 30.589 | 6.415 | 34,636 |
| Installer guide and walkthrough | 4.953 | 4.102 | 0.896 | 38,692 |
| Reproduction of three portable formats | 1.599 | 1.469 | 0.137 | 36,992 |

## G7 · Final independent decision

The reviewer passed G7 after the hosted [Python 3.8.20 lane](https://github.com/Julesc013/disktest/actions/runs/52406537462/job/162107940839) completed its 1,327 methods in 3,498.616 s. The nine interpreter results comprised 11,943 successful methods, including the three native ext4 tests and five new selection and setup tests on each version. No errors, failures or skips occurred. The ordered fully qualified method names with one newline each occupied 141,238 bytes, SHA-256 `7d32826de1708599309d58f5725ef0f22429df760383863844da1bc8a2cc3f38`.

The reviewer downloaded the 36 original lane archives independently of the later matrix and release assembly. They checked 1,909,204 compressed bytes, 46 members, 9,691,738 expanded bytes, and the source identity of each receipt. The SHA-256 of the sorted digest list was `15567e704b937431d2cce12aec1689294521a6dd1992e9ddc6fec92f5f52ed05`. Each line has the archive SHA-256, two spaces, artifact name with .zip and LF, ordered by artifact name. All 207 distinct reports and sessions replayed correctly using the matching pyz and retained evidence, with 144 Linux and 63 interpreter reports. The ten order, eleven recovery and seventeen transport boots replayed from the three consoles. Six modified controls failed as expected. These checks qualify software only.

The suite input check matched 764 additional files per receipt (527 test files, 89 tools, one installer, 117 documents and 30 fixtures or configuration files). Python 3.8.20 used the verified source fallback. Python 3.16.0a2 is experimental. The three UBI environments lacked fio and e2fsprogs from their enabled repositories. Linux userspaces shared the runner kernel and SystemRescue was extracted. The reviewer used `validate_userspace`, `validate_cli_lane` and `replay_recording` with the matching pyz. Twelve altered Linux results, eight contradictory captures, six modified delivery transitions and six edited guest controls failed.

```bash
python -IB tests/run_suite_08.py --application --verbose --expected-python "$version" --report-json "$out/application-$series.json"
python -IB tools/qualify_application_cli.py --expected-python "$version" --output "$out/application-cli-$series.json"
python3 -B -m unittest -v tests.engine.test_application_receipt tests.engine.test_application_cli
python3 -B -m unittest -v tests.engine.test_delivery_links
```
