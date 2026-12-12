# RC10 installer intermediate full-artifact rehearsal

Tested local source commit `3bc54573f5f718f944d8c67cae89194343ff5460` (installer work branch). This branch still reports 0.9.0-rc.9; its installer changes are prospective RC10 changes and this is **not** the published RC9 archive or an RC10 release. Built with `python3 -B tools/build_release.py --output-dir TEMPORARY_ARTIFACT_DIR`, Python 3.12.16. The actual complete source ZIP was 120,706,746 bytes and 2,989 members, SHA-256 `dc99974db531e8d90f934babd46ea564a4499f972e137cadd9c934760f217455`; its selected `install.py` SHA-256 was `587bca52fa7fb5af231ead90417d3d3de98133188f94db7cf60906248817f499`. The complete ZIP's integrity check (`zipfile.ZipFile.testzip()`) passed.

Extracted the literal verified ZIP loader from the current installation guide, invoked it with the exact actual asset path and digest, `setup --scope custom --prefix DISPOSABLE_PREFIX --disktest-shell both --bashrc DISPOSABLE_BASHRC --zshrc DISPOSABLE_ZSHRC --json`, then repeated with `--apply`. The temporary fixture set its own HOME, configuration and state locations and placed the managed bin directory on its child PATH; no real account shell profile or installation destination was changed. The fixture independently checked the staged installer hash and unrelated sentinel after every action, the restored entry bytes, and both shell startup files after uninstall. The actual commands/results (all exit 0):

| Journey | Actual outcome |
| --- | --- |
| Complete verified ZIP setup preview | `preview`; prefix absent |
| Complete verified ZIP setup apply | `committed`; version 0.9.0-rc.9 |
| Absolute managed `disktest --version` | `disktest 0.9.0-rc.9` |
| Isolated Bash activation and version | PASS |
| Isolated Zsh activation and version | PASS |
| Managed `doctor --smoke --json` | `observed`; actual executable version verified |
| Managed reinstall `--apply` | `unchanged`; verified version |
| Remove only disposable entry; managed repair `--source ACTUAL_ZIP --expected-sha256 ACTUAL_DIGEST --json` | `preview`; entry still absent |
| Same repair with `--apply` | `committed`; exact entry restored, verified version |
| Managed reset `--apply` | `unchanged`; existing default choices verified |
| Managed uninstall `--apply` | `committed`; version absent, both original shell files and unrelated evidence preserved |

This is an ordinary-user, controlled disposable actual-artifact and shell rehearsal. The administrator-owned lifecycle, integrated RC10 version and final package bytes, hosted independent validation, interrupted staging recovery, unassisted user, physical and company acceptance remain separate open gates.

## Additional red process-observation witness

Source under test remained `3bc54573f5f718f944d8c67cae89194343ff5460` with the new independent fixture `test_managed_waiting_process_is_observed_and_maintenance_deferred` overlaid. Command: `PYTHONPATH=tests python3 -B -m unittest -v test_rc10_installer.RC10InstallerTests.test_managed_waiting_process_is_observed_and_maintenance_deferred`. The fixture launches a harmless installed version stub, waits for its confirmed ready output, then checks the read-only manager's process observation and intended maintenance refusal before terminating only that owned fixture. Baseline exit 1 after 0.343 s: a known running managed fixture was missing from `managed_process_observation`. Improve the existing path-based observation, retain bounds, recheck at apply and continue describing it as limited visible command-line evidence rather than exclusive-use authority.

## Explicit modified-file repair witness

Unchanged implementation from `3bc54573f5f718f944d8c67cae89194343ff5460`, with the new `test_explicit_modified_repair_retains_exact_before_image` test overlaid. The selected known original bytes, intentional benign local annotation and expected before/after digests are independently specified. `PYTHONPATH=tests python3 -B -m unittest -v test_rc10_installer.RC10InstallerTests.test_explicit_modified_repair_retains_exact_before_image` failed in 0.205 s (exit 1, unavailable explicit `--replace-modified` option). Keep default repair refusal for changed content. If an operator deliberately selects exact original source and this option, verify preview and apply against the recorded identity and retain the local modified bytes in the installation transaction. External or unidentified material remains out of scope.
