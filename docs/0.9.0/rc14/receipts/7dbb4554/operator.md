# Operator controls, evidence and integration

Independent reviewer `/root/operator_rc16` checked [7dbb4554](https://github.com/Julesc013/disktest/commit/7dbb4554b65b413a9b316841b23f23b200c5eab5). All 309 runtime and engine test paths in the review comparison matched GitHub. The reviewer used an ordinary Linux account with CPython 3.12.16 and private temporary directories for home, XDG settings, state and scratch storage.

## Reproduction

```bash
python3 -B -m unittest -v tests.engine.test_{station_mounts,prompt_contract,installed_orders,station_picker,operator_entry,workshop,order_menu,terminal_width,live_interrupt,settings_menu}
python3 -B -m unittest -v tests.engine.test_{delivery_result,retained_report,review_history,review_controls,self_test_controls,evidence,final_evidence,checkpoints,checkpoint_dispatch,checkpoint_command,checkpoint_observer}
python3 -B -m unittest -v tests.engine.test_{assessment,station_recheck,last_poll,final_input}
python3 -B -m unittest -v tests.engine.test_{held_terminals,parallel_orders,control_traces,operator_files,operator_io,order_obligations,export,order_matrix}
python3 -B -m unittest -v tests.engine.test_approval_gate
PYTHONPATH=tools python3 -B -c 'from pathlib import Path; import operator_gallery as g; g.verify_gallery(g.capture(Path.cwd()))'
python3 -B -c 'from tests.engine.measure_held_terminals import batch; batch(3, False); batch(3, True)'
```

| Group | Passed | Test seconds | Shell seconds | CPU seconds | Captured bytes |
| --- | ---: | ---: | ---: | ---: | ---: |
| Launch and prompts | 85 | 240.745 | 241.743 | 221.400 | 14,801 |
| Recovery and evidence | 60 | 190.436 | 191.213 | 185.572 | 12,576 |
| Assessment | 30 | 197.745 | 198.658 | 196.935 | 5,244 |
| Integrated orders | 40 | 258.308 | 259.132 | 263.470 | 7,887 |
| Approval | 4 | 0.016 | 0.389 | 0.384 | 864 |

## Decisions

**G1 passed.** The seven CLI cases supplied 48,891 bytes of reports, 88,493 bytes of journals and 46,078 bytes of native observations. The reviewer checked 102 CLI invocations, including refusal of 35 rehashed edits to identity, session, approval, journal hash or grade, seven half reports, fourteen changed journals, twelve altered native histories, seven wrong pairings and six standard refusal cases. The original reports still verified. Elapsed time was 79.294 seconds, child CPU was 77.340 seconds and peak RSS was 27,720 KiB.

**G5 passed.** Thirty terminal sessions exercised the retry prompt at 40, 80 and 120 columns including the reported arrow sequence, ordinary commands, default exit, paste and restoration of terminal attributes. Nine more used the managed entry with substituted identity, device observations and guards. Two Read orders, including one after removal of a fictional unknown mount and an arrow rescan, changed exactly the 512-byte sample and verified a 4,996-byte report each. Seven cancellation, setup, policy and busy-target cases left the image unchanged. These nine trials took 28.895 seconds, 24.114 child CPU seconds and 37,948 KiB peak RSS.

Across 60, 80 and 120 columns the reviewer exercised all twelve interactive display and recording combinations and four headless pairs. Queued and pasted Yes responses after Apply did not approve a plan. Eight additional 60×24 and 40×24 trials covered both colour states and accept or decline. All four fresh approvals produced one approval, one result and one log. All four exits produced none. The smaller group took 15.945 seconds, 9.066 child CPU seconds and 26,464 KiB peak RSS. With 2, 8 and 16 concurrent setup attempts, exactly one private adapter policy was created in each trial. A change in another task excluded all 26 previously eligible selections.

**Terminal limit.** At 12 columns a wrapped label can displace the highlight. Six rows can clip the settings panel. For this candidate use at least 60 columns and 24 rows and review the complete plan. Focus movement has no approval authority. Tiny terminal handling remains in the [work queue](../../../../../TODO.md).

**G8 passed.** The five groups passed 219 tests without skips, including a workload matrix with 2,400 passes and 4,000 expected transfers to other procedures. Eight local terminal captures totalled 51,176 bytes. Removing the required labels and reusing digests produced 40 expected refusals. Two batches of three terminal pairs produced five verified reports and one intentional destination failure with a peak PSS of 102,905 KiB. These two exercises took 69.045 seconds and 84.839 CPU seconds.

The [hosted terminal job](https://github.com/Julesc013/disktest/actions/runs/52444377326/job/162234977564) yielded 70 reports from 73 pairs with three intentional losses. Peak PSS was 545,113 KiB. Maximum log, diagnostic and archive sizes were 4,471, 112,283 and 4,864 bytes. The reviewer checked the job and upload identities, replayed the gallery and order checks and rejected seven changed counts and eight reused report digests. All 16 interactive or headless display and recording pairs retained verified report digests. Twelve produced logs, all free of terminal escape sequences. Down wrote two rows with zero full-line erases at 60–120 columns. Physical hardware, release bytes and public delivery are separate checks.
