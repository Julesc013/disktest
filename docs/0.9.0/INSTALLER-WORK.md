# Installer implementation checkpoint

## Recoverable transaction foundation

Prepared from dev 0a8ab9d6a70782a44150c9038ddf9b0e849f4777. The root installer worktree is independent of runtime/UI work. The installer is not yet a complete user-facing product at this checkpoint.

The transaction layer stages exact before/after bytes, records a durable journal before destination replacement, locks each prefix, and verifies expected destination hashes. File replacements are individually atomic. A multi-file installation is a recoverable sequence, not one atomic operation. Rollback restores only unchanged managed results; concurrent edits remain intact and retain a conflict record. A completed journal with a stale active pointer is finalized without undoing the installation. An unrelated pending transaction cannot be cleared by rolling back an older one.

Validation: `python3 -B -m unittest discover -s tests -p test_install_090.py -v`, CPython 3.12.16, nine methods passed in 0.073 seconds with no skips. This includes actual child-process loss after replacement and recovery in another process, exception injection, concurrent-prefix locking, exact byte/mode restoration, rollback conflicts, changed destinations and symlink rejection. All mutations used temporary prefixes; no host startup file or installed tool was modified.

Next: product manifests, versioned staging/activation, independent uninstall, literal executable wrappers, portable relocation, explicit Bash/Zsh hooks and offline/exact-release acquisition. Frozen companion bytes remain unchanged.

## Product planning and activation

Independent manifests, staged complete versions, prefix-relative executable entry points, per-product shell blocks and uninstall are implemented. Local/exact-tag package acquisition validates selected identities before installation. Existing external providers and managed local edits are preserved. Companion installation retains the original archive and all 30 members, with support outside the frozen directory. Explicit no-inventory applies to generated hooks as well as executable launch. Shell data is quoted once and substituted without recursively interpreting path contents.

Validation: 22 installer methods pass (0.892 seconds) and seven companion methods pass (0.859 seconds), CPython 3.12.16, no errors/skips. Actual Bash and Zsh calls preserve literal arguments/status, unmanaged functions and reload behavior; actual installed executables work after a quoted/Unicode prefix relocation. The companion help test initially used an unsupported invented --auto-version option; inspection corrected the test to its authentic --auto-help interface without modifying any companion byte. Native --version remains native passthrough. Runtime-agent review is separately correcting launcher lexical-symlink trust and stable process signalling. Real interactive shell-provider adoption, cancellation and the final interpreter/package matrix remain pending; these results do not close R3-15/16 by themselves.
