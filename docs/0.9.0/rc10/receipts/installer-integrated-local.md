# RC10 integrated installer and guide audit (ordinary account)

Independent local audit of committed source `8166fb304eafd7f74b45ba3739daf6b42314fd98`, tree `78376584ec448524614227bd9c6c9242fb17e71b`, on 12 December 2026 AEDT. The checkout reported `disktest 0.9.0-rc.10`; Python 3.12.16 ran all commands. This is evidence for the named development snapshot, not a published RC10 or a receipt for a later commit. No release branch, tag, device selection, privileged operation or real shell/installation target was used.

## Build and actual managed lifecycle

Built the complete source archive from that clean detached checkout with `python3 -B tools/build_release.py --output-dir "$audit/dist"` in a disposable directory. Independently verified its ZIP CRC integrity (`zipfile.ZipFile.testzip()` returned `None`) and SHA-256.

| Recorded artifact | Value |
| --- | --- |
| Archive | DiskTest-0.9.0-rc.10-python.zip |
| SHA-256 | `e5d4829f049eed0148466b3f1c0f96126b3baa0367cc82e6e90eab158e13c497` |
| File bytes | 121,269,920 |
| Expanded bytes | 120,563,182 |
| Members | 3,019 |
| Selected installer SHA-256 | `ca5d50231aca80bca487d7be4fc5a1f17e46fb70aabdaf9f7d2b94ae7b482482` |
| Actual lifecycle harness SHA-256 | `2470ad55d721a297616e931f79a74565e2e07d5ddfbba5690bcc1de0bb6b8c4e` |

Prepared historical source directories using `git archive` from exact RC4 commit `ab611498f3c0c3a3e660eca3ac373bc44a391170` and published RC9 commit `430bb4ce51f4541e8ce15bb9556d540103385b74`, selecting `disktest.py`, `disktest_core`, `install.py` and `tools/disktest_launcher.py` as in the CI rehearsal. Ran the actual integrated harness without `--system` (ordinary effective UID 1000).

```sh
python3 -I -S -B tools/qualify_managed_lifecycle_rc5.py \
  --installer "$PWD/install.py" --old-source "$audit/rc4" \
  --current-source "$audit/dist/DiskTest-0.9.0-rc.10-python.zip" \
  --rc9-source "$audit/rc9" --commit 8166fb304eafd7f74b45ba3739daf6b42314fd98
```

Actual JSON result: exit 0, `schema=1`, `version=0.9.0-rc.10`, `status=passed`, `scope=user`, `count=114` with 114 named checks. The principal transitions were historical RC4 installation, RC10 upgrade, RC4 rollback, selected RC4 downgrade and uninstall. The separate RC9 workshop transition verified actual RC9 installation, RC10 upgrade, rollback, reupgrade, cleanup, repeat removal, reinstall and target-free doctor. Its RC9 installer SHA-256 matched `0aea6b203178498b86513913c7375ab6879a750dad218aaa4043b961b98c5885`; RC9 runtime tree SHA-256 matched `2b21f4a48d8d2d7328773d2b7bcd5a95f6e985e97ccd4cf8506890b676eb6c83`. The current RC10 installed manager verified explicit reinstall, missing-entry repair, owned launcher reset, actual target-free doctor and unrelated operator-byte preservation (all five maintenance predicates `true`). The full local JSON receipt SHA-256 was `39e7379dab856b1a7b07f03b72587e5aadb42c472b5a87dfa01c3fa547b395f1`. This summary retains its identity and results without committing temporary paths, transaction identifiers or a second copy of the archive.

## Independent actual guide journey

Read the literal standard-library verified ZIP loader between the `# DiskTest verified ZIP entry` marker and closing shell quote in the current installation guide. Ran its exact Python code with the actual archive and independently computed digest using the documented non-elevated custom scope. Selected only a temporary prefix, HOME, XDG configuration/state, argument paths and Bash/Zsh profile files. The preview did not create the prefix; apply committed. The actual managed installer bytes independently matched the selected archive's installer. Both shell scripts and an unrelated evidence sentinel were verified at the end.

| Actual invocation or action | Exit | Observed result |
| --- | ---: | --- |
| Verified ZIP setup preview | 0 | `preview`; no destination prefix |
| Verified ZIP setup `--apply` | 0 | `committed`; exact installer bytes |
| Absolute installed `disktest --version` | 0 | `disktest 0.9.0-rc.10` |
| Actual isolated Bash activation and version | 0 | `disktest 0.9.0-rc.10` |
| Actual isolated Zsh activation and version | 0 | `disktest 0.9.0-rc.10` |
| Installed `--doctor-json --no-log` with independent private Debug directory | 0 | No target access or operation authorization |
| Runtime `config save` with explicit operator-log/Debug and Normal preference | 0 | `preview`; adopted preference absent |
| Same `config save --apply` | 0 | `saved`; schema-4 operator directory exactly retained |
| Runtime `config show --json --no-log` | 0 | Actual effective settings/directory validation document |
| Manager `reset` | 0 | `preview`; runtime adopted preference unchanged |
| Manager `reset --apply` | 0 | `unchanged` (defaults already selected); runtime adopted preference unchanged |
| Runtime `config reset --json --no-log` | 0 | `preview`; adopted preference unchanged |
| Runtime `config reset --apply` | 0 | `reset`; exact `{"schema_version": 4, "preferences": {}}` |
| Managed `uninstall --apply` | 0 | `committed`; installed entry removed, original Bash/Zsh files and independent profile/evidence retained |

All 14 guide steps passed. The independent local guide-result JSON SHA-256 was `44558e3299ed4b0f3619b44d8cd0343b23dfde7a31bb72ae41a476ecfd391cc5`. These measured results are distinct from the earlier installer-branch development archive.

## Release route and limits

`tools/validation_lanes.py --baseline` returned `v0.9.0-rc.9`; `--workshop-predecessor` returned `0.9.0-rc.9`. The current CI route supplies `--rc9-source` and the exact current ZIP to the isolated administrator harness. `python3 -B tools/release_readiness.py --check` exited 1 with actual message `Release readiness rejected: Release readiness register has a missing or stale input fingerprint`; all G1–G9 entries remained open. This is a correct pre-publication refusal, not a passed publication gate. The independent ordinary-user lifecycle and guide checks do not establish the administrator-owned lifecycle, unassisted operator acceptance, controller or physical qualification, company scope, or final exact-source publication readiness. No new release gate or qualification override is introduced by this receipt.
