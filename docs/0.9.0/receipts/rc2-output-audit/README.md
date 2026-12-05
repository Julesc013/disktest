# DiskTest 0.9.0 RC 2 output audit

**Final result: 172 / 172 actual synthetic CLI cases passed.** The audit ran all
43 built-in scenarios at `readable`, `normal`, `native` and `debug` on CPython
3.12.16, from 11:43:44 to 11:44:07 UTC on 4 December 2026. The runtime SHA-256 is
`13d0681c807627d29d5c6b451ff1ba04b4b43f02c069164e7301db27922b4feb`.

| Check | Final result |
|---|---:|
| Code-owned canonical exit and result-title contracts | 172 / 172 |
| Unchanged canonical detailed-output validator | 129 / 129 |
| Identical leading Result facts across all four display modes | 43 / 43 |
| Runtime and both harnesses unchanged during execution | Passed |
| stderr or traceback cases | 0 |
| Failed supplemental presentation checks | 0 |

The existing detailed-output validator applies to `normal`, `native` and `debug`.
Readable output intentionally omits its expanded metric rows. Every mode still
has the same canonical exit/title contract and complete leading target, cause,
procedure, activity, changes, coverage, readback, required-work and next-action
facts. Additional checks preserve required gaps, partial-change and unconfirmed
byte warnings, zero-host diagnostic guidance, restricted command scope, explicit
transfer handoff, and the intended concise versus expanded result footer.

This is software simulation evidence. Every process explicitly uses `--simulate`;
no physical device or unassisted operator was qualified. The noninteractive
matrix complements the separately retained PTY tests and terminal captures.

## Retained evidence

- [summary.json](summary.json) records the compact result, exact input identities,
  timestamps and archive digest.
- [evidence.tar.gz](evidence.tar.gz) retains 354 members: all 172 final raw
  buffers, the complete final receipt, exact runtime/checker/harness inputs,
  and the separately labelled provisional run with its original failed receipt,
  original harness and all 172 raw buffers. Its size is 1,124,837 bytes.
- [audit_output.py](audit_output.py) is the exact final supplementary harness,
  retained outside `tools/` and `tests/`. It is not a new CI gate.

The archive SHA-256 is
`b5ba204c48a8ed779b79e7508d45fe56be913e406ed655f665693d889b19df9c`.
Its `CONTENTS.json` gives the exact byte count and SHA-256 of every other member.
Sorted member paths, fixed metadata and a zero gzip timestamp make packaging
deterministic. Rebuilding twice and checking every archived byte succeeded.

The provisional run preserved all canonical outcomes but failed eight extra
assertions: the initial harness incorrectly expected missing active work in two
completed diagnostics-only TRANSFER scopes, at four display levels each. The
final harness instead requires the correct diagnostic-only scope, zero host
credit, no active commands and an explicit handoff that preserves the format.
The code-owned canonical outcomes were unchanged. The provisional runtime also
predates the final interactive prompt polish, so only the final receipt qualifies
the runtime identified above.

## Verify and reproduce

From the repository root, verify the archive and every retained member:

```sh
python3 - <<'PY'
import hashlib, json, pathlib, tarfile
root = pathlib.Path('docs/0.9.0/receipts/rc2-output-audit')
summary = json.loads((root / 'summary.json').read_text())
archive = root / summary['archive']['file']
assert hashlib.sha256(archive.read_bytes()).hexdigest() == summary['archive']['sha256']
with tarfile.open(archive, 'r:gz') as bundle:
    manifest = json.load(bundle.extractfile('CONTENTS.json'))
    expected = {row['path'] for row in manifest['members']} | {'CONTENTS.json'}
    assert set(bundle.getnames()) == expected
    for row in manifest['members']:
        data = bundle.extractfile(row['path']).read()
        assert len(data) == row['bytes']
        assert hashlib.sha256(data).hexdigest() == row['sha256']
print('Archive and all retained member identities verified')
PY
```

To repeat the actual CLI matrix against the checked-out runtime and canonical
checker, select a new output directory:

```sh
python3 -B docs/0.9.0/receipts/rc2-output-audit/audit_output.py \
  . /tmp/disktest-rc2-output-recheck
```

The resulting receipt records the inputs it actually executed. A later source
or checker revision produces a new qualification record; it does not inherit
this receipt merely because the version string matches.
