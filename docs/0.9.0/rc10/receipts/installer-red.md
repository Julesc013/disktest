# RC10 installer baseline witnesses (R10-08/09; T10-10/13/38)

Source under test: `6edb40049a7cc39f1e0315c314defee09bff0595`, with only the new `tests/test_rc10_installer.py` fixture overlaid. Run `PYTHONPATH=tests python3 -B -m unittest -v test_rc10_installer` using Python 3.12.16 in disposable directories. Each fixture supplies a harmless literal-version application and checks unrelated evidence after the actual subprocess. No real host installation, physical device, privilege escalation, workshop identity or third-party data is involved.

| Witness | Baseline result | Independent expected behavior |
| --- | --- | --- |
| Exact upgrade retains prior version | PASS | Ordinary upgrade keeps known prior version bytes. |
| Explicit reinstall of matching version | FAIL: invalid action | Preview/apply selected matching installed version; reject another version. |
| Repair missing managed entry | FAIL: invalid action | Preview missing owned entry without writes; restore exact expected bytes after apply. |
| Repair refusal preserves modified local bytes | FAIL: invalid action | Explicit repair reports ownership drift and preserves changed local bytes. |
| Reset advisory/provider selection | FAIL: invalid action | Preview then restore reviewed launcher defaults and preserve unrelated provider/files. |
| Selected package's installer bytes | FAIL: staged manager hash differs | Stage the exact selected installer's bytes with the runtime; a previous manager is not the candidate. |
| Inspect unrecorded version directory | ERROR: `KeyError: 'versions'` | Observe active and unrecorded version directories separately, and preserve unowned contents on cleanup. |

Executed seven methods in 1.415 s, one pass, five failures, one error; exit 1. These are missing-feature and incorrect-staging witnesses, not a security exploit or field qualification. The only changed bytes in the staging witness are a benign provenance comment. Existing transaction and external-file refusal controls remain applicable. The full installed artifact journey and user/operator acceptance remain open.
