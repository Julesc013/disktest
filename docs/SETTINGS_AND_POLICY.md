# Preferences and order limits

From the extracted program as an ordinary user, inspect the current settings and preview edits before saving.

```sh
python3 -IBS run.py --settings
python3 -IBS run.py --settings --help
python3 -IBS run.py --settings --edit --preview
```

To save, omit `--preview` and use Apply. Use Up and Down to choose a field, Left and Right to change a choice and Enter to edit a path. The [order and brand controls](../source/disktest/README.md#order-and-brand-defaults) govern the initial text and how blank entries are handled. The default editable prefix is `QO`. Check the actual order before approval.

## Private output

The default settings file is `~/.config/disktest/preferences.json`. XDG paths and installation scope can change the location. Compare the [example preferences](../examples/disktest/preferences.example.json) with the active values. Keep screen detail, optional operator recording, reports and automatic diagnostics distinct. Use the [output guide](../source/disktest/README.md#settings-and-private-output) when relocating a directory. Keep all output private and off the target.

## What preferences cannot change

The [workshop defaults](../source/disktest/workshop.json) resolve against the selected geometry. The [resolved policy example](../examples/disktest/policy.example.json) uses a fictional 32-block device with 512-byte blocks. Its numeric allowances apply to that example only. It is not a station configuration file.

| Rule | Default |
| --- | --- |
| HDD | Zero pass with a separate sample allowance. A supported firmware long test may be offered. |
| Supported SAS SSD | Read with a separate sample allowance. The default profile has no whole-drive write allowance. |
| SSD wear | Warn at 50% used and reject at 100% used. Check a minimum remaining spare share of 10% independently. |
| Temperature | Advisory alone under the defaults. |
| Approval | Specific to the current target, order, effects and end state. No preference saves consent. |

[Long operations](SURFACE.md) · [Supported paths](SUPPORT_MATRIX.md) · [Operator guides](README.md)
