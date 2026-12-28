# Independent review of evidence, operator controls and integration

Signed on 28 December 2026 UTC by reviewer `/root/recovery_gate`, kind `subagent`, independent `true`, for DiskTest `0.9.0-rc.14` [source commit `6eec429867701b895c68e83aa5ffdd29d694f916`](https://github.com/Julesc013/disktest/commit/6eec429867701b895c68e83aa5ffdd29d694f916). I independently recomputed the schema 1 runtime SHA-256 `04e78c973a37da3ba66155edd3823a00b4872df808a831b2489200c23710e593` over 78 tracked files. The read-only checkout was clean before and after testing.

| Gate | Independent decision on the reviewed source |
| --- | --- |
| R5-G1 | **Passed** for journal integrity, native evidence, recovery and final delivery |
| R5-G5 | **Passed** for synthetic operator journeys, explicit confirmation, controls and review |
| R5-G8 | **Passed** for software integration, retention, concurrency and the hosted evidence checked below |

## Findings and repeated checks

On `fa2c7fd1` I reproduced a lost stdout report sealed as success, exit 120 or blocked warning output, an omitted confirming health observation after Skip, missing active controls in the settled report and a retry offered after conclusive SMART failure. I verified corrections on `56dabee7` and `69d67839`. The [last change](https://github.com/Julesc013/disktest/compare/69d6783933419a785f536e3cba035105654e6289...6eec429867701b895c68e83aa5ffdd29d694f916) affected only `tests/engine/test_delivery_result.py`. The runtime digest stayed identical.

I ran 34 affected methods on CPython 3.12.16. On 3.12.16 and 3.13.5 I removed `fcntl.F_GETPIPE_SZ` in the test process. The predecessor raised AttributeError before its fourth child. On the accepted source I verified restored blocking mode, no write readiness and unread counts of 65,536 and 4,096 bytes at launch in separate trials. On these two interpreters the corrected test returned the expected child exits 0, 3, 3 and 3 for each capacity. I checked the actual CPython 3.8 run separately below.

I repeated the following probes on the accepted source.

- With a fresh private home and separate writable XDG directories, close or fill stdout, deny file creation with home mode 0500, close or fill stderr and combine losses. The launcher and diagnostic agreed on 0 for complete delivery and 3 for failed delivery. Every surviving report verified. Segmented Verify rejected a 4,096-byte fragment while its complete 13,270-byte file verified. Moving the approved report directory left its replacement empty.
- On the held SATA Read fixture, return `pages(remapped=1)[1]` for `log-3` on the first post and restore the original. Skip Read now produces post tickets 6 and 7 with a positive wait and a recorded regression. Sustained growth after skipping comparison produces tickets 6 and 8. All five adverse orders withheld a grade.
- Skip or End during SMART retained the accepted request and one original ticket through a transient EBUSY. Six reports verified. Fifty journal or native changes and 18 rehashed edits to control text failed verification. No conclusive test offered a retry. A separately skipped zero pass required fresh consent and ran once without reissuing SMART.
- After an active page, vary the first parameter length, flags, result, quiet observation, confirmation and control. All 128 complete adverse parameters vetoed a later clean grade. All 32 truncated controls passed on later valid evidence. Eight foreground journeys refused 64 alterations. Across 128 guarded orders all 16 display and recording pairs preserved each case's actions and report bytes.

## Reproduction and cost

Run as an ordinary user with empty private directories outside the checkout.

```bash
python3 -B -m unittest -v tests.engine.test_{delivery_result,retained_report,review_history,review_controls,self_test_controls,sas_activity}
python3 -IBS run.py --scripted read --save-report --report --keep-evidence "$trial/journal"
python3 -B tools/build_formats.py --output-dir "$OUT/formats" --expect-version 0.9.0-rc.14
```

The four packages, manifest and checksum list matched the supplied local build byte for byte. Manifest SHA-256 was `7b839762487cf8d72c6accf87b25470a333ef622b18699b9b4aa4957f20cde91`. All seven public portable orders passed. The source and portable verifiers accepted 48,891 report bytes against 134,613 evidence bytes. I observed 35 rehashed report refusals, seven rejected journal substitutions and six expected CLI refusals.

| Accepted input, one shared CPU | Elapsed s | CPU s | Peak child KiB | Captured bytes |
| --- | ---: | ---: | ---: | ---: |
| Affected methods and compatibility probes | 37.83 | 32.80 | 35,072 | 7,089 |
| Controls and delivery | 131.66 | 122.41 | 43,240 | 14,885 |
| Build and portable entry | 41.25 | 40.22 | 49,868 | 11,213 |

Separately, the runtime-identical predecessor passed 74 supervised sessions and refused all duplicate claims. Thirty-seven archive writers recovered 151,552 events including 18 interrupted files. These were simulated hosts, disposable files and software measurements. They establish no physical qualification or stable acceptance.

I reconstructed this local summary from recorded results after the workspace disconnected on 28 December 2026 UTC. I could not reopen the original local logs at that point. I checked the hosted records separately through GitHub.

## Application and hosted replay

I reviewed [run 52322560958](https://github.com/Julesc013/disktest/actions/runs/52322560958) through its second attempt, including [managed orders](https://github.com/Julesc013/disktest/actions/runs/52322560958/job/161863400751) and the [rehearsal](https://github.com/Julesc013/disktest/actions/runs/52322560958/job/161881496541). I inspected [the replay workflow at `7f64b8361baab691c9db1ff7fb9e4afcbfaa1cab`](https://github.com/Julesc013/disktest/blob/7f64b8361baab691c9db1ff7fb9e4afcbfaa1cab/.github/workflows/measurement-review.yml) and decoded all 28 numbered frames in [job 161883522216](https://github.com/Julesc013/disktest/actions/runs/52340853941/job/161883522216). The decoded JSON has 36,916 bytes and SHA-256 `ded862c8e15d1c524c4afc172905643876a468cf8cdb1ee567fa745d197c4eea`.

The replay job downloaded the ZIPs and checked every member against a separate extraction. I independently matched all 38 archive names, IDs, lengths and digests to both GitHub metadata and the original upload logs. They contained 50 files and totalled 2,651,888 compressed bytes. The SHA-256 of the digest list in ascending numerical ID order, formatted as `sha256sum` output with filenames `<id>.zip`, was `b624ecd1e783cf05705bfd34d6df1cefef1a9718ede43efe4a96d759280be90a`.

The [original Python 3.8 failure](https://github.com/Julesc013/disktest/actions/runs/52315166490/job/161795739320) was the unavailable pipe constant. In the [accepted 3.8.20 job](https://github.com/Julesc013/disktest/actions/runs/52322560958/job/161863504257) the same test passed. I compared all nine original Python job logs. CPython 3.8 through 3.15 and 3.16.0a2 reported the same 1,322 distinct methods in order, including the pipe test. All 11,898 results passed without skips. Durations in the nine receipts summed to 21,412.829 seconds.

The replay ran `python -B tools/check_application_matrix.py "$folder/lanes"` on 32 original inputs and reproduced the archived matrix byte for byte. It verified 63 CLI reports and 144 Linux reports across 12 userspaces, confirmed 54 expected CLI refusals and checked rejection of all four damaged package formats. The 14 rejected alterations included a skip, missing and reordered orders, a rehashed grade also tested against the rebuilt reader, a truncated journal, missing and duplicate boots, a fabricated terminal report and a reduced method count. My separate comparison rejected 17 altered packets covering source, archives, attachments, totals, controls, guests and terminals.

From the original console logs I independently hashed the LF-terminated text inside each boot, checked one guest pass per boot and matched all 10 managed, 11 recovery and 17 transport hashes in order. Four managed reads recorded 65,536 distinct sectors each. The original operator record matched the replay including all eight gallery entries. Seven batches of 1, 8, 8, 12, 12, 16 and 16 terminal pairs yielded 70 reports and three expected interruptions to delivery. Peak batch PSS was 546,794 KiB. The largest log, debug and archive observations were 4,471, 112,285 and 4,880 bytes respectively.

The replay ran `python -B tools/qualify_candidate.py --evidence-root "$folder/inputs" --commit "$INPUT_COMMIT" --workflow-url "https://github.com/Julesc013/disktest/actions/runs/52322560958" --output "$folder/formats"`. The validation and checksum files matched the rehearsal. I reproduced the SHA-256 of the six-entry checksum list, `c7d7d879181ec2c64a5ea603ca0bb48c773b90564fada9f2ed53549a93c37412`. The four package digests matched my local rebuild. From the [Arch job](https://github.com/Julesc013/disktest/actions/runs/52322560958/job/161863403480) I reproduced the hosted manifest digest `df446ae78da9bebbc52f0fed7dcd32148495b61feb28948706d9edc299f20243`. Substituting only Zstandard 1.5.7 for the recorded 1.6.0 reproduced the local manifest digest exactly.

## Supplemental review

I checked [measurement run 52322619815](https://github.com/Julesc013/disktest/actions/runs/52322619815) and [supplemental replay 52327134252](https://github.com/Julesc013/disktest/actions/runs/52327134252/job/161836447584). Their workflow commits `131c1a65604f2ca2e9b68fc997246997dadb33e7` and `f9552b9ae64fed45eb4211fe2566de3c6641ffda` both selected the reviewed `6eec4298` source. I matched all seven ZIP names, IDs, sizes and SHA-256 digests from GitHub metadata against the original upload logs. The archives totalled 56,072 bytes. The ascending numerical ID list in standard `sha256sum` format with filenames `<id>.zip` hashed to `618eeca90da1bf566bf2b86399fb50577ee2042186186896a0fbcc31e435db83`.

I decoded all 34 numbered replay frames. The JSON SHA-256 was `69b8c5ddf6bd207bdc249c5e217a749a6e8ba6d64da3e4ddcaf85d5d8f76151b`. I compared each of 72 transfer records and 29 measurement records with the original job logs, checked the checkout and runtime, recomputed totals and refused 16 altered evidence sets. The replay job opened the archived files and recomputed their checksums. My independent comparison used the published digests and job records.

SAS, PI2 and SAT exercised Read and Write at 512 and 4,096 bytes per block, one block below, at and one block above 64 MiB and 1 GiB. All 72 reports had distinct hashes and rejected changed grades. I counted 360 principal calls over 41,070,624,768 bytes, with 20,535,644,160 bytes written including samples. The job reconstructed all 24 reference configurations. They yield 22 distinct image hashes because both exact-size zero writes coincide across block sizes. I separately generated and hashed the expected contents for all 12 configurations around 64 MiB. Every one of the 36 corresponding image digests matched.

The 29 commands produced 298,600 stdout bytes, with summed elapsed time 1,465.285 s, 2,382.546 CPU seconds and maximum recorded child RSS 122,656 KiB. Whole-file trials separately totalled 650.431 elapsed seconds and 358.131 CPU seconds with peak process RSS 117,936 KiB. Both launch routes recorded 140 passes and eight refusals each. Supervised and unsupervised cohorts each excluded all 74 duplicate claims. The 73 concurrent terminal pairs yielded 70 reports with three deliberate destination failures. All 18 stopped issuers retained verifiable checkpoints, including 12 with pending work. Six simulated overnight outcomes covered 12, 24 and 64 hours. The independent replay checked one start and a 204-byte checkpoint per run.
