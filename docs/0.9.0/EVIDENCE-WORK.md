# DiskTest 0.9 evidence and remedy implementation checkpoint

## R3-01: corrected-behavior regressions recorded

Parent checkpoint: `dc0117619f7166b33929b17ec4bb6906f1b13c5a`. Working branch: `work/0.9-evidence`. Production runtime remains the supplied 0.8.5 bytes, SHA256 `61a7d7aa81a37c7b22acb08caec9528f7530038594e5dc3457b4ea46d7151109`.

**Intentionally red; not release eligible.** Seven new synthetic regression methods ran: two passed and five failed, with 11 failing subtest/assertion entries, zero errors and zero skips. The failures positively exercise the three original async mixed-fault variants, four optional NVMe fault mixtures, partial/unknown async output, omitted closure events and closure of an unrelated finding. The pure optional formatting recovery and existing blocked optional faults remain positive controls. All native process creation is forbidden in this test module.

Command: `python3 -B -m unittest discover -s tests -p test_remedies_09.py -v`. The source-bound compact receipt is [receipts/r3-01-red.json](receipts/r3-01-red.json). Full development output is retained in ignored `evidence/r3-01-red.txt`. No physical block device was accessed and no production behavior changed in this checkpoint.

Next: R3-02 common cause preservation, admission for required/optional alternatives, and exact cause-specific finding closure. Preserve the current guarded cleanup and useful capability-only recovery. The worker/control and typed terminal-event increments are developed separately; this evidence branch must not claim the whole G1 gate is closed by its own tests.
