# DiskTest 0.9.0 RC 2

RC 2 makes interactive choices visible once and keeps the following question short. It also removes redundant or irrelevant result text, refreshes current guides and actual terminal captures, and preserves the RC 1 evidence, execution and approval boundaries.

## Short questions, complete choices

Available choices appear after the relevant details and warnings, immediately before the question, or in the menu already printed for that decision. The input prompt contains the short question and bracketed default instead of repeating the option list. Existing numbered menus retain their labels and Back action; Review retains Start/No, Options, Details, Change drive, Help and Quit. Every available action remains visible.

Keyboard arrows/Tab and explicit shortcuts still select the same semantic actions. The bracket reflects the active keyboard choice after deliberate navigation; the initial approval choice remains No. Line input retains its bracketed Enter default. Fresh decision generations, discarded queued/pasted submissions, Escape/Back, repeated Ctrl+C, default-No quit and fresh scope approval remain enforced. Shorter presentation does not approve more work.

Completed-stage pauses show Continue, Back and Quit once, followed by `Next action [Continue]:`. Enter continues work that was already approved; a canceled quit returns to the pause without resuming it.

RC 2 accepts the reviewed RC 1 recovery settings schema as an explicit upgrade path. It preserves selections, input mode and retry limits, with fresh approval, coverage and recovery accounting. Unknown candidate versions, changed schemas and stored authority fields remain rejected.

## Output and current examples

Result presentation is reviewed across readable, normal, native and debug output. Repeated partial-change warnings are consolidated. Diagnostic-only/no-work results avoid irrelevant full-write/readback commentary and do not imply that host coverage exists when no host work completed. Required warnings, missing evidence, unresolved activity, target identity, exact command semantics and the canonical result remain visible in the applicable output mode.

Current terminal images and complete captured samples are regenerated from this runtime, including ordinary/restricted/fault/interruption paths, keyboard and line input, narrow terminals, light/no-colour themes and all four output levels. The authentic pinned historical comparison and older receipts keep their original source identities. Current installation and navigation examples identify RC 2.

## Validation and release identity

The runtime version is `0.9.0-rc.2`; the immutable tag is `v0.9.0-rc.2`; the release title is **DiskTest 0.9.0 RC 2**. The attached `VALIDATION.json` identifies the exact published commit, actual Python 3.8/3.12/3.15 executions, method outcomes, synthetic CLI scenarios, native disposable-file checks, current capture provenance and extracted-package verification. Use the attached `SHA256SUMS` to check the delivered ZIP and receipt. Previous RC 1 passes do not qualify changed RC 2 source.

This remains a software prerelease. Named physical-device/controller and unfamiliar-operator qualification remain open. Native regular-file tests and terminal automation are software evidence; no physical or operator results are invented. The stable 0.8.5 release, immutable RC 1 assets and independently published Adaptive LSBLK 2.0.0 distribution remain available. See the [active RC2 work record](https://github.com/Julesc013/disktest/blob/v0.9.0-rc.2/docs/0.9.0/RC2-WORK.md), [qualification status](https://github.com/Julesc013/disktest/blob/v0.9.0-rc.2/docs/0.9.0/QUALIFICATION-STATUS.md) and [terminal gallery](https://github.com/Julesc013/disktest/blob/v0.9.0-rc.2/docs/TERMINAL_GALLERY.md).

## Try and install

Extract `DiskTest-0.9.0-rc.2-python.zip` on Linux. To try the current interaction without a physical disk:

```sh
python3 -I disktest.py --simulate sata-hdd --interactive --no-log
```

Preview installation with `python3 -I -S install.py --scope user`, then add `--apply` to apply the reviewed changes. Logging and qualification reports remain opt-in.
