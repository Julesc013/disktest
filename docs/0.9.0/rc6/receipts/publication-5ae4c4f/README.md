# RC6 publication and public-download verification

[RC6 was published](https://github.com/Julesc013/disktest/releases/tag/v0.9.0-rc.6)
on 9 December 2026 at **13:05:25 AEDT** (02:05:25 UTC). The release is a
prerelease, with seven assets and GitHub release immutability disabled.
Candidate [workflow 48208916638](https://github.com/Julesc013/disktest/actions/runs/48208916638)
completed both publication and independent public-download verification.

| Identity | Verified value |
|---|---|
| Candidate commit | `5ae4c4f2290a333af066dacf7b028a1c1580580e` |
| Source tree | `11c54998756e119842b3620babc2deea04e359dc` |
| Runtime SHA256 | `16fab379c2f8c8ec949cfee877e8ce1cef3ef01eac265fd3779544b0c4303028` |
| Reviewed input fingerprint | `b75d588d48869563dc3c57978fd09edb1ca7f730ef81c6e112a6d23bb50b6a30` |
| Release ID | `474580730` |

## Original retained records

- [Publication JSON](candidate-publication.json) and its [original artifact ZIP](candidate-publication.zip): source-bound publication, G1–G9 readiness and all seven published asset identities.
- [Public-download verification JSON](postpublication-verification.json) and its [original artifact ZIP](candidate-public-verification.zip): fresh anonymous downloads, exact rebuild and validation, 82 closed screen contracts, and eight safe delivered-entry checks.
- [Provenance](provenance.json): original artifact IDs, API SHA256 values, byte lengths, original member digests, source checks and observed successful job conclusions.

The original ZIP and JSON bytes were retained unchanged. Their sizes, API
digests, ZIP CRCs and member identities were independently checked. Both
receipts agree on the exact seven asset names, content hashes and lengths;
readiness binds the recorded source fingerprint and register hash.

The eight successful smoke commands cover extracted-source version and
synthetic plan, portable pyz version and synthetic plan, creation of an
ordinary disposable virtual environment, offline wheel installation, and
installed-wheel version and synthetic plan. Every command exited zero.

The original public-download JSON SHA256 is
`2169377d59b797ecb3fc71c7f57121a085d883fafed5bccc87889410234d74f8`.
The permanent public [VALIDATION.json](https://github.com/Julesc013/disktest/releases/download/v0.9.0-rc.6/VALIDATION.json)
has SHA256
`ef943d47f574edd2b11377d64f8557a65d0e0c4f8a3feaf186b60885e3b4a838`.

## Preserved releases and scope

The verification retained RC5's original tag, commit, release identity and
seven asset identities. The latest stable remained `v0.8.5`, with main's code
unchanged during this verification. A later homepage-only README update is a
separate action; this original snapshot retains its recorded time.

This closes the candidate publication/public-download evidence, R5-G10.
It establishes software delivery and safe synthetic use, without physical
drive/controller/cache/firmware, unassisted operator, company or stable
acceptance. No physical target was exercised and G11 remains separate.
