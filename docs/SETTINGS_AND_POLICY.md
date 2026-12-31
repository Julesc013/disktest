# Order inputs and workshop policy

The RC26 application accepts a typed device, `--device`, `--inspect`, `--mode read|zero`, `--log-dir` and `--version`. There is one transcript. Old preferences, installed launchers, site files and past orders do not authorise a new test.

The [policy module](../source/disktest/policy.py) holds named defaults. An entered order brand matching EMC, 3PAR or SUN after trimming and case normalisation requires specialist handling. A detected model containing those characters does not impose that classification. HP and HPE follow the ordinary route. Optional site rows are empty in the shipped source. Only a rule explicitly marked overridable can accept a recorded exception. Editing or changing targets requires a new decision. No rules editor is included.

## Private output

Keep the session outside the selected storage. The diagnostic record is private. The optional human log reproduces the durable screen lines. The [renderer](../source/disktest/output.py) uses bold headings, cyan actions, green confirmations, amber warnings and red errors when standard output is a terminal, `TERM` is different from `dumb` and `NO_COLOR` is unset or empty. A pipe or redirected output receives plain text. A nonempty `NO_COLOR` value disables decoration, including bold.

For a readable screen and a plain file from the same session, run directly in the terminal and answer Yes to `Save human log`. Live dd progress replaces a single line on a terminal. The file keeps the durable result and warnings. Inspect the printed session path and retain the scrollback if saving fails.

## What preferences cannot change

Active system storage, active swap, current ownership, expected effects, sufficient evidence and explicit approval remain mandatory. There is no destructive force flag, automatic discard, low-level conversion or firmware command. [Future work](../TODO.md#later-work) includes presentation settings and site policy files.

[Current operator guide](../README.md) · [Earlier guide through RC23](https://github.com/Julesc013/disktest/blob/v0.9.0-rc.23/docs/SETTINGS_AND_POLICY.md)
