# RC10 state and destination intake red witness

6edb40049a7cc39f1e0315c314defee09bff0595, Python 3.12.16. Tests: `python3 -B -m unittest discover -s tests -p test_rc10_state.py -v`. Four methods: 1 pass, 3 failures, no skips. Ordinary-account temporary paths; all qualification work simulated.

- New independent job history: execution returned success but no `.job.jsonl` existed.
- Explicit operator directory precedence in schema 4: rejected `--operator-log-dir` by helper normalization before config parsing.
- Invalid requested recovery destination: CLI rejected the unknown `--recovery-state-dir` rather than demonstrating verified path admission. The file remained unchanged.
- RC9 preference semantics, target-free config and pure Help still passed.

The planned correction will bind the new directory selections to typed settings, verify actual backing, and retain independent job state even with optional recording disabled. No actual physical or operator qualification is claimed.
