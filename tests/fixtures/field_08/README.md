# Anonymized field regression fixtures

These are **anonymized derivatives of recorded workshop observations**. They are not untouched source records, synthetic successful hardware tests or authorization to act on a physical disk. Original private logs and the identifier mapping are not distributed.

`DRIVE_CASES.json` retains 22 distinct target cases. `FIELD_REPLAY.json` retains five initial SMART response bodies, 22 selected kernel observations and provenance for 27 source records (6,585,353 original text bytes). Stable `FIELD08-NNN` identifiers preserve same-target and distinct-target relationships. Source filenames, serials, WWNs, SAS addresses, usernames and hostnames have been replaced. The completion excerpts omit desktop/network and unrelated disk inventory before the DiskTest invocation.

Models, firmware, measured geometry, diagnostic wording, counters, timestamps, errors and coverage claims remain recorded values. Numeric WWN structures and their printed forms use the same synthetic identifier. Hashes named `original_*` identify private source provenance only; `smart_raw_sha256`, `fixture_sha256` and completion `sha256` identify the actual distributed anonymized bytes. Reformatting nested JSON is also disclosed by the changed hash.

Replay uses the actual parser in a fabricated Linux topology and refuses uncaptured alternate queries. The 22 plans are conditional projections under explicit safe-bench assumptions. The three completed-text assessments accept historical completion claims as hypotheses; missing current ownership, topology and complete response streams remain missing. No physical disk or native storage utility is accessed by these field tests.

Run `python3 -B tools/replay_field08.py --output /tmp/disktest-field.json` to obtain a source-bound receipt for the current runtime. Do not interpret the receipt as hardware qualification or reuse fixture identities as an allowlist.
