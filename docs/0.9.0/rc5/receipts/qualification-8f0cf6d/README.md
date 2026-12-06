# Retained RC5 development evidence

These are unchanged copies of actual development receipts, retained so an
expiring hosted artifact is not the only audit trail. [INDEX.json](INDEX.json)
records each file's exact SHA-256 and byte length. No record has been rebound
to the documentation commit that stores it.

- [hosted-summary.json](hosted-summary.json) summarizes exact commit
  `8f0cf6da9f4a52ce1d08f90a270a924baef3242e` and independent receipt validation.
- [candidate-validation.zip](candidate-validation.zip) is the original
  1,154,020-byte hosted artifact; its inner VALIDATION.json is 12,113,031 bytes.
  The summary retains both digests. It contains full interpreter, CLI, native,
  userspace, profiling and source/package evidence from
  [Verify run 47654001041](https://github.com/Julesc013/disktest/actions/runs/47654001041).
- [mode-matrix.json](mode-matrix.json) and [stress-events.json](stress-events.json)
  retain original same-runtime projection/stress observations and limitations.
- [delivery-lifecycle-73dd147.json](delivery-lifecycle-73dd147.json) belongs to
  the earlier named source, whose application runtime is identical. Installer,
  tool, document, package and whole-commit identity are distinct concepts.
- [exploratory-f767b8d.json](exploratory-f767b8d.json) retains actual floor,
  AArch64 and Darwin-refusal receipts plus the original failed attempt context.
  [Final exploration run](https://github.com/Julesc013/disktest/actions/runs/47655138438).

There is no physical, unassisted-operator or company acceptance here. These
records do not close unimplemented RC5 requirements. Later installer, tools,
fixtures or qualification-template changes require new matching final suite
and package evidence. Read the [completion plan](../../COMPLETION-PLAN.md).
