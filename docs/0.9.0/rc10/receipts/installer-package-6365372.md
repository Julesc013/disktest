# RC10 integrated local package qualification at 6365372

Source `63653727171fce9b5cd96e1617c04fc51ce91ba2`; exact Git tree `d1b5cabf30db2864065d6d0a44ef4d657e9e62bf`; runtime `0.9.0-rc.10`; runtime tree SHA-256 `61ae95b2914e2984e3dc6c460c7b3760494cf262c0000d9cf7ec9f7d221b585b`. Independent ordinary-account (effective UID 1000) local qualification on 12 December 2026 AEDT, using Python 3.12.16 and Zstandard CLI 1.5.7. No physical device, actual host installation, administrator-owned installation, network download, release creation or publication was attempted. This receipt binds the measured inputs named here; subsequent source changes, including this summary itself, require final exact-candidate packaging and qualification again.

## Actual four-format build and identity

Ran `python3 -B tools/build_formats.py --output-dir "$audit/dist" --expect-version 0.9.0-rc.10` from the clean detached source, then repeated to a separate output directory. Both processes exited 0. All six generated files were exactly byte-identical between builds; `sha256sum -c SHA256SUMS` verified all five listed files. A release-specific `VALIDATION.json` was neither generated nor claimed by this local build.

| Actual output | Bytes | SHA-256 |
| --- | ---: | --- |
| DiskTest-0.9.0-rc.10-python.zip | 121,860,790 | `77b94cb85942ca5cabc3b60ea13b71946093b082512771faa28ef40d6d69f337` |
| DiskTest-0.9.0-rc.10.pyz | 1,714,628 | `1ffb88aeb2b6b00ade32719583fb4f6423f65c49cd45d21eba63e3b97930d728` |
| disktest-0.9.0rc10-py3-none-any.whl | 1,726,516 | `1924d439c676b56b6cbaf87f2d5375eb1f2f5a2291b987824ea3531fc91c41a8` |
| disktest-0.9.0rc10.tar.zst | 333,898 | `51a1c1b3a1a31bbba737d991f3b77e7aa77d51256308e420d561e8259e079ab7` |
| DELIVERY_MANIFEST.json | 8,165 | `d26d6fac4ef48ab7c112f24bbbde57b0daf910888a9945035de7c2ea93fe8da5` |
| SHA256SUMS | 473 | `e55c12052308d0f5b40a5e680e148db2a7984340517637f9c0b1d767c49671dc` |

The source ZIP had 3,046 unique entries and 121,147,918 expanded member bytes. ZIP integrity passed and all 3,044 release-manifest file byte counts and SHA-256 digests independently matched the extracted payload. The release manifest identified the exact source commit and Git tree above. Remaining source ZIP acquisition capacity before the existing 128 MiB limit was 12,356,938 bytes (approximately 11.78 MiB); member headroom was 1,050 and expanded-byte headroom was 13,069,810. Preserve the installer limits and remeasure final source plus qualification receipts.

An independent verifier recomputed every delivery manifest asset byte count and hash, the canonical runtime-tree SHA-256, and all 64 authored runtime source identities against both Git and the extracted source. The actual pyz's 64 source identities (launcher represented as `__main__.py`) matched and its CRCs passed. The wheel's 63 authored core resource identities, all 68 `RECORD` entries and CRCs passed, with the documented separate console entry. The Zstandard source tar decoded to 1,792,000 bytes, 69 ordinary unique members and all 64 authored source identities matched. Each format's `_build.json` provenance agreed with the exact delivery manifest. The actual Zstandard build was independently rebuilt to the identical wheel bytes in the smoke journey.

## Extracted package and real disposable entrypoints

Ran `python3 -B tools/verify_release08.py --root "$audit/extracted/DiskTest-0.9.0-rc.10-python" --output "$audit/extracted-verification.json"` after independent archive and manifest verification. Actual output: `DiskTest 0.9.0-rc.10 verification passed: 12210 checks`, `Runtime SHA-256: 1a8ae2b941e90e6ee3c0a15bcc8c76fbebb3943c7328658fea3930b21c7b2d20`, `Physical qualification: not performed`. Eight executed CLI cases and checksums for 3,045 payload files were included; no full suite receipt was supplied. Extracted-verification JSON SHA-256: `fddb24034d9a04f8f1144e5bcdb6cfa2e5b77acbaa50e8b0742f08cd979438a8`.

Using an isolated disposable HOME and XDG config/state directories, called the local `tools/verify_published_release.smoke_entries` function against this built delivery manifest, with `root` bound to the exact Git checkout. The function's existing labels refer to public/downloaded assets; in this rehearsal all bytes were local and no publication or network acquisition occurred. All ten actual entry checks returned exit 0.

| Actual check | Exit |
| --- | ---: |
| Extracted source version | 0 |
| Extracted source safe synthetic plan | 0 |
| Portable pyz version | 0 |
| Portable pyz safe synthetic plan | 0 |
| Disposable ordinary venv creation | 0 |
| Offline local wheel install (`--no-index --no-deps`) | 0 |
| Installed wheel version | 0 |
| Installed wheel safe synthetic plan | 0 |
| Zstandard source rebuild; wheel byte match | 0 |
| Actual managed lifecycle from immutable RC4 and RC9 | 0 |

The last check executed the isolated lifecycle harness using the actual extracted current installer, current ZIP and historical tags `v0.9.0-rc.4` (`ab611498f3c0c3a3e660eca3ac373bc44a391170`) and `v0.9.0-rc.9` (`430bb4ce51f4541e8ce15bb9556d540103385b74`). All **114/114** named lifecycle checks passed, including actual RC9 upgrade/rollback/reupgrade/cleanup/uninstall/reinstall, exact restored missing entry, owned launcher reset and target-free doctor. All five RC10 maintenance/preservation predicates were `true`. Lifecycle stdout SHA-256 `a1735cbeea31a620e1dfbc89d0e608978876b2ffd6c733eeedcb1c15e819c5f3`; stderr was empty (SHA-256 `e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855`). The local ten-check smoke JSON SHA-256 was `d2087eeefcc9ec87c7f09e8e88a4534834a191fe767103d4b8d7dffb27317b40`. Temporary local receipt identities are retained here without copying bulky artifacts, private paths or disposable transaction identifiers into distributions.

The actual extracted installer also correctly refused `setup --scope system` as ordinary UID 1000, with exit 2 and message `DiskTools installer: System installation requires an explicitly elevated invocation`, leaving the explicitly chosen disposable prefix absent. The same custom prefix's `status --scope system --json` returned 0, `status=observed`, `state=not-installed`, still no prefix. This checks ordinary system-scope refusal/observation only. No sudo executable was available; the actual administrator-owned installation and entry guards could not be qualified in this environment. `dd`, `blockdev` and `zstd` were visible on PATH, while `smartctl`, `fio`, `sg_sync`, `sg_requests`, `nvme` and `hdparm` were unavailable on PATH at inspection. These package tests do not substitute native file / firmware / physical / operator evidence, full hosted interpreter and userspace qualification or final source-bound release gates.
