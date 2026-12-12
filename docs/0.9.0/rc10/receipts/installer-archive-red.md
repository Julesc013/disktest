# RC10 installer archive and history witnesses

Source under test: the local corrected lifecycle commit `5726e8d8ce63a27c3702567bfdb2891ccc8a18a5` (tree includes the earlier verified red witness). Run `PYTHONPATH=tests python3 -B -m unittest -v test_rc10_installer` on Python 3.12.16. The archive fixture independently builds a small one-root complete ZIP and checksum manifest with a harmless version-only application. The history fixture creates and rolls back a transaction only inside its disposable test directory.

Eleven methods ran in 3.234 s; eight passed and three failed. The missing local ZIP digest was incorrectly accepted as an executable-source preview (exit 0), the guide did not contain the tested independently selected digest loader, and the explicit purge action was unavailable. The existing seven lifecycle methods remained passing. The control that attempted purge on current committed or unknown-member history also passed conservatively because the action was unavailable. No physical device or actual host installation was accessed.

Next require the independent digest for archives, provide one tested documented bootstrap command, and allow explicit purge only for the selected fully rolled-back installation transaction with all expected owned images unchanged. Keep active/committed history, unknown members and runtime evidence untouched.
