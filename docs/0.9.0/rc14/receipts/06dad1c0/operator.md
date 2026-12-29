# Evidence, interaction and integration

Independent reviewer `/root/operator_review` passed G1, G5 and G8 on [06dad1c0](https://github.com/Julesc013/disktest/commit/06dad1c00bc79643b98073f6e582929a589f03f2). Before and after testing, the 800 local files matched the remote Git blobs. The SHA-256 of the 78-file runtime was `0e9420812665469f6fd2518c42acbdd0de2bbb15c64274f21d8d98c0cc438ac3`. The reviewer used CPython 3.12.16 on Linux x86-64, fresh private home, XDG and temporary directories, synthetic hosts and disposable files under an ordinary account.

## Reproduction

```bash
python3 -B -m unittest -v tests.engine.test_{installed_orders,station_picker,operator_entry,workshop,order_menu,terminal_width,live_interrupt}
python3 -B -m unittest -v tests.engine.test_{delivery_result,retained_report,review_history,review_controls,self_test_controls,evidence,final_evidence,checkpoints,checkpoint_dispatch,checkpoint_command,checkpoint_observer}
python3 -B -m unittest -v tests.engine.test_{held_terminals,parallel_orders,control_traces,operator_files,operator_io,order_obligations,export,order_matrix}
PYTHONPATH=tools python3 -B -c 'from pathlib import Path; import operator_gallery as g; g.verify_gallery(g.capture(Path.cwd()))'
python3 -B -c 'from tests.engine.measure_held_terminals import batch; batch(3, False); batch(3, True)'
```

| Group | Passed | Test elapsed s | Shell elapsed s | CPU s | Captured bytes |
| --- | ---: | ---: | ---: | ---: | ---: |
| Launch and controls | 65 | 175.772 | 176.351 | 165.393 | 11,298 |
| Evidence and recovery | 60 | 134.043 | 134.864 | 131.299 | 12,621 |
| Integration and workload matrix | 40 | 252.868 | 253.512 | 258.290 | 7,938 |

The 165 tests ran without skips. The workload matrix included 2,400 complete passes and 4,000 expected transfers to other procedures. The reviewer did not modify the application, release it or connect to physical drives.

## Decisions

**G1 passed.** Interrupting the issuer at nine points each on 512-byte and 4,096-byte paths retained verifiable evidence, rejected a substituted PASS and granted no new authority. The reviewer ran the seven orders from `tools/qualify_application_cli.py` with `--keep-evidence` and `--report` plus `--keep-native` on four direct cases, then used `--verify-report` with each journal. All seven verified both initially and after restoring evidence. The reports totalled 48,891 bytes and the retained evidence 134,571 bytes. Verification rejected 35 rehashed changes to grade, order, session, approval or journal digest, seven half-reports, fourteen truncated or changed journals and seven cross-paired reports. Six standard refusals and six extra entry controls returned their expected statuses. These 96 invocations took 59.054 s elapsed, 58.675 s child CPU and 27,092 KiB peak child RSS.

**G5 passed.** The reviewer invoked `bootstrap.main([])` in seven 80-column foreground terminals, substituting installed identity, scope and kernel guard on `private_station()` and exercising the real supervisor, picker and operator file child. Exit, unrelated policy, empty confirmation, duplicate selection, setup alone and declining the order all left the image unchanged. The approved Read changed the first 512 bytes and left 15,872 bytes unchanged. The 5,003-byte report verified against 7,966 journal bytes and 8,119 native bytes. The physical picker appeared without fallback. The report identified the actual disposable provider. Seven journeys took 15.777 s elapsed, 15.631 s child CPU and 38,740 KiB peak child RSS. Verification rejected eight missing, truncated, reordered or duplicated native records and passed after restoration.

The reviewer synchronised groups of 2, 8 and 16 calls to `_setup` at `os.link` with a threading barrier. Each group created a single private 0600 policy with one link. All 23 competing attempts failed without replacement. All 26 refreshed selections succeeded, with no temporary names or drive opens. Eight terminal captures across 40–160 columns produced 59,001 bytes. Removing approval, controls, assessment or review labels caused 32 refusals. Capture and verification took 40.630 s and 34,768 KiB peak child RSS.

**G8 passed.** Six owner and writer pairs produced five verified reports and one correctly refused replacement destination. A terminal disconnect preserved the surviving report. Peak batch PSS was 103,546 KiB, elapsed time 15.166 s and child CPU 32.190 s. The [hosted terminal job](https://github.com/Julesc013/disktest/actions/runs/52406537462/job/162107802765) produced 70 reports and three intended destination interruptions in 73 pairs. Peak PSS was 546,452 KiB. The largest operator log, decoded diagnostic and compressed archive were 4,471, 112,307 and 4,896 bytes. Seven changed report totals and eight reused gallery digests were rejected. Upload 18097001357 matched its API record at 5,576 bytes with digest `163eebdfe6b82448a4b668a3340453cb977da1eecf7f98ebc3384f2f7fd5f32d`. The reviewer matched all 78 runtime digests and the four package lengths and hashes across twelve Linux jobs. The API metadata for the twelve workflow archives matched the logs and totalled 742,325 bytes. Archive replay is a separate check.

## Remaining display findings

At 80 and 120 columns one Down key in Change emitted 348 bytes, 18 erase-line commands, eight cursor-up commands and all nine labels. In three 120-column terminals the sequence Auto → Verify → Read produced three screen plans but only the final plan in each operator log. Each screen and log retained one approval and one PASS. These observations describe rendering cost and visibility. They do not measure physical display hardware.
