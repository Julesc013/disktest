# Published RC5: retained independent verification

The [RC5 release](https://github.com/Julesc013/disktest/releases/tag/v0.9.0-rc.5)
was published on 8 December 2026 at 02:51:58 UTC (13:51:58 AEDT), from
commit `f97f8f31b9fe8701a4ca7dd659e0a1bc809f5961`, Git tree
`481abdae52851f4c2561d5922bb4d9ed596aa490`.

The [candidate workflow](https://github.com/Julesc013/disktest/actions/runs/47973033301)
passed. The separate
[public-download verification](https://github.com/Julesc013/disktest/actions/runs/47974290764)
also passed. Its exact original receipt was acquired from GitHub Actions
artifact `16130345176` on 9 December 2026, before the artifact's seven-day
retention period expired, and is retained here without rewriting its bytes.

## Evidence and scope

| Item | Retained fact |
| --- | --- |
| Original receipt | [postpublication-verification.json](postpublication-verification.json), 5,169 bytes, SHA-256 `5aa05e002397dd1d72b5b584f433ecbdc16d84b886ac480e46d8f0bab8979dcd` |
| Acquisition source | [provenance.json](provenance.json); original artifact ZIP 1,746 bytes, SHA-256 `f49c71e81eab9c88e2cccdabec1178658779d38659f012a294b5ee033682ba75`, matched against the workflow's uploaded-artifact digest |
| Public assets | All seven downloaded, with exact expected set, sizes, API SHA-256 digests and checksum-file agreement |
| Source and build | Exact release commit/tree, independent rebuild and validation, passing G1–G9 readiness and 82 closed software screen contracts |
| Safe delivered routes | Extracted source and pyz version/synthetic-plan commands; ordinary disposable virtual environment, offline downloaded-wheel installation and installed version command |
| Publication routing | Prerelease, non-draft, GitHub `immutable=false`; latest stable remained `v0.8.5`, main remained `bb5dda89f516231fb27edff3dd56f7c3e63a52c2`, companion assets unchanged |
| External qualification | Physical and operator qualification both explicitly false |

This closes RC5's postpublication G10 evidence. Acquisition on 9 December is
not a new software or hardware execution, and the receipt cannot qualify
modified RC6 source. [Current qualification](../../../QUALIFICATION-STATUS.md)
and the [RC6 status](../../../rc6/STATUS.md) record subsequent work.
