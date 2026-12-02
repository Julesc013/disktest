# DiskTest 0.8.2

## Purpose

This release restores the complete working project to GitHub and addresses the readability of the opening workflow: selected drive, procedure, work-order checks, and optional settings. The normal procedure and its approval boundaries remain in place.

## Interface changes

- Settings have distinct, unnumbered group headings and numbered editable controls.
- **`0 — Return to plan`** is separate from the settings and is selected by Enter.
- The procedure and work-order review use compact summaries and clearer emphasis.
- Status words remain visible without color, and text wraps for narrower terminals.
- Start still defaults to **no**. Returning from settings does not authorize execution.

The default coverage remains one full persisted HDD zero write or one full SSD logical read, with applicable short self-test, bounded sample and temporary-metadata checks, cleanup, and final evidence. SSD qualification still changes data through the applicable sample/metadata stages. Extended self-tests, full HDD comparison, final SSD discard, and temperature safeguards remain off by default.

## Recovery provenance

The starting GitHub `dev` revision was `11a9c73f6b4ba06ad4a1f0494e4e0e94b656e723`. It held four files for the recovered historical 0.8.1 runtime; `main` was still the initial repository commit. No GitHub release existed at recovery.

The recovered complete 0.8.1 archive supplied the development sources, tests, and documentation used as the baseline:

| Item | Verified value |
|---|---|
| Archive | `disktest-0.8.1-complete.zip` |
| Archive bytes | `9,547,588` |
| Archive SHA-256 | `25362469984d968e24b2e5da4cde19f07107581a89338fd8bd53a5f82b8e1c29` |
| Runtime bytes | `611,066` |
| Runtime SHA-256 | `aeba785c263c1794852ba15364172eb72f49b3cb8e78498e96fdc7a18e0a20b1` |

The recovered runtime bytes match that GitHub `dev` baseline. The earlier chat's claim that a complete 0.8.2 package had been produced is not treated as recovered source or fresh validation. Changes in this release are made and validated against the source actually available.

Public recovery excludes private workshop/customer identifiers and internal source records. Historical validation receipts, where retained, describe their original revision; they are not results for 0.8.2.

## Validation boundary

The release is a **supervised bench candidate**. Software regressions, simulated scenarios, terminal captures, and package checks establish only their stated scopes. They do not qualify physical media, prove compatibility across controllers/firmware, certify sanitization, or complete an organization's intended-system acceptance process.

The published release and its validation receipts identify the exact source revision and executed checks. Hardware qualification remains governed by [the physical qualification guide](https://github.com/Julesc013/disktest/blob/v0.8.2/docs/PHYSICAL_QUALIFICATION.md).

### Local verification, 2 December 2026

| Check | Result |
|---|---|
| Python 3.12.16 regression suite | 1,185 methods: 1,183 passed, 2 skipped because native fio was unavailable; no failures or errors |
| Built-in synthetic CLI scenarios | 37 of 37 passed |
| Source and preview verification | 39 checks passed, including eight synthetic CLI probes |
| Input integrity | Runtime, tests, fixtures and configuration unchanged during the suite |
| Actual startup captures | 80×24 and 40×24 PTYs; Enter returns from settings; Start declined; no workload |

Validated runtime SHA-256: `ddfe472aff07f8f86fbb8a470deee0bcfafea3be97a5fa2f3a574772132cb2c5`.

The release workflow separately installs native test utilities, runs Python 3.8 and 3.12, and verifies the extracted ZIP. Its `VALIDATION.json` release attachment retains those actual CI receipts, including any skips and native-backend limitations, without implying physical-drive qualification.

## Delivery

Development changes are committed on `dev`, reviewed and merged into `main`, and tagged `v0.8.2`. The release includes **DiskTest 0.8.2 (python)** as `DiskTest-0.8.2-python.zip`, together with `SHA256SUMS`, `VALIDATION.json` and an internal package manifest. The runtime is still the single standard-library file `disktest.py`.
