# DiskTest 0.9.0 RC 2 — local validation receipts

This archive retains the local software evidence captured on **4 December 2026**
using **CPython 3.12.16**. It supports review and crash recovery. Publication authority
comes from the separate CI qualification and verified release receipts for the
exact release commit; this directory does not substitute for that gate.

## Recorded results

| Evidence | Result | Scope |
| --- | --- | --- |
| Final suite | 1,778 passed; zero failures, errors or skips | Software fixtures, actual subprocess/PTY supervision and disposable regular files |
| Canonical CLI scenarios | 43 passed | Actual CLI processes with synthetic hardware |
| Native regular-file harness | 60 checks passed | Native command builders and byte accounting on disposable regular files |
| Software checklist traceability | 19 cases / 190 checks mapped to 56 executed test methods | Software evidence only; physical checks remain pending |
| Earlier provisional suite | 1,774 methods; six failure entries; zero errors or skips | Preserved unsuccessful history, clearly separated under `provisional/` |

The host rejected **io_uring** engine setup. Its unavailable result is retained;
no io_uring transfer coverage is claimed. Native execution records bind the
executables and environment actually used. No physical disk qualification,
hardware reliability, durability under power loss, or company acceptance is
established by these receipts.

The final suite, CLI, native and traceability receipts bind runtime SHA-256:

`13d0681c807627d29d5c6b451ff1ba04b4b43f02c069164e7301db27922b4feb`

The source, support files, tests, tools, selected documentation, fixtures and
configuration hashes were also checked against packaging base `029189e036543339485c4653268e1b3cb41a962d`.
This is a source-hash verification snapshot, not an inferred tested Git commit.
The original receipts retain their UTC timestamps, interpreter paths, arguments,
temporary paths and source bindings unchanged.

## Retained files

- `evidence.tar.gz`: all 52 original evidence files, plus an explanatory historical
  label. `final/` contains the suite JSON/log, qualification mapping, all 43 CLI
  transcripts and their result record, and the native result/terminal record.
- `provisional/` inside the archive: the original unsuccessful `suite.json` and
  `suite.log`, plus a README distinguishing them from the final run.
- `provenance/` inside the archive: the original native package provenance JSON.
- `members.json`: exact archive member paths, sizes, SHA-256 hashes and original
  source locations. Original receipt bytes are preserved without rewriting.
- `summary.json`: compact machine-readable results, limits and verification facts.
- `CHECKSUMS.sha256`: checksums for the archive, member manifest, summary and this README.

## Verify and reproduce

From this directory, `sha256sum -c CHECKSUMS.sha256` checks the retained deliverables.
The following standard-library check verifies every archive member without
extracting files, then reconstructs the deterministic archive and compares all
compressed bytes. Reproduction was verified with CPython 3.12.16 and zlib
1.3.2 (runtime 1.3.2).

```sh
python3 - <<'PY'
import gzip, hashlib, io, json, tarfile
from pathlib import Path

raw = Path("evidence.tar.gz").read_bytes()
manifest = json.loads(Path("members.json").read_text())
expected = {row["path"]: row for row in manifest["members"]}
payloads = {}
with tarfile.open(fileobj=io.BytesIO(raw), mode="r:gz") as source:
    entries = source.getmembers()
    assert len(entries) == len(expected) == manifest["member_count"]
    assert [entry.name for entry in entries] == sorted(expected)
    for entry in entries:
        assert entry.isfile() and entry.mode == 0o644
        assert entry.uid == entry.gid == entry.mtime == 0
        assert entry.uname == entry.gname == ""
        data = source.extractfile(entry).read()
        row = expected[entry.name]
        assert len(data) == row["bytes"] == entry.size
        assert hashlib.sha256(data).hexdigest() == row["sha256"]
        payloads[entry.name] = data

rebuilt = io.BytesIO()
with gzip.GzipFile(filename="", mode="wb", fileobj=rebuilt,
                   mtime=0, compresslevel=9) as compressed:
    with tarfile.open(fileobj=compressed, mode="w",
                      format=tarfile.USTAR_FORMAT) as output:
        for name in sorted(payloads):
            entry = tarfile.TarInfo(name)
            entry.size, entry.mode = len(payloads[name]), 0o644
            entry.uid = entry.gid = entry.mtime = 0
            entry.uname = entry.gname = ""
            output.addfile(entry, io.BytesIO(payloads[name]))
assert rebuilt.getvalue() == raw
print("All member hashes verified; archive rebuild is byte-identical.")
PY
```
