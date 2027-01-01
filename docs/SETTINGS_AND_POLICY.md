# Order inputs and workshop policy

The RC26 application accepts a typed device, `--device`, `--inspect`, `--mode read|zero`, `--log-dir` and `--version`. There is one transcript. Old preferences, installed launchers, site files and past orders do not authorise a new test.

The [policy module](../source/disktest/policy.py) holds named defaults. An entered order brand matching EMC, 3PAR or SUN after trimming and case normalisation requires specialist handling. A detected model containing those characters does not impose that classification. HP and HPE follow the ordinary route. Optional site rows are empty in the shipped source. Only a rule explicitly marked overridable can accept a recorded exception. Editing or changing targets requires a new decision. No rules editor is included.

## What can change during RC26

| Point | Available now | Limit |
| --- | --- | --- |
| Launch | Type the device, supply a positional name or use `--device`. Choose `--inspect`, `--log-dir` or a long operation with `--mode`. | No configuration file is loaded. Command-line choices apply to this invocation. |
| Intake | Enter Quality Order and order brand, choose human export. A known HDD defaults to Zero, a known SSD to Read. Unknown media ask for a mode unless supplied. | Both orders erase data. Use inspection for information only. There is no menu or arbitrary step editor. |
| Review | Y or Yes starts. Enter, N or No declines. E or Edit asks the order questions again. A or Another abandons this draft and closes its journal. It clears the target and returns to device input. Launch options such as `--mode` and `--log-dir` survive. | Editing does not offer a new mode for a known medium. Relaunch with the intended mode before Start if necessary. |
| Running | Ctrl+C opens status. R or Enter resumes, S requests the offered Skip and E requests early assessment after settlement. Submit choices with Enter. | The first long Skip defers, the second omits the remainder. Required or settled work cannot be skipped. An active operation may still be settling. |

## Proposed order and preference controls

**RC27 input contract.** No saved settings are needed to start. Use the table by default for an interactive invocation without a device. Explicit names skip discovery. H changes this view only and never grants test access. See [interaction](0.9.0/rc14/WORKSHOP.md#later-table). Use `C Change drive` before Start and keep A or Another as a compatibility alias. Ctrl+C cancels before Start. Do not assign a second meaning to it in the same context. After approval there is one order and one exit. Keep using separate terminals and independent targets for simultaneous work. No scheduler, target list or background loop.

**First, fix one real gap.** Use [the procedure itself](0.9.0/rc14/WORKSHOP.md#inline-procedure-review) to edit just the chosen field. Keep other values as visible defaults for the same device. Plain terminals retain an explicit Edit prompt. Offer the same Read and Zero choices regardless of where the current mode came from. Show the effect of the changed value before a fresh default-No Start. Re-evaluate rules and exceptions. Another device clears the draft and per-device approvals. Preserve an explicit invocation-wide mode only if it is shown again. Avoid additional questions on the unchanged path. Do not accept a pasted sequence of choices as approval.

**Then allow a small presentation choice when needed.** Begin with automatic or plain formatting and live or final-only progress if the bench requires them. Keep screen and optional human file on one formatter. The debug record retains the full command evidence. The output device can always force plain text. A preference cannot enable terminal escapes in a file, silence warnings or enable Start.

**Persistence needs its own use case.** Only if a repeated operator choice warrants it, consider one explicit local `--config PATH` using the supported Python standard library TOML reader. Bound the file size. Validate names, types and supported values before use. Reject unknown keys with the location and expected form. Show effective values and their origin. Precedence for optional defaults runs from built-in to trusted local preferences to explicit CLI to reviewed session edits. Keep site restrictions separate and apply them after resolution. A missing optional preference may use the default. An explicitly requested bad file or a required but unreadable policy cannot silently disappear. Do not search arbitrary working directories during elevated execution.

Never store a selected disk, approval, automatic unmount, command string, shell fragment, override, skip, prior result or write entitlement as a preference. Keep step dependencies in code. If procedure choices become necessary, expose reviewed named options with known effects through the same resolver. Keep the independent [software controls](INSTALLATION.md) outside this model.

## Private output

Keep the session outside the selected storage. The diagnostic record is private. The optional human log reproduces the durable screen lines. The [renderer](../source/disktest/output.py) uses bold headings, cyan actions, green confirmations, amber warnings and red errors when standard output is a terminal, `TERM` is different from `dumb` and `NO_COLOR` is unset or empty. A pipe or redirected output receives plain text. A nonempty `NO_COLOR` value disables decoration, including bold.

For a readable screen and a plain file from the same session, run directly in the terminal and answer Yes to `Save human log`. Live dd progress replaces a single line on a terminal. The file keeps the durable result and warnings. Inspect the printed session path and retain the scrollback if saving fails.

## What preferences cannot change

Active system storage, active swap, current ownership, expected effects, sufficient evidence and explicit approval remain mandatory. There is no destructive force flag, automatic discard, low-level conversion or firmware command. [Future work](../TODO.md#later-work) includes presentation settings and site policy files.

[Current operator guide](../README.md) · [Earlier guide through RC23](https://github.com/Julesc013/disktest/blob/v0.9.0-rc.23/docs/SETTINGS_AND_POLICY.md)
