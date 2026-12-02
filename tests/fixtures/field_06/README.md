# Captured field evidence for Disktest 0.6

These fixtures come from six user-supplied files captured on 30 November 2026. They are input evidence for parser and policy regression tests. They are not examples of a completed 0.6 hardware qualification.

The five debug logs each contain 18 SMART JSON responses. This collection retains the first response and the last response captured before the still-running full-disk write/read. The `latest` label means latest in the supplied partial log, not final health after qualification. The native SCSI REQUEST SENSE stdout is retained separately and unchanged.

The sixth source is a terminal excerpt showing three attempts on the same blocked IBM 4 TB disk. It contains no full SMART JSON and does not expose the actual failed subcommand. The first complete discovery attempt is retained. A successful alternative response has not been invented for it.

## Redactions and provenance

Serials, WWNs, SAS addresses and device path names are replaced with explicit fixture identifiers. Model/firmware, native diagnostic wording, status, geometry, counts, self-test history and protection-information fields remain captured values. The network address, host desktop inventory, shell prompt, unrelated device inventory and long transfer-progress stream are excluded by selecting only these response bodies.

`PROVENANCE.json` records each source's byte count and SHA-256, the selected response index, the original selected JSON digest before redaction, and each final fixture's byte count and SHA-256. Source aliases avoid reproducing serial numbers in original filenames. The suite verifies the artifact hashes.

Tests combine this captured evidence with fabricated procfs/sysfs topology and a runner that refuses unexpected commands. No physical block device or native storage utility is invoked by the fixture replay.
