# RC10 W6 path editor: implemented and locally verified

Source dependency: state milestone `7d9b94c51b3e1b7b3019f349173651e90c940e65`; failing fixture checkpoint `625481cb3c15253f7b35152ae8b69807e0272131`. The remote red checkpoint was verified before runtime edits. This is synthetic/software evidence; no physical drive, hardware pilot or workshop operator acceptance.

- Review > Options > Display and recording > Evidence destinations retains existing numbered rows. The new submenu shows all four independent typed preferences. Enter retains the selected value; `default` restores the built-in setting; Back leaves it unchanged. Setting a suggested directory creates no file, grants no write authority and does not enable optional activity/report output.
- A private Debug journal already established for this invocation cannot be relocated through the editor. It is visibly marked next-invocation-only; changing it requires the CLI flag or saved preferences before opening the next invocation journal. Existing explicit activity/report files are not silently replaced. Actual opening and backing validation remain the owning storage/admission path's responsibility.
- Review shows a compact built-in recording summary, and a four-role `Recording destinations` group for custom paths or explicit files. Verbose includes the four directory proposals for built-in settings. Current active file overrides the future directory suggestion. No extra native commands or destination opens are performed by the review. The directory selection is not a backing proof.
- Adapt the historical complete canonical setting registry to cover the four new data-only fields, rather than weakening its exact coverage assertion.

## Local tests

`PYTHONPATH=tests python3 -B -m unittest -v test_rc10_path_editor test_rc5_selection_origins test_settings_083 test_review_ui_051 test_rc5_review_options_finishing test_ui_09 test_cli_logging_05 test_startup_082`: **126 passed** in 16.478 s, including 7 path editor methods and an actual controlling PTY line-mode/dumb/58-column invalid-relative-path then default-reset round trip. The PTY restored terminal state; resulting activity level remained None and destructive approval False. After the final compact built-in summary addition: `test_rc10_path_editor test_rc5_selection_origins test_startup_082`: **23 passed** in 0.511 s. See the red receipt for the four originally failing behaviors.

Final exact integrated runtime captures must include this additive submenu and the review summary, in addition to the pre-existing screen/route map. This receipt does not claim closure of screen, installed-package, full regression, physical or operator qualification gates.
