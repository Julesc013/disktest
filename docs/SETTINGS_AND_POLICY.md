# Order inputs and workshop policy

RC25 accepts a typed device, `--device`, `--inspect`, `--mode read|zero`, `--log-dir` and `--version`. There is one transcript. Old preferences, installed launchers, site files and past orders do not authorise a new test.

The [policy module](../source/disktest/policy.py) holds named defaults. An entered order brand matching EMC, 3PAR or SUN after trimming and case normalisation requires specialist handling. A detected model containing those characters does not impose that classification. HP and HPE follow the ordinary route. Optional site rows are empty in the shipped source. Only a rule explicitly marked overridable can accept a recorded exception. Editing or changing targets requires a new decision. No rules editor is included.

## Private output

Keep the session outside the selected storage. The diagnostic record is private. The optional human log reproduces the durable screen lines. `NO_COLOR=1` in the process environment disables decoration.

## What preferences cannot change

Active system storage, active swap, current ownership, expected effects, sufficient evidence and explicit approval remain mandatory. There is no destructive force flag, automatic discard, low-level conversion or firmware command. [Future work](../TODO.md#later-work) includes presentation settings and site policy files.

[Current operator guide](../README.md) · [Earlier guide through RC23](https://github.com/Julesc013/disktest/blob/v0.9.0-rc.23/docs/SETTINGS_AND_POLICY.md)
