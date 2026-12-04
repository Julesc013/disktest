# RC2 public-download verification evidence

**Passed on 4 December 2026.** This directory retains the independent verification
of the public DiskTest 0.9.0 RC 2 release from commit
`78ca6ece36e40464babc7e9bd76958fb7a380866`.

- [publication-verification.json](publication-verification.json) records fresh
  public downloads, exact-source reproduction, embedded receipt validation and
  the release/tag/title checks.
- [public-download-package-verification.json](public-download-package-verification.json)
  records the fresh 4,328-check verification of 759 delivered payload files.
- [public-download-install-smoke.json](public-download-install-smoke.json)
  records six successful commands in a disposable installation prefix.
- [post-publication-observations.json](post-publication-observations.json)
  records unchanged stable routing, RC1 and companion asset identities.
- [summary.json](summary.json) and [members.json](members.json) identify the
  retained results and every archived member.
- [verify_publication.py](verify_publication.py) is the exact verification
  harness; its command-line help describes reproduction inputs.

The deterministic [evidence.tar.gz](evidence.tar.gz) contains 30 members and is
427,247 bytes. It retains the exact script, metadata, fresh receipts and logs,
published validation/checksums and routing observations. Its SHA-256 is:

```text
ed715981c35e67e805d3056efd2c7376e6eb408c01a57b40d8206a8e256b2502
```

Every archived member was checked against its original bytes, and a second
deterministic build was identical. The immutable public ZIP is referenced by
its verified download URL and digest rather than duplicated here. The readable
publication receipt retains SHA-256
`7b59b14f51866c1085e7d04bc846c07e3e6b2e5a4220f0b8315e3e77b4d1a679`.

The published full suites are retained CI evidence that was independently
revalidated; they were not rerun in this download check. Package and installer
checks were freshly executed. No physical device or unassisted operator was
qualified. See the [publication report](../../RC2-PUBLICATION-VERIFICATION.md)
for the complete source identities, outcomes and remaining stable-release gate.
