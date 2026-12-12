# RC10 software review and workshop preparation

The [reviewed work revision](https://github.com/Julesc013/disktest/commit/02e4551a707731ff89022ba8f8178465b7fb2b21) has runtime tree SHA-256 `3988ba2889f93c0f52aa0c82ad8a535443694b390cfbbbb5130ddf66bcd29347`. This engineering record describes software observations through that revision. Use the [current integration checkpoint](../../WORK_0.9.0.md) for the exact merged commit and its release disposition.

## What changed for the operator

- An eligible transient read fault can settle after renewed evidence. A verified selective SCSI diagnostic query now counts toward that proof. Original incident history remains visible. A persistent generic I/O error leaves a gap. A connection symptom or an actual media finding still follows its own route.
- A zero exit code, a partial read, or a later successful sample cannot establish a disputed range. DiskTest checks the submitted operation, endpoint, extent and reported effects. A conflicting report stays uncredited.
- The [README](../../../README.md) starts with a simulated session. The guided installer prints commands for the selected prefix and interpreter. Use the standalone archive for a single movable file or move a portable managed folder as a unit. Previous maintenance records bind their original location.
- An empty or repeated historical job selector is rejected before preferences or target selection. History supplies context for a new review. It cannot authorize another write.

## What reproduced

| Starting observation | Correction and independent controls |
| --- | --- |
| [Eleven transfer failures](https://github.com/Julesc013/disktest/commit/14682676c25f55732358653c3fef0590786c8395), including malformed confirmations that could reach PASS | Distinguish a credible short transfer from absent or impossible statistics. Check dispatch and final coverage separately. |
| [Four false SCSI holds and five inconsistent fio passes](https://github.com/Julesc013/disktest/commit/45ec42d42bfbbfb2c55fe6c62ea1e21332ede925) | Match read-only SMART requests, then validate two fresh observations, three stability reads and coverage. Vary file, direction, offset, terminal job and multiple diagnostic lines. |
| A prior one-sector test reported the first byte outside the range | Keep the successful fixture inside the actual request. Maintain a deliberately out-of-range rejection. |
| [Sixteen passes among 27 contradictory reports](https://github.com/Julesc013/disktest/commit/bcc5ec278bf124e0e5db00c6354431fdd78f222f) | Vary range, missing and impossible counters, unexpected writes or trims and dropped I/O at error, short and success boundaries. All 27 now withhold read credit without fabricating media failure. |
| [Six incompatible verification options](https://github.com/Julesc013/disktest/commit/30b4ec570ff7fe80e6c5d47c12fe1f5d57145d8d) | Compare declared verification mode, pattern, readback and fsync options with the owned request. Exercise matching sample, compare and ordinary read controls. |
| [Six invalid dd summaries](https://github.com/Julesc013/disktest/commit/4aa93d29ad8d4b8e3f43cbe94a239dc7e093d5d9) | Reject counter regression, a number spliced across stdout and stderr, wrong-channel statistics and misleading text. Duplicate progress and a genuine final summary remain valid. |
| [Four ambiguous job inputs and a misleading verification label](https://github.com/Julesc013/disktest/commit/83e86236bc8bc658202bc51f6757ae561a46ba83) | Route helpers from the canonical request. Preserve valid literal paths. Show both the launcher and runtime tree hashes. |

These are deliberately adversarial software controls. Their counts describe the test inputs and do not estimate hardware failure rates.

## Historical workshop evidence

The [aggregate replay record](receipts/field-replay-20261213.json) contains only grouped counts and geometry. The saved derivative for [issue 12](https://github.com/Julesc013/disktest/issues/12) has eleven checksum-verified members plus its checksum list. Its index describes 170 original files. The original ZIP was unavailable for an independent byte check. The observations and expected projections were read as data. No archived executable or command was run.

Of 750 observations, 551 were indirect and 13 lacked required values or usable capacity. Deduplication within each group removed another 108. This left 78 observations across 66 groups for independent policy evaluation. No fields were borrowed between sightings. The 91 groups retained their earlier routes, with 39 HDD, 24 SSD, three inventory-only and 25 insufficient for classification. The three restricted records changed their required step name from `inventory` to `baseline` while retaining the diagnostic restriction. Each of the 78 complete observations was also rechecked under preservation and with a synthetic 528-byte format.

The [14-shape test](../../../tests/test_rc10_field_extent.py) crosses the recorded protocol, media and sector sizes with four synthetic faults. Twelve supported shapes complete the read after a transient EIO or a credible short count, withhold completion for repeated faults and hold for a connection fault. In preservation mode the full generic procedure remains incomplete even when the read succeeds. All eight 520/528-byte combinations stop before surface reads. An initial exploratory 4Kn case correctly held because its synthetic capacity ended on a 512-byte boundary. The retained controls use an aligned capacity for each geometry.

A separate same-hour SCSI example advanced from six to seven ordered entries with an unchanged newest result. The fresh insertion was recognized. An unchanged history and a reversed transition gave no fresh credit. The RC9 private audit index covered nine sessions and 538 terminated command records. All 1,076 recorded stream checks had EOF, size and hash agreement. The index included 54 nonzero SMART commands, one nonzero consumer check and one nonzero dd command. These are historical statuses, not 56 drive failures. The original command streams were not rehashed from this index.

## Worker custody and installation

[Supervised file tests](../../../tests/test_rc10_disposable_faults.py) use unnamed temporary files. They cover a real EOF, injected EIO after pread, a lost receipt after a partial write and an error before fsync. Checks include reaping, neighbouring bytes and independent reproof. Twelve additional GNU dd checks used disposable files of 512, 4,096, 4,194,816 and 8,392,704 bytes with exact reads, genuine EOF shorts and full-file verification after zeroing. These checks cannot measure drive cache durability or remapping.

[Concurrent CLI tests](../../../tests/test_rc10_state.py) start eight processes together, including three with identical order and simulated serial. The pre-existing activity file remains untouched. Each new recording has a distinct companion and private journal. Jobs close without outstanding work or reusable authority. An information-only stop creates no fictitious qualification job.

On [integrated 1df012c](https://github.com/Julesc013/disktest/commit/1df012cdb86d5735dbaf040f9eaa1e8f6555ca33), local verification ran 2,503 methods with 14 fio skips and zero failures, 51 CLI cases, 145 ordinary-account lifecycle checks, 35 source and 3,420 extracted checks. Two builds matched byte for byte. This preceded the final parser changes. The 126,570,205-byte ZIP from 7404865 became 4,998,454 bytes. The portable application went from 1,725,556 to 469,503 bytes. Historical galleries and nested compressed receipts remain in Git. The installer, verification tools, user guides and anonymized fixtures remain in the ZIP.

## Maintenance decisions and remaining risk

The review covered the 63 Python package files, launcher and installer using syntax-tree, ownership and call-site checks. Across those 65 files from 7404865 to 02e4551, source went from 1,808,847 to 1,808,412 bytes and from 30,857 to 30,905 lines. Two unused operator description functions were removed. The main invocation function fell from 704 to 575 lines and the incident validator from 275 to 249. The command runner still contains an 860-line supervision function. Preserve worker settlement as one coordinated responsibility until a narrower extraction can be tested. See the [architecture guide](../../ARCHITECTURE.md) for extension points.

The [performance policy](../../PERFORMANCE.md) retains the earlier 15% plus 25 ms comparison for startup and restricted routes. The three complete synthetic workflows retain those observations and use 15% plus 250 ms for a blocking slowdown. The larger absolute limit is an engineering choice for this candidate. Earlier failed runs remain failed. Memory checks and interrupt handling stay separate.

Release work still requires exact merged-source verification, independent G1–G9 review, sealing and the guarded candidate workflow. Hardware testing follows candidate publication. Kernel device-mapper fault injection was unavailable here. Before stable, test approved real media, controller and path isolation, power loss, concurrent overnight runs and unaided operator use. No new tolerance for adverse media growth has been assumed. The [license decision](https://github.com/Julesc013/disktest/issues/6) remains with the maintainer.
