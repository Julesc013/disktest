# Package, compatibility and operator guide review

Independent reviewer `/root/delivery_review` passed G6, G7 and G9 for [8a039609](https://github.com/Julesc013/disktest/commit/8a0396090a5426e46d76c689e07a4929e44c2410). The [original local record](delivery-local.json) precedes the hosted decision. It names the matrix as pending. The final [G7 decision](G7-hosted.json) includes the [hosted results](verification.json).

**G6 passed.** Two builds took 5.354 and 6.861 seconds and reproduced the four formats, manifest and checksums. The private ZIP contained 1,407 members and 6,733,710 bytes. The RC16 manager trial took 41.316 seconds at 57,660 KiB peak child RSS. It covered cancellation, APPLY, rollback, reinstallation, unchanged repeat, doctor, two verified Read reports, two altered reports, wrong digest, altered source, uninstall and preservation of unrelated files. Thirteen incorrect acquisition inputs, six internally inconsistent packages and all four changed formats were refused.

The [previous review input](https://github.com/Julesc013/disktest/commit/183fe5fe2a9e2c31303ab30e5970eb7b2167bfe7) used the same 78 runtime files, installation code, launcher, active guides and gallery drivers. Supporting tests on that input cover first installation, RC15 and RC16 interactive upgrades, portable relocation, shell profiles and local edit preservation. The implementation team separately repeated both local upgrades with the explicit `upgrade` action instead of `setup`. The first attempt incorrectly expected an interactive APPLY prompt. It returned a preview with the original version still active. The corrected rehearsal used `--apply`, completed both upgrades and rollback checks, rejected changed archives and verified five fictional reports across two upgrades and one new installation in 64.408 seconds.

**G7 passed.** The reviewer checked all 38 artifact ZIPs on [the application run](https://github.com/Julesc013/disktest/actions/runs/52469771836), totalling 2,684,732 bytes and 50 members. Nine CPython versions ran identical 1,346-method inventories, with zero skips, errors or failures. The 143,332-byte list with LF endings hashes to `8107620a33907d0b1ca631a793cdc350ca133ae1ed487a1e71ba332cfe3eb626`. CPython 3.16.0a2 is experimental. The reviewer reconstructed the 2,157,352-byte matrix and replayed 207 distinct journals with the rebuilt PYZ in 68.643 seconds at 41,160 KiB peak child RSS. The result included 63 command-line and 144 Linux reports. All 207 altered reports and 54 invalid invocations were refused. The additional controls rejected nine incomplete suites, twelve changed Linux records, six changed guest records, fourteen corrupt matrix summaries, twelve terminal alterations and twenty-one delivery mutations.

Twelve Linux environments exercised userspace compatibility. The UBI 8, 9 and 10 repositories used here lacked fio and e2fsprogs. SystemRescue used an extracted ISO userspace. The interpreter matrix independently ran the three ext4 tests absent on the local execution host. These checks cannot establish device or native tool support for every distribution.

**G9 passed.** Twelve guide, linkage, history and installer methods passed in 3.248 seconds. The reviewer checked 1,645 paths in 67 documents and repeated the arrow-then-SDA and thirty-unavailable-drive trials. The earlier eight terminal captures at 40–160 columns and 24–80 rows used the same interface. The separate [measurements](screen.json) compare refresh history in the actual picker.

## Reproduction from the reviewed application

```bash
python3 -B -m unittest -v tests.engine.test_{closing_inventory,retired_group,operator_guides,delivery_links,candidate_history,lineage,installer_closure}
python3 -IB tests/engine/measure_published.py
python3 -B -m tests.engine.measure_install
```

See the [workflow](https://github.com/Julesc013/disktest/blob/8a0396090a5426e46d76c689e07a4929e44c2410/.github/workflows/workshop.yml) for the exact hosting matrix, packages and staged evidence. Individual test groups and independent reruns overlap. The public download checks belong to the sealed release.

The packaging check on the first proposed seal found three relative guide links to intentionally excluded Linux guest tools. Those links and the workflow link here now use permanent URLs at the reviewed commit. The guest tools remain outside the distributed application.
