# RC3 core implementation checkpoint

Started 5 December 2026 AEDT from dev `a8cab18` in an isolated integration branch.
No physical device operations or remote publication occur in this work stream.

## Canonical settings and HPE policy guidance

ARCH-01: canonical validation now visits every registered setting and each
operation parameter. Input text parsing remains separate from canonical values;
booleans, numeric strings, nonfinite numbers and inexact integer sizes are rejected
at internal construction. Existing zero/automatic temperature and timing meanings,
read-engine relations and exact byte limits remain explicit.

ARCH-04: ProLiant advice now states the existing full-read default and permitted,
approved sample/optional-zero behavior. No execution policy was broadened.

Validation: six independent `test_core_contracts_rc3.py` methods pass under the
current Python 3.12 runtime, covering choices, invalid types/numbers, exact large
integers, positive controls, step parameters and advisory-policy agreement.
Related existing planning/settings/preferences/temperature/command/UX/recovery/RC2
prompt suites also pass: 136 methods, no failures/errors/skips (6.313 seconds).

Next: detach/freeze effective operation settings, explicitly map reviewed recovery
versions, then repair internal-error/finalization and dispatch/control ownership.
Current candidate-wide, native, matrix and release gates remain unperformed here.
