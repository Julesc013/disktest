# RC6 integrated qualification at 91f190e

Reviewed 9 December 2026 (AEDT). The original direct-push
[workflow 48206606477](https://github.com/Julesc013/disktest/actions/runs/48206606477)
qualified authored source `91f190e1d229f2e880d5763391f6f2091a927796`, tree
`15e7c1ece6b52953f2e0302b74adcb7ae6efd82e`, runtime
`16fab379c2f8c8ec949cfee877e8ce1cef3ef01eac265fd3779544b0c4303028`.

The [original candidate artifact](candidate-validation.zip) is retained
unchanged. Its API SHA256, size and ZIP CRC were checked, and every suite's
runtime/test/tool/support/fixture/document hashes were independently compared
with the exact Git source. Native, userspace, paired performance and managed
lifecycle receipt validators were rerun. See [provenance](provenance.json)
for original artifact/member identities and [reviewed summary](hosted-summary.json)
for the precise results and limits.

| Evidence | Observed result |
|---|---|
| Eight stable interpreters | Python 3.8.20, 3.9.25, 3.10.22, 3.11.18, 3.12.16, 3.13.18, 3.14.10 and 3.15.2: 2,219 passing methods and 44 passing synthetic CLI scenarios each; zero suite failures/errors/skips |
| Separate preview | Python 3.16.0a2: the same complete method/scenario catalog passed; preview status remains experimental |
| Linux userspaces | All twelve named lanes passed their declared source/portable/managed/native-file scope; missing utilities remain explicit in reduced-tool lanes |
| Native regular files | 61 controls passed with no unavailable controls in the required native lane |
| Administrator lifecycle | [Original system-install receipt](system-install.json): 52 checks, actual RC4 install → RC6 upgrade → RC4 rollback → selected RC4 downgrade → uninstall; four entry guards returned 0, 125, 125, 0 |
| Requirement association | [Exact generated association](exact-associations.json.gz): all 172 inherited rows retained; 164 have module associations, two have explicit-method associations, eight reference non-suite or external evidence; these categories overlap |
| Applied software performance | Five cases, ten paired measurements per source/case after one warmup each; all original wall/RSS gates passed |

## Measured software overhead

These are same-host synthetic process medians against the exact RC4 baseline,
not physical storage throughput. Full samples and ranges remain in the
original validation artifact.

| Case | RC4 wall, ms | RC6 wall, ms | RC4 peak RSS, KiB | RC6 peak RSS, KiB |
|---|---:|---:|---:|---:|
| HDD default | 353.456 | 372.039 | 31,444 | 33,420 |
| SSD default | 365.867 | 384.486 | 31,380 | 33,420 |
| Restricted OEM | 275.379 | 294.111 | 31,414 | 33,420 |
| Encrypted read | 308.760 | 327.167 | 31,442 | 33,418 |
| Plan-only startup | 270.896 | 264.748 | 31,450 | 29,192 |

The unchanged failure thresholds require both a relative and an absolute
increase: over 15% and 25 ms for median wall time, or over 10% and 8,192 KiB
for median peak RSS. Small shared-host samples do not establish statistical
significance, optimal device settings or physical performance.

## Chronology and acceptance limits

The parallel pull-request run `48206613425` qualified merge commit
`6a1116d78daf7ff87fd993752a848583c945b62f`. Its tree is exactly the same as
`91f190e`, but its commit/package metadata remains distinct. Its observed
artifact digests are recorded in provenance; the direct-push original is the
primary retained artifact here. No receipt was relabelled.

The first local review assertion used the historical count of 43 CLI
scenarios and stopped. The actual authored catalog and each current receipt
contain 44 distinct passing scenarios; the review and current documentation
use that observed count. This was a review assertion correction, not a
product test failure.

These receipts precede subsequent documentation, evidence and readiness
commits. Final publication reruns the required gates against its exact final
candidate. Module references do not prove semantic or exhaustive coverage.
Administrator installation used an isolated disposable prefix/home; the real
system default prefix was not touched. Userspaces shared the hosted kernel.
No physical drive/controller/cache/firmware, real hotplug/concurrency,
unassisted operator, separately booted rescue/distro kernel, RHEL SELinux
bench, company acceptance or stable approval is established here.
