# RC3 packaging implementation checkpoint

Started 5 December 2026 AEDT from `a8cab18`. This owned worktree exists to keep
packaging changes independent while runtime owners edit the former monolith.
The active contract is amendment 02; no candidate has been published here.

## Correctness and construction increment

The package verifier now treats only the **root** `SHA256SUMS` as generated
metadata. A nested file with that name is ordinary payload and must be present,
listed and verified. The builder now reads immutable Git blobs through one
`cat-file --batch` process instead of one process per member. It validates object
identity, type, declared length, exact body, separator and terminal EOF, with a
64 MiB per-member bound. Temporary archive writes are synchronized before their
individual atomic replacement; failed writes leave the prior archive intact.

Focused independent tests exercise real builder/extractor/checksum verification,
missing/extra nested files, 100-member exact bytes and process count, binary Git
framing, malformed/truncated/wrong-object responses and interrupted synchronization.
These are synthetic Git repositories and regular files, not disk qualification.

## Next integration

Implement one ordinary `disktest_core` package, static version authority,
source/pyz/managed-install parity and all-module source provenance. Migrate test
loaders directly to the engine instead of a reexport facade that breaks patched
globals. Root will apply the source move after runtime changes settle. Named
Linux image recipes and CI execution remain separate from physical/controller
qualification; this local environment currently provides Python 3.12 but not
Python 3.8/3.15, fio, Docker or Podman.

## Authored-source provenance increment

`tools/source_metadata.py` statically reads the one version authority and scenario
registry, without importing application code. Schema-3 suite and publication
receipts carry a separate schema-1 authored runtime map and deterministic tree
digest. CLI, qualification, native-file, profiling, captures and extracted-package
receipts also bind that map. New modular inputs cannot validate against a legacy
launcher-only hash. Historical monolithic fixtures remain explicitly readable.
Profiler temporary copies now preserve the complete authored runtime tree.

Validation on Python 3.12: 3 new module-mutation/missing-input/link/static-reader
regressions, 5 metadata methods, 19 receipt methods and 13 profiler methods pass.
No application extraction or new distro execution is claimed by this increment.
