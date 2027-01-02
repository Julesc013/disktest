# Order inputs and workshop policy

RC28 accepts a positional disk, `--device`, `--inspect`, `--mode read|zero`, `--display-width COLUMNS`, `--log-dir` and `--version`. There is one display, optional test log and a private debug journal. The picker appears without a device on a capable terminal. Typed arguments bypass discovery.

The [policy module](../source/disktest/policy.py) holds named defaults. The entered order brands EMC, 3PAR and SUN require specialist handling. A detected model alone does not impose that classification. HP and HPE follow the ordinary route. Optional site rows are empty in the shipped source. Only a rule explicitly marked overridable can accept a recorded exception. There is no preference file or rules editor.

## What can change during RC28

| Point | Available now | Limit |
| --- | --- | --- |
| Launch | Select inspection, log directory, width cap and optional mode. H reveals mounted disks and other hidden entries. | No saved defaults. Named devices and menu choices share intake. |
| Intake | Enter Quality Order and brand and review the proposed test log path. Enter saves, N declines. A known HDD defaults to Zero, a known SSD to Read. | Unknown media require a mode. Both orders erase data. |
| Review | Use Up and Down, Enter to replace text, Escape to cancel the edit and Left or Right to switch test logging or the long operation. S returns to Start. | Accepted revisions clear earlier policy exceptions and missing-health decisions. The plain route uses E to re-enter fields. Choose a different mode there by relaunching with `--mode`. |
| Start | Type Y or Yes and press Enter on Start. Enter alone declines. C changes drives and closes the draft session. | One approval per order. Recheck every named mount and the target serial. |
| Running | Ctrl+C opens status. Enter or R resumes, S requests the offered Skip and E requests early assessment after settlement. | The first long Skip defers, the second omits. Required observations and settled work cannot be skipped. |

## Display width

Use automatic width or cap the application with `--display-width 100`. The minimum cap is 52. The terminal reserves a column for wrapping. At narrower physical widths the name prompt replaces the picker. Columns keep their relative order and grow in groups. The final picker window in `order.log` uses a separate 80-column budget. The selected disk’s full identity and mount paths remain available even when a table field ends in a tilde. Test log and display settings never change the procedure.

## Future preference controls

The [review](0.9.0/rc14/WORKSHOP.md#inline-procedure-review) shares terminal mechanics with selection. Keep workshop policy outside the renderer. Accessibility or display preferences must preserve all warnings, effects and approval. Never carry selection, approval or an earlier waiver into a new order.

**Persistence needs its own use case.** Only if a repeated operator choice warrants it, consider one explicit local `--config PATH` using the supported Python standard library TOML reader. Bound the file size. Validate names, types and supported values before use. Reject unknown keys with the location and expected form. Show effective values and their origin. Precedence for optional defaults runs from built-in to trusted local preferences to explicit CLI to reviewed session edits. Keep site restrictions separate and apply them after resolution. A missing optional preference may use the default. An explicitly requested bad file or a required but unreadable policy cannot silently disappear. Do not search arbitrary working directories during elevated execution.

Never store a selected disk, approval, automatic unmount, command string, shell fragment, override, skip, prior result or write entitlement as a preference. Keep step dependencies in code. If procedure choices become necessary, expose reviewed named options with known effects through the same resolver. Keep the independent [software controls](INSTALLATION.md) outside this model.

## Private output

Keep the session outside the selected storage. The diagnostic record is private. The test log retains the durable observations at 80 columns. The picker uses the same observations, window and selection, formatted once at exit. The [renderer](../source/disktest/output.py) uses bold headings, cyan actions, green confirmations, amber warnings and red errors when standard output is a terminal, `TERM` is different from `dumb` and `NO_COLOR` is unset or empty. A pipe or redirected output receives plain text. A nonempty `NO_COLOR` value disables decoration, including bold.

For a readable screen and a plain file from the same session, run directly in the terminal and press Enter at `Save test log [Y/n]`. Live dd progress replaces a single line on a terminal. The file keeps the durable result and warnings. Inspect the printed session path and retain the scrollback if saving fails.

## What preferences cannot change

Active system storage, active swap, current ownership, expected effects, sufficient evidence and explicit approval remain mandatory. There is no destructive force flag, automatic discard, low-level conversion or firmware command. [Future work](../TODO.md#later-work) includes presentation settings and site policy files.

[Current operator guide](../README.md) · [Earlier guide through RC23](https://github.com/Julesc013/disktest/blob/v0.9.0-rc.23/docs/SETTINGS_AND_POLICY.md)
