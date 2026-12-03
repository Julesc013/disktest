# DiskTest 0.8.3

## Workshop/Lab software hardening

DiskTest 0.8.3 completes the startup/settings redesign and adds stronger runtime,
validation and publication boundaries. The ordinary HDD/SSD procedure remains:
an HDD receives one full zero write with persistence evidence; an eligible SSD
receives verified samples and a full logical read. Target review, deliberate
Start approval, preservation rules and default-off optional controls remain in
place. The deployed runtime is still one Python file.

This document records the implemented candidate and its local evidence. Final
CI, merge and publication results are recorded by the release workflow and its
exact-commit `VALIDATION.json` attachment when the release gate succeeds.

## What changed

- **Settings and startup:** clear coverage, run-control and output groups;
  numbered settings with bold values; `0`/Enter/back returns one level. Unchanged
  settings no longer repeat the full plan. Timing fields have an individual
  submenu, and SSD read-performance settings open directly to engine/depth.
  Narrow plans keep required markers attached to their titles. HDD and restricted
  menus omit the inapplicable SSD discard control while retaining stable IDs.
- **Consistent edits:** shared typed definitions serve CLI arguments, permitted
  preferences and interactive fields. Invalid combinations are rejected before
  changing the active configuration, including effective per-step read settings.
  Back cancels a field locally. Material changes invalidate the reviewed
  approval; presentation-only changes preserve the same confirmed procedure.
- **Runtime structure:** bounded command-output capture, immutable command
  provenance and an evidence ledger have separate responsibilities. Provenance
  records exact arguments, executable identity, observed/unknown version state,
  timing and synthetic origin. Changed executables cannot inherit earlier
  capability observations. Finding evidence is copied independently, and exact
  coverage categories remain distinct, including optional SSD deallocation.
- **Evidence parsing:** an explicit 128-container nesting limit applies before
  JSON decoding, including incomplete fio frames. This closes the Python 3.15
  compatibility failure and prevents invalid final evidence from reusing an
  earlier progress snapshot. Quoted delimiters and supported byte encodings
  retain their normal meaning.
- **Host readiness:** `--doctor-json` emits a structured host/utility inventory
  without selecting or opening a target. `--doctor` presents the same
  observations for an operator.
- **Geometry and maintenance:** a 512-logical/8192-physical SATA scenario is
  separate from 8192-logical NVMe. Architecture, settings, workshop, qualification
  and contribution documentation explain current behavior and remaining limits.

See the [terminal gallery](https://github.com/Julesc013/disktest/blob/v0.8.3/docs/TERMINAL_GALLERY.md), [settings guide](https://github.com/Julesc013/disktest/blob/v0.8.3/docs/SETTINGS_AND_POLICY.md)
and [architecture guide](https://github.com/Julesc013/disktest/blob/v0.8.3/docs/ARCHITECTURE.md).

## Executed candidate evidence

| Evidence | Recorded scope |
| --- | --- |
| Synthetic CLI matrix | All **38 scenarios**, including success, restriction, incomplete evidence, media/path faults, cancellation and identity changes |
| Terminal review | **39 actual sessions, 75 PNGs and 217 prompt interactions**, covering HDD/SSD startup, settings/submenus, work orders, help/commands, exceptions, logging and conclusions |
| Capture integrity | **584 checks** bind executable/generator bytes, transcripts, frame offsets, viewport text, PNGs and the gallery |
| Qualification map | **19 physical cases / 190 checklist items** mapped to **54 distinct supporting regression methods**; every physical check remains `not_run` |

The terminal matrix includes 40/80/120/160-column views, representative heights,
plain/no-color/dumb output and resizing. All retained layouts were visually
reviewed. At 80 columns by 50 rows, startup through the first Start prompt uses
66 lines for current HDD and 70 for SSD; authentic 0.8.1 HDD uses 94. Each has six
prompts. The comparison is actual captured output, with the historical source
labelled separately in the [capture manifest](https://github.com/Julesc013/disktest/blob/v0.8.3/docs/images/startup-manifest.json).

The [software profile](https://github.com/Julesc013/disktest/blob/v0.8.3/docs/PERFORMANCE.md) compares five synthetic paths with 0.8.2
using fresh processes, recorded source hashes and per-child resource accounting.
It measures software overhead; no drive-throughput improvement is claimed.

## Exact-source release gate

The final regression total is taken from executed receipts. Per-method outcomes
include subtests, failures, skips and expected failures; release assembly requires
every current method to pass. Receipts bind the runtime, complete test/tool
trees, fixtures, example configuration and physical checklist template. The
gate checks Python 3.8/3.12/3.15 evidence, all synthetic CLI output, native
disposable-file checks, the qualification map, the software profile and the
extracted package. It independently rebuilds the ZIP for the exact commit.

Publication stages a draft against that validated `main` commit, uploads and
verifies each asset, and publishes only the complete verified draft. A retry may
add missing assets to a matching draft. It cannot replace an asset, move a tag,
silently accept different notes or overwrite an existing release. Published
matching assets are verified and preserved. See the
[publisher](https://github.com/Julesc013/disktest/blob/v0.8.3/tools/publish_release.py) and [implementation record](https://github.com/Julesc013/disktest/blob/v0.8.3/docs/WORK_0.8.3.md).

Release access is checked through a server-authorized capability probe rather
than inferred from user-style repository role metadata. The probe
generates notes without saving them; it does not create a tag, release or asset.
GitHub HTTP authorization denials remain errors. A separate trusted-`dev`
preflight exercises this actual token path before
publication.

## Qualification boundary and remaining work

This is a supervised workshop candidate. Physical bench qualification and company
acceptance remain pending. Simulations and native regular files do not measure
actual controller/firmware behavior, cache durability, PI paths, encryption state,
cross-host ownership or intended-system acceptance. The
[qualification guide](https://github.com/Julesc013/disktest/blob/v0.8.3/docs/QUALIFICATION_0.8.3.md) gives the first workshop sequence and
the observations still required. Unsupported native effects remain unavailable;
no certification or sanitization claim is made. The owner still decides the
project license and company acceptance criteria.

## Distribution and recovered history

The intended release identity is `v0.8.3` from `main`, with
`DiskTest-0.8.3-python.zip` labelled **DiskTest 0.8.3 (python)**, plus `SHA256SUMS`
and `VALIDATION.json`. The release receipt establishes the actual published
commit and delivered hashes.

[Nine authentic historical runtime originals](https://github.com/Julesc013/disktest/blob/v0.8.3/docs/HISTORY.md) have been recovered
and can be packaged with exact provenance as superseded source archives. These
are newly assembled archives, not recovered original distribution ZIPs. Original
0.6.0 and 0.7.0 sources remain unavailable; later code is not relabelled to fill
those gaps. Historical publication is separately verified and preserves the
current latest release. Matching interrupted drafts can resume by uploading only
missing assets; previously uploaded bytes and immutable tags are preserved.

The [maintenance and qualification roadmap](https://github.com/Julesc013/disktest/blob/v0.8.3/docs/ROADMAP.md)
records the prioritized remaining work and the evidence needed to close it.
