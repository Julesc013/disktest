# DiskTest 0.8.3

## Workshop software hardening

This release develops the verified 0.8.2 baseline into a more maintainable and
auditable Workshop/Lab candidate. The ordinary HDD/SSD procedure, target approval,
default-off optional controls and preservation rules remain in place.

### Interface and runtime

- Shared typed setting definitions support CLI, preferences and interactive edits.
- Timing and read-performance controls have individual editable submenus.
- `0`/Enter returns from editors; unchanged settings no longer repeat the full plan.
- A material setting change invalidates the reviewed execution approval.
- Command supervision has a separate bounded output-capture component.
- Immutable command provenance records exact arguments, observed executable
  identity, observed/unknown version state, timing and synthetic origin.
- A changed executable cannot inherit its earlier capability observation.
- An evidence ledger separates findings, exact coverage and final assessment from
  command execution. It retains independent copies of finding evidence.
- `--doctor-json` emits a structured host and utility inventory without selecting
  or opening a target. `--doctor` renders the same observations for an operator.

### Validation and delivery

Per-method regression receipts distinguish successful, failed, skipped and
expected-failure outcomes, including subtests. Receipt bindings include the
runtime, tests, fixtures, validation tools and physical-qualification template.
Release assembly rechecks those bindings, CLI capture bytes and package contents.

The published `VALIDATION.json` is the authoritative executed result for the
release commit. It includes the software qualification mapping and reports
physical checks separately. Development checkpoints and historical receipts are
not substituted for validation of the final source.

## Qualification boundary

The release is a supervised workshop candidate. Software simulations and native
regular-file tests cannot prove the actual controller, firmware, cache persistence,
protection tags, encryption state or intended-system acceptance of a physical
drive. Those observations remain part of the workshop qualification record.

Unsupported native effects are not enabled by a simulated success. Physical
qualification and company acceptance remain pending; no certification or
sanitization claim is made.

## Package

The release from `main` is tagged `v0.8.3`. The attached Python package is labelled
**DiskTest 0.8.3 (python)** and named `DiskTest-0.8.3-python.zip`. `SHA256SUMS` and
`VALIDATION.json` accompany it. The deployed runtime remains one Python file.
