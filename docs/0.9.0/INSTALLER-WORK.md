# Installer implementation checkpoint

## Recoverable transaction foundation

Prepared from dev 0a8ab9d6a70782a44150c9038ddf9b0e849f4777. The root installer worktree is independent of runtime/UI work. The installer is not yet a complete user-facing product at this checkpoint.

The transaction layer stages exact before/after bytes, records a durable journal before destination replacement, locks each prefix, and verifies expected destination hashes. File replacements are individually atomic. A multi-file installation is a recoverable sequence, not one atomic operation. Rollback restores only unchanged managed results; concurrent edits remain intact and retain a conflict record. A completed journal with a stale active pointer is finalized without undoing the installation. An unrelated pending transaction cannot be cleared by rolling back an older one.

Validation: `python3 -B -m unittest discover -s tests -p test_install_090.py -v`, CPython 3.12.16, nine methods passed in 0.073 seconds with no skips. This includes actual child-process loss after replacement and recovery in another process, exception injection, concurrent-prefix locking, exact byte/mode restoration, rollback conflicts, changed destinations and symlink rejection. All mutations used temporary prefixes; no host startup file or installed tool was modified.

Next: product manifests, versioned staging/activation, independent uninstall, literal executable wrappers, portable relocation, explicit Bash/Zsh hooks and offline/exact-release acquisition. Frozen companion bytes remain unchanged.
