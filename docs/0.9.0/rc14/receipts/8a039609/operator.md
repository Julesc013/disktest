# DiskTest 0.9 RC17 independent operator and evidence decision

Independent reviewer `/root/operator_review` accepted G1, G5 and G8 on [8a039609](https://github.com/Julesc013/disktest/commit/8a0396090a5426e46d76c689e07a4929e44c2410). The clean checkout supplied 3,753 tracked inputs with fingerprint `e851586336d8cebd79cc990fb5f44d42c48c222fe860b6900a1c73dfb9f9ac55`. All 78 runtime hashes matched [183fe5fe](https://github.com/Julesc013/disktest/commit/183fe5fe2a9e2c31303ab30e5970eb7b2167bfe7). The runtime digest remained `28e6b9496ee45268d4a021252ef6c1ba16849b60a5a7e1142c066d59aa43cadc`. The complete delta comprised five added RC16 publication records and two deadline test scripts. All 39 files in the prior review manifest verified.

**G1 passed.** All 16 newly generated operator reports matched their journals. Both batches rejected an invented completion with a recomputed digest. Previous controls against the same runtime included 31 CLI invocations, refusal of edited reports and evidence, independent replay and successful support ZIP collection after both an early open refusal and a later layout refusal. Each successful retry retained matching journal, log, report and diagnostic identities.

**G5 passed.** In each fresh trial Ctrl-C followed by Skip stopped one of eight sessions at the first 1,073,741,824-byte zero request. A marker before that boundary was gone and a later marker remained. The incomplete result retained its sample and health basis. The earlier 42 focused methods and 21 operator reports covered refresh, active and ambiguous selection, 30 unavailable rows, navigation, fresh approval, interruption, fault classification and recovery. Skipped Read retained 67,108,864 read bytes and a 512-byte destructive sample. Interrupted Verify retained 67,108,864 pattern bytes and no grade.

**G8 passed.** The two new terminal batches each shared one simulated Linux station, one adapter, one record root and one lease directory. Both reached eight overlapping principal requests before the barrier released. The healthy batch took 26.659 seconds and the changed-counter batch 31.531 seconds. Thirteen complete passes and two incomplete sample-based passes were verified across both batches. The remaining drive received no grade for media-error growth and exited 3. The three changed observation methods passed 47 synthetic deadline cases in 3.878 test seconds and 7.366 wall seconds. Exact eight-second and later observations were refused.

## Reproduction

```bash
git diff --name-status 183fe5fe2a9e2c31303ab30e5970eb7b2167bfe7 8a0396090a5426e46d76c689e07a4929e44c2410
git diff --exit-code 183fe5fe2a9e2c31303ab30e5970eb7b2167bfe7 HEAD -- run.py source
python3 -B tools/release_readiness.py --fingerprint
python3 -B -m unittest -v tests.engine.test_retired_group.ObservationDeadline tests.engine.test_closing_inventory.ClosingInventory.test_departure_during_final_mount_read_discards_even_matching_walks
```

The private reproduction script also runs `changed.py 8` and `stock8.py 8` on CPython 3.12.16. These terminal trials use real direct I/O against disposable files. Simulated hardware, firmware, process inventory and cgroup guards do not qualify physical compatibility, installation or production use. The times describe the measured test host.
