# DiskTest 0.9.0-rc.14 independent review of settings, admission and custody

I reviewed [6eec429867701b895c68e83aa5ffdd29d694f916](https://github.com/Julesc013/disktest/commit/6eec429867701b895c68e83aa5ffdd29d694f916) as independent subagent `/root/custody_gate` on 29 December 2026 AEDT. I compared the release changes with [6be54b384165228149b5a6d5fb65c3fd4e60b333](https://github.com/Julesc013/disktest/commit/6be54b384165228149b5a6d5fb65c3fd4e60b333) and checked each correction against the preceding input.

| Gate | Decision | Scope |
| --- | --- | --- |
| R5-G2 | **PASS** | Choices, policy, permissions, installation locations and preferences migration |
| R5-G3 | **PASS** | Selection, identity, admission, activity and withdrawal |
| R5-G4 | **PASS** | Effect ordering, custody, exact coverage, recovery, final health and replay |

```json
{"independent_review":{"kind":"subagent","id":"/root/custody_gate","independent":true,"source_commit":"6eec429867701b895c68e83aa5ffdd29d694f916"}}
```

The checkout remained clean. Before and after the runs I matched 317 blobs totalling 3,387,130 bytes to Git. The schema 1 digest of 78 runtime files was `04e78c973a37da3ba66155edd3823a00b4872df808a831b2489200c23710e593`. The only change since [69d6783933419a785f536e3cba035105654e6289](https://github.com/Julesc013/disktest/commit/69d6783933419a785f536e3cba035105654e6289) was nine additions and three deletions in `tests/engine/test_delivery_result.py`.

## Findings and corrections

At [fa2c7fd1bb5db9965f2608cec7a90ead1494fca4](https://github.com/Julesc013/disktest/commit/fa2c7fd1bb5db9965f2608cec7a90ead1494fca4) I blocked G4. A failed transport obscured a complete adverse first parameter. Three 4Kn orders produced false PASS reports of 5,165 bytes each, accepted by the verifier. Contradictory result fields also permitted PASS in eight of sixteen simulated sequences and four more 4Kn orders.

At [56dabee7ab25c957755055bb6b728b462ea5f278](https://github.com/Julesc013/disktest/commit/56dabee7ab25c957755055bb6b728b462ea5f278) those controls passed. I kept G4 blocked after finding 192 false passes among 380 selected inputs. Two 4Kn orders reproduced accepted PASS reports with command and result pairs (7, 7) and (2, 8). The ordinary and incomplete verifiers also raised an exception on closed standard input. These issues were corrected at 69d67839. I repeated all 13 supplemental probes on 6eec4298 and added the pipe check on two interpreters. Previous runs are excluded from current totals.

## Current results and probe conditions

**G2.** Reading a synthetic 233-byte RC13 schema 4 file left it unchanged. Saving preserved the original with mode 0600. I checked four authority changes, a stale edit, three permissive modes, three duplicate keys and an unknown schema. All were refused. Crossing Auto, Read, Write, Verify and SMART with both diagnostic flags, both rule orders and four policies produced 160 plans. All 88 expected refusals held. The 72 valid plans rejected a changed short-test flag under stale authority.

**G3.** I removed eligibility from a simulated 4Kn unit with a nonmatching initiator, a 520-byte logical size, a read-only flag, host-managed zoning, two target ports or a sibling mount. Restoring each allowed a fresh selection. All twelve stale choices failed with zero opens. A held control admitted one order. Foreign, active or missing history, changed disk sequence and a new mount blocked five others. Restoring history did not revive withdrawn authority.

**G4 SAS.** Using `tests.engine.test_station_diagnostics.order` with `private_station(unit=4096)`, 32 blocks and SMART, I retained the first active page and later clean terminal. I supplied a second LOG SENSE page via `second`, setting `header.host_status = header.info = 1` after the fixture returned it. I used `page(entry(7, code=2, address=2, sense=(3,17,0)))` at 403 and 404 bytes and a full active row with result 15 and zero hours. Controls included a torn failure on clean transport and two successes. Four contradictory orders combined success or active status with conflicting address, sense or hours. I checked native bytes, starts, phases, grades, replay and saved reports.

With `tests.engine.test_sas_activity.SasActivity().begin()` I supplied an active row before OLD, a changed row before OLD, then DONE before OLD. The independent observer was busy, then busy or quiet, then quiet. I crossed command 2 with all 16 results and the other seven commands with result 7, using address 3 and sense (3, 17, 0). Seven additional code 2 failures used one-byte XOR masks at offsets 6 (128, 1, 2 or 4), 8 (16) or 20 (16 or 128). I crossed these inputs with lengths 24, 403 and 404 bytes, both activity states and confirmed or unconfirmed returns. None of 360 adverse cases passed. Twenty recovery controls used success, empty data or 23 bytes followed by a clean result. Expanding to all eight commands and sixteen results gave 1,640 cases including the original 380. I observed 1,344 withdrawals, 271 ungraded outcomes, five attributable failures and only the 20 expected passes. The different-command order withdrew with a verified 3,976-byte incomplete report. The unknown result left the diagnostic outstanding in a verified 5,328-byte closed report.

**G4 effects and recovery.** Nine 32-block 4Kn orders using `direct_fixture.trial`, 32,768-byte requests and explicit sample-based grading recorded 16 starts and 22 interrupted history reads. After activity I injected EINTR for short and EAGAIN for extended, adding three timeouts per test for sustained activity. A comparison interrupted by EIO resumed after the extended test. Ending during the short test left the image unchanged. Failure after skipping Read remained FAIL. Skipping Zero gave the configured sample-based PASS with missing surface and persistence. Skipping readback gave 32 persisted blocks, zero compared and No grade. Reopening Zero or the short test required fresh authority and final health. I measured 65,536 sample bytes, 262,144 principal bytes, 240,219 native bytes, 144,906 journal bytes and 78,953 report bytes. Replay agreed. Altering a verdict or closeout choice invalidated the report.

A live descendant retained its lease after the leader exited. An unsettled or failed descendant could not issue another write. Competing opens blocked dispatch or invalidated the result. A recovered journal required the exact native stream and inherited no provisional PASS. A changed final checkpoint blocked the affected command.

**G4 SAT and coverage.** Eight 33-block 4Kn orders issued 532 commands. Each read all 135,168 bytes and wrote one 4,096-byte sample at each end. IDENTIFY bracketed SMART, status and pages 1, 3, 4 and 6. Shortening page 4 by one byte or raising EAGAIN led to a fresh ticket and recovery. Pending sectors before the gap, changed serial or missing closing identity withdrew custody. Confirmed pending sectors and remap growth remained ungraded. All eight reports verified only in the correct state. Five pending-sector trials reached later health checks, including separate omissions of Read, Zero, comparison and readback.

I traced preadv and pwritev on files of 255, 256 and 257 blocks of 4,096 bytes with a 1 MiB request and 2 MiB checkpoint. Read, Write and Verify covered the expected intervals in 16 principal calls. The last size needed a 4,096-byte tail per pass. Reads totalled 7,176,192 bytes and writes 6,365,184 including samples and checks. Nine authentic reports verified and nine altered grades failed. An early observer had assumed all reads had tickets. I corrected it to count pre-approval layout reads separately. Verify uses a fresh nonce, so the three image hashes changed across runs while coverage and report validation matched.

**Delivery.** I ran all five delivery methods on CPython 3.12.16 and 3.13.5. Removing `fcntl.F_GETPIPE_SZ` and observing the real calls to `os.set_blocking`, `os.write` and `subprocess.run` during the changed test showed sixteen 4,096-byte fills and blocked writes of 4,096 bytes and one byte. The test restored blocking before launch on each interpreter. The normal, lost output, lost warning and saturated warning cases returned 0, 3, 3 and 3, agreeing with the sealed diagnostics. For closed and empty standard input the ordinary, incomplete and diagnostic verifiers returned 3 with no traceback or standard output.

## Local commands and measurements

I used Linux 6.18.64 x86_64, an ordinary account, a private home, XDG and temporary paths, and one CPU. The commands ran serially from the checkout. `$PROBES` denotes the private reviewer directory. The supplemental scripts are outside the checkout. Their inputs and checks are recorded above.

```bash
python3 -B -m unittest -v tests.engine.test_delivery_result
/usr/bin/python3 -IBS -c 'import sys, unittest; sys.path.insert(0,"."); unittest.main(module=None,argv=["unittest","-v","tests.engine.test_delivery_result"])'
python3 -B -m unittest -v tests.engine.test_{installed_orders,station_picker,device_access,checkpoint_dispatch,write_overlap}
python3 -B -m unittest -v tests.engine.test_{defaults,site_rules,approval_gate,operator_account,install_locations,discovery,disk_identity,sas_activity,sas_history,review_history,self_test_controls,retained_report,direct_recovery,writer_custody,final_evidence}
for probe in no_constant sweep fullsweep contradiction unknown returned ambiguous stdin_probe choices selection firmware skipalert sat extents
do
    python3 -IBS "$PROBES/$probe.py"
done
/usr/bin/python3 -IBS "$PROBES/no_constant.py"
```

All 125 distinct methods passed in 130 executions, with five repeated on the second interpreter. All 15 supplemental runs passed. I measured 654.070 elapsed seconds, 334.750 CPU seconds, peak RSS of 46,196 KiB from Linux wait4 and 50,686 captured bytes across the 19 commands.

## Hosted checks on 6eec4298

I checked [application run 52322560958](https://github.com/Julesc013/disktest/actions/runs/52322560958) against the frozen SHA and `dev`. I read both attempts’ job lists, decoded job logs and artifact metadata through GitHub Actions. The first attempt had 29 successful jobs, one failure and a skipped downstream rebuild. The second attempt completed successfully on the same code.

**Interpreter results.** The earlier [Python 3.8.20 job](https://github.com/Julesc013/disktest/actions/runs/52315166490/job/161795739320) reported a single error when the saturated warning test requested `fcntl.F_GETPIPE_SZ`. The [current 3.8.20 job](https://github.com/Julesc013/disktest/actions/runs/52322560958/job/161821044708) used the same CPython source digest. Its unittest log reported 1,322 passing methods in 2,466.260 seconds, including the changed test. All nine versions from 3.8.20 through the 3.16.0a2 preview ran the same ordered set of 1,322 distinct methods. I normalized the names to module, class and method, one LF-terminated ID per line. Their SHA-256 was `03d3c88cbb636a20b8ae8c166f43bb943d61131a56501888cf9460a2f8b9012d`. Each log confirmed unchanged inputs and success for seven specific controls covering pipe loss, absent input or descriptors, failed transport, inconsistent results, unknown codes or invalid flags, and confirmation after a skipped phase. The nine CLI runs reported 63 successful offline orders, 63 rejected report edits and 54 rejected invocations in total. I checked the source and runtime digest and nonphysical scope in all twelve Linux userspace logs.

**G2.** The [package and upgrade job](https://github.com/Julesc013/disktest/actions/runs/52322560958/job/161821044514) reported 13 transitions from the private installation exercise with RC13 input `f57a36cc15bc15c604267685e5ee5c15dfbd0603`. It preserved preferences, matched eight reports and refused a wrong archive and cross-read. The SAS system guest completed upgrade, rollback and re-upgrade with Bash, dash, Zsh and fish. Both SAS and virtio rejected a group-writable installer, kept administrative state separate, delegated three operator files and retained technician files after uninstall.

The first [orders guest](https://github.com/Julesc013/disktest/actions/runs/52322560958/job/161820940600) failed in the Debian 13 image build. The kernel packaging script could not create or replace `/initrd.img`. No DiskTest guest boot was logged. I checked the successful [orders retry](https://github.com/Julesc013/disktest/actions/runs/52322560958/job/161863400751) and [seven-file rehearsal](https://github.com/Julesc013/disktest/actions/runs/52322560958/job/161881496541) on the same commit.

**G3 and G4.** I matched the 10 orders, [11 recovery](https://github.com/Julesc013/disktest/actions/runs/52322560958/job/161820940398) and [17 transport](https://github.com/Julesc013/disktest/actions/runs/52322560958/job/161820940599) consoles to the order in `tools/guest/boot.sh`. I removed Actions timestamps, joined each body between BEGIN and END with LF including its final LF, and recomputed all 38 SHA-256 values over 20,814 bytes. Each matched its host marker with one guest PASS and the lifecycle marker only in the SAS system boot. I removed a pass or end marker, appended one byte inside a boot, truncated the final boot, appended a detached pass or changed the starting label in each batch. I also removed the SAS lifecycle marker. My parser rejected all 19 altered transcripts.

Inconsistent ATA registers, an earlier writer and an independent quiet port each excluded one target before order entry. All seven admitted orders denied a competing writer at approval and review and excluded a second controller both times. Six PASS reports and one FAIL report verified only in their original grade. The SAT order retained full ATA identity and final health. Pausing and resuming retained custody.

Transferred descriptors blocked selection until close. A changed initiator after submission prevented credit and a second write. DiskTest withdrew before the first write on bad history or a generation change. Excess traffic prevented a second sample. Recovery retained a single active self-test without grading, denied persistence and removal credit on an uncertain write, rejected stale intent and accounted for 65,538 written blocks in the metered run. The media case verified FAIL after complete comparison and one final health check. An unsolicited failed diagnostic at Exit withdrew an earlier PASS.

I matched 38 upload log entries totalling 2,651,888 bytes to the run’s artifact list by run, SHA, name, ID, size and digest. I tested the first 36 records with six mutations. Comparison rejected missing and duplicated artifacts, changed hash or size, and foreign run or commit identifiers.

## Archive replay and independent cross-checks

I reviewed the [read-only replay workflow](https://github.com/Julesc013/disktest/blob/7f64b8361baab691c9db1ff7fb9e4afcbfaa1cab/.github/workflows/measurement-review.yml) and [successful replay job](https://github.com/Julesc013/disktest/actions/runs/52340853941/job/161883522216). The workflow checked out 6eec4298 and fetched the application artifacts. It hashed the raw ZIPs, compared 50 members with their extracted copies, reassembled the offline matrix and rebuilt the seven delivery files. The validation and checksum files matched byte for byte. The replay confirmed 63 CLI reports, 54 CLI refusals, 144 Linux userspace reports with rejected edits and 73 operator pairs. Three adverse rows each withheld one report. Fourteen negative controls were rejected, including a fabricated Python 3.8 skip, reversed CLI order, a rehashed grade change, a truncated journal and a duplicate boot.

I decoded the 28 consecutively numbered `RC14_PACKET` frames from the job log as one base64 stream. The 36,916-byte JSON had SHA-256 `ded862c8e15d1c524c4afc172905643876a468cf8cdb1ee567fa745d197c4eea`. I compared the packet with the application logs, GitHub artifact records and Git tree `323c274f243fdad12ff683da49fa0ce3858d100d`. I recomputed the runtime digest from the sorted file table and matched every boot digest, all seven rehearsal hashes, all nine interpreter receipts and the twelve userspace receipt hashes. My comparison rejected separate changes to the tree, runtime hash, ordered boots, artifact ID, Python 3.8 skip count, validation hash and negative control list.

For each guest job I also reconstructed the complete console from the first emulator line through the last verified marker. The log combines standard output and standard error. I separated ten controller sector-count lines outside the boot bodies, as [boot.sh](https://github.com/Julesc013/disktest/blob/6eec429867701b895c68e83aa5ffdd29d694f916/tools/guest/boot.sh) sends them to standard error. The resulting orders, recovery and transport streams were 6,432, 9,140 and 14,325 bytes. Their SHA-256 values matched all three console members. I rebuilt the three guest JSON records from the ordered boot digests, predecessor, source, run and console hashes. All three records and the rehearsal summary matched their member hashes. I relied on the replay job for raw ZIP extraction.

## Limits

The workspace disconnected after local verification and before hosted review. I reconstructed the local section from the recorded results. The private local receipt, measurement manifest and probe archive were last checked with SHA-256 values `7da2a2212ba4d133d26dbc9f32d2df5c1146954994e433e255e714386b37b8da`, `23ae111a70b2fd3f2fdc515040daaac34d259ef62d6011378d37231b3612c226` and `0f4b25927f1816426c9832301544f433b19b0d0a5636e4acb42f01a941b77319` respectively. Their continued availability is unverified.

The local checks used synthetic hosts, disposable files and private terminals. The repository fixture can use temporary shared memory files for 512-byte direct I/O. The hosted checks covered Linux userspace and disposable virtual guests. They cannot establish physical controller behaviour or power-loss safety. This review does not authorize physical media access, deployment or publication.
