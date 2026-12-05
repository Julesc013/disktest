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

## Bootstrap and delivery proof increment

The ordinary package bootstrap and observed-source identity owner are implemented.
The source-entry template becomes the thin `disktest.py` after runtime integration;
it requires Linux/Python 3.8, suppresses application bytecode, and for root proves
initial `-I -S` startup plus administrator-controlled interpreter/source/archive
and parents before application imports. The same entry bytes run inside `.pyz`.
Wheel commands are deliberately unprivileged, use their own isolated-prefix
interpreter with literal shell exec, and refuse root with supported-route guidance.

The dependency-free PEP 517 backend produces a reproducible standard wheel and
minimal build sdist. `build_formats.py` builds those and the executable `.pyz` from
the existing complete committed source ZIP, with one version/source identity and
a delivery manifest. The existing installer stages and owns every module/resource
under the same recoverable transaction. Root must name a scope or prefix. The
engine now owns default inventory after journal setup; an independent explicit
`disktest-inventory` command remains available.

Six delivery methods pass on actual CPython 3.8.20, 3.12.16 and 3.15.2. They use
real source/zipapp/managed subprocesses, hostile startup hooks with positive
controls, a real privileged mutable-source refusal when run as root, deterministic
artifacts/RECORD hashes, and offline wheel install/upgrade/remove in virtual
environments including paths with spaces. The wheel ordinary-user check drops
only the test child to an unprivileged UID when the harness itself is root.
All 30 existing installer and 27 launcher methods also pass on Python 3.12.
These package fixtures do not yet establish parity of the final migrated engine.

The first wheel test found a real shebang-with-spaces failure in raw `#!python`
wheel scripts; the reviewed prefix-relative shell wrapper corrects it. The first
3.8 fixture used copied virtualenv executables incompatible with this standalone
interpreter's library RUNPATH; standard Linux symlink virtualenvs now exercise
the actual runtime without that fixture error.
