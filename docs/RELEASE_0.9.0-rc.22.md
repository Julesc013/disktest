DiskTest now shows detected data drives before deciding whether they can enter a qualification order. This Linux prerelease is for supervised trials. Hardware qualification remains outstanding.

## Start with one disk

Run `python3 -IBS DiskTest-0.9.0-rc.22.pyz --device sdb` as your normal Linux user. Substitute the actual whole disk name. Temporary physical use requires sudo, internet access and an executable temporary location. For an installed system copy use `sudo disktest /dev/sdb` or `sudo disktest --device sdb`. The name only requests selection.

**Confirm the serial number and capacity before Start. Use disposable targets only. Even Read and Extended SMART orders can overwrite samples.**

## Drive selection

Recognised SAS controllers come first and USB comes last. Choose by number, name or arrows. Press H to reveal protected rows without renumbering the existing list. Select a row to see its status. Setup opens initiator confirmation. A failed station scan still blocks orders.

Where offered, type `health` for SMART information or `read` for an ungraded sequential read on an unmounted Inspect disk. These diagnostics do not write samples. Neither bypasses qualification checks. Mounted and active system drives are protected. No automatic unmount is performed.

## Validation

Focused software and packaging checks only. See VALIDATION.json for independent reviews and limits. The full stable matrix, technician sudo session and physical media tests remain outstanding.
