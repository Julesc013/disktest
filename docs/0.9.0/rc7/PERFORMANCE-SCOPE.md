# RC7 performance scope — mandatory Debug

The 10 December owner-directed change makes one private raw Debug journal mandatory for each meaningful invocation. RC4 with `--no-log` retained no raw file, whereas RC7 with the same flag still retains the complete journal. A file-free baseline therefore does not measure the same operation.

The original local 10-pair measurement against immutable RC4, with the historical wall/RSS limits applied, **failed**. It used runtime tree `199c95601171604badac614f59cba499027dc765befc956c5d9bba793f7faed9`. The retained original receipt SHA-256 is `5a64a9ed7641a3e4781bfec2263eb40bf92de9400487c49292bc33cfdb060682`. Its software-only wall medians were:

| Case | RC4 no recording | RC7 mandatory Debug | Increase |
| --- | --- | --- | --- |
| hdd-default | 0.473 s | 1.078 s | 127.9% |
| ssd-default | 0.464 s | 1.043 s | 124.7% |
| restricted-oem | 0.335 s | 0.612 s | 82.9% |
| encrypted-read | 0.407 s | 0.762 s | 87.3% |
| plan-only-startup | 0.357 s | 0.515 s | 44.2% |

This is real additional software cost, not a physical-drive throughput measurement. Retain it as a separate observation. RC7's recorded-work comparison uses RC4's explicit Debug activity-file path (including its legacy recovery companion) and RC7's required private Debug path with the human file off. Both produce a complete raw journal; the measurement verifies its ordered close boundary and records its size and digest. The existing 10-repeat, alternating-order, wall (+15% and +25 ms) and RSS (+10% and +8 MiB) limits remain unchanged. The results of this corrected comparison must still pass the actual gate before publication. The default two-file operator workload is intentionally additional work and is not represented by this single-raw-journal comparison.

The corrected local 10-pair run **passed** all five cases, with complete ordered journal witnesses and zero gate failures. Receipt SHA-256: `d16bebe121803c607739d649f238543d6e6ab5f95d3656e2b8d4af88208bb9d3`.

| Case | RC4 raw Debug | RC7 private Debug | Increase |
| --- | --- | --- | --- |
| hdd-default | 0.981 s | 0.983 s | 0.2% |
| ssd-default | 1.062 s | 1.076 s | 1.3% |
| restricted-oem | 0.571 s | 0.650 s | 13.7% |
| encrypted-read | 0.712 s | 0.808 s | 13.5% |
| plan-only-startup | 0.458 s | 0.511 s | 11.5% |

The subsequent exact directory-race-fixed runtime (tree `ffdc774a43df04be4bac6402dd6074a8f5f9edf084d4a78ad93e90ef4fac7a5a`) passed four of five original paired cases but failed the restricted-OEM wall-time limit on the local shared host: 0.651 s → 0.872 s. This failed measurement is retained, not discarded or reported as passed. Receipt SHA-256: `60d1a0901de303f9556a1d3949c798f0e2e28bed7d870f611135fd4bd17f7a4d`. No physical throughput or storage-safety conclusion follows from this synthetic wall-time measurement.
