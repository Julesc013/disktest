# RC10 publication and public verification

[DiskTest 0.9.0 RC10](https://github.com/Julesc013/disktest/releases/tag/v0.9.0-rc.10) was published on 14 December 2026 at 17:58:49 AEDT from `4b18af7caac9975563cf6ab84566b8ef85ec42b9`. The release is a controlled workshop prerelease. Version 0.8.5 remains the stable release.

All 23 [sealed verification jobs](https://github.com/Julesc013/disktest/actions/runs/49224612411) and all 25 [candidate jobs](https://github.com/Julesc013/disktest/actions/runs/49227275093) passed. The sealed local suite also ran 2,726 methods with zero skips using the private fio build described in the [work log](../../../../WORK_0.9.0.md).

The [publication record](candidate-publication.json) and [independent verification record](postpublication-verification.json) preserve the structured reports parsed from the timestamped [publisher](https://github.com/Julesc013/disktest/actions/runs/49227275093/job/151454590982) and [public verifier](https://github.com/Julesc013/disktest/actions/runs/49227275093/job/151455877019) logs. All seven public sizes and SHA-256 values agree. The four local payloads also matched. Only the source encoder version differed in the local delivery manifest. Substituting the hosted Zstandard 1.6.0 version string for local 1.5.7 in memory reproduced the exact published manifest digest.

Use the [workshop procedure](../../../../WORKSHOP_PROCEDURE.md) for W8. Actual hardware, overnight durability, operator evaluation and stable acceptance remain open. The seal applies to the released commit. This later evidence commit changes the tracked inputs.
