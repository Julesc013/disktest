# DiskTest history and recovered source archives

The repository preserves nine authentic historical runtime snapshots before 0.8.2. They are available for reproducible archival packaging through [build_historical.py](../tools/build_historical.py). These packages preserve the recovered source bytes; they are newly assembled archives, not claims to have recovered the original distribution ZIPs.

**Use 0.8.3 or a later supported release for current workshop work.** Older sources retain their original behavior and limitations and do not inherit current fixes, tests or hardware qualification. The 0.8.2 and later full project releases have their own source-bound validation records.

## Verified historical runtime inventory

The dates of the recovery commits identify when the source was archived into this repository. They do not establish the original publication dates. Version 0.1.0 retains its original `drivecheck.py` name; later snapshots use `disktest.py`.

| Version | Recovery commit | Runtime | Bytes | SHA-256 of original runtime |
| --- | --- | --- | ---: | --- |
| 0.1.0 | [5430f7779fb8](https://github.com/Julesc013/disktest/commit/5430f7779fb85c204098b95199b4fd3d63a2ffa9) | `drivecheck.py` | 141,990 | `d55017183bc53241c4debead2de9c95e39654b89e6cb4addeda403cd4e09464f` |
| 0.2.0 | [9ac995425d2e](https://github.com/Julesc013/disktest/commit/9ac995425d2ec489f8d8383c2720945df551990d) | `disktest.py` | 183,067 | `8025cab4ad0020900706ca4c85c74356771524226fed252ebd3742522bef2a09` |
| 0.3.0 | [6400595d8003](https://github.com/Julesc013/disktest/commit/6400595d8003d6e83cc4b0c3bbc2b37e6711fcee) | `disktest.py` | 222,484 | `4c9722f5562e74f1bf62e96d129d996b56665e9921ff57e79337dab2f315c6f5` |
| 0.4.0 | [4a33501c0713](https://github.com/Julesc013/disktest/commit/4a33501c0713096d91d4557197b0bdbf6c955fe4) | `disktest.py` | 224,291 | `636a9f84d38264f927932b13937c41bf2234fca551291795b3cecc5af2548b64` |
| 0.5.0 | [a2986229eecd](https://github.com/Julesc013/disktest/commit/a2986229eecd3a6c19fde354ffb053ce29000620) | `disktest.py` | 301,181 | `a05b018d34d18fefce67057d72e40c05d0c517da89afa3e37e5941e5ed35d491` |
| 0.5.1 | [f132e67d57cb](https://github.com/Julesc013/disktest/commit/f132e67d57cbbd9ff6913f87a8063f8516628209) | `disktest.py` | 332,993 | `b6cc61695fafdf16acfc78962e4461393821ed173c3eb9ba907d3fe865dfa42b` |
| 0.7.1 | [29649e46a292](https://github.com/Julesc013/disktest/commit/29649e46a2929c76d9c1ce6a618308a48ef87112) | `disktest.py` | 521,831 | `dc5823eafa37c5ab014f625c17700a34690d73da24f36926b0da8a14130fc8bc` |
| 0.8.0 | [95297c1868ba](https://github.com/Julesc013/disktest/commit/95297c1868bae10bfc463aad1611e424ab907792) | `disktest.py` | 601,053 | `0fc1db7266e203b033fc4e17a08674a8b9bfd87c26f47e5acf4b2cbf8c0161a2` |
| 0.8.1 | [11a9c73f6b4b](https://github.com/Julesc013/disktest/commit/11a9c73f6b4ba06ad4a1f0494e4e0e94b656e723) | `disktest.py` | 611,066 | `aeba785c263c1794852ba15364172eb72f49b3cb8e78498e96fdc7a18e0a20b1` |

Original 0.6.0 and 0.7.0 sources have not been recovered. They are excluded from the archive builder and must not be reconstructed by relabelling later code. Recover and verify the actual source bytes before adding either historical version.

## What an archive contains

Each `DiskTest-VERSION-python-archive.zip` contains exactly four entries under one versioned folder:

- The original runtime file, byte for byte, with its executable mode.
- A newly written `ARCHIVE_README.md` explaining provenance, superseded status and validation limits.
- A newly generated `PROVENANCE.json` binding version, original filename, recovery commit, Git blob, runtime length and SHA-256.
- An internal `SHA256SUMS` covering those three payload files.

The release also has `ARCHIVE_PROVENANCE.json`, which binds the newly assembled ZIP's exact length and SHA-256, and a release-level `SHA256SUMS` covering the ZIP and external provenance. The generated `ARCHIVE_NOTES.md` supplies the release description.

The builder does not execute old code. It reads only the allowlisted Git blob and never copies historical READMEs, raw logs, original private fixtures or old validation receipts. The reviewed runtime snapshots contain synthetic built-in demonstration identities; the scoped privacy review checked embedded identity literals, home paths, credentials, email/IP addresses and long hexadecimal identity candidates. This review does not turn arbitrary future files into approved archival content: a new version requires an explicit source/byte review and allowlist entry.

## Reproduce the archival packages

Use a full Git checkout containing the recovery commits:

```sh
python3 -B tools/build_historical.py --list-json
python3 -B tools/build_historical.py --all --output-dir dist/historical
```

To build one version:

```sh
python3 -B tools/build_historical.py --version 0.8.1 --output-dir dist/historical
```

Outputs are separated by version. ZIP entries are sorted and stored without compression, with timestamps derived from the immutable recovery commit in UTC. No current clock time, absolute local path, Python executable path or working-tree runtime is inserted into the package. An identical rebuild is permitted; an existing different output or a tracked-file destination is refused.

[Packaging tests](../tests/test_historical_packaging_083.py) verify exact runtime preservation, entry/mode/checksum integrity, deterministic rebuilding, rejection of stale hashes or wrong versions, missing-version exclusion, dirty-worktree independence, and refusal to overwrite unrelated artifacts. Packaging verification does not claim that historical code passes the current regression suite or is suitable for present deployment.

## Publication rules

The dedicated [historical archive workflow](https://github.com/Julesc013/disktest/blob/main/.github/workflows/historical.yml)
validates and publishes the pinned original runtimes independently of the current
DiskTest package. It runs for archive-maintenance changes on `main`, after a
successful current release, or by explicit dispatch. Publishing-tool maintenance
does not rebuild or move an already published current release tag.

DiskTest 0.8.3 was published from `ebf36771f56bbb8ded5d387d9e5df8e53230d8f3`.
Subsequent archive-tool maintenance preserves that release and its assets. It
handles GitHub's two representations of an unset asset label and refreshes
drafts by their numeric release IDs, using the same GraphQL lookup approach as
GitHub CLI when release listings lag behind draft creation. These changes affect
publication orchestration, not the recovered original runtime bytes.

Historical tags point at the exact recorded recovery commits, never at the current runtime with an old version label. Releases are clearly marked as superseded recovered source and are created without replacing the current latest release. Existing tags/releases/assets must be verified and preserved; a conflicting historical identity is an error, not permission to replace it.

The [publisher](../tools/publish_historical.py) defaults to a read-only preflight:

```sh
python3 -B tools/publish_historical.py \
  --repo Julesc013/disktest --directory dist/historical
```

It independently rebuilds all nine archives and checks every proposed local file before querying GitHub. It then verifies every historical tag and release before creating anything. Existing releases are skipped only when the tag resolves to the reviewed commit and all three release assets match the expected names, lengths and SHA-256 values. GitHub asset digests are used when available; otherwise the existing bytes are downloaded and hashed. Authentication, transport and server failures stop the operation; only an explicit HTTP 404 is treated as absence.

After the current release has been published and authorized archival publication is ready, the explicit write mode is:

```sh
python3 -B tools/publish_historical.py \
  --repo Julesc013/disktest --directory dist/historical \
  --publish --report-json evidence/historical-publication.json
```

Each creation uses the exact recovery commit and `--latest=false`. The publisher creates a draft, verifies each uploaded asset and publishes only the complete verified set. A matching interrupted draft resumes by adding only missing assets. The current latest release and local bytes are checked before each write, and the resulting tag and assets are verified afterwards. The publisher never deletes a release, moves a tag or overwrites an asset. A failure stops later creations and preserves existing evidence for a safe rerun. [Mocked publication tests](../tests/test_historical_publishing_083.py) exercise complete preflight, immutable skips, partial drafts, interrupted creation/upload/publication, mismatches, missing digests, annotated tags, explicit HTTP errors and changes during publication without contacting GitHub.

The [recovery record](RECOVERY.md) explains the 0.8.1-to-0.8.2 continuation. Current release notes and permanent validation assets, rather than these archives, establish the evidence for a current build.
