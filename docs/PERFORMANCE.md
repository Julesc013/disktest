# Software qualification and progress

## Read the progress display

Inspect confirmed bytes and the current operation. A submitted transfer is still pending until its result is known. Verify has separate write and comparison passes. A barrier, a health check or an active firmware test can take time without moving the byte counter. Use [the order controls](RUN_RECOVERY.md) to see the reason for a delay.

A service time measured on a private file, a virtual machine or a simulated clock cannot predict a physical disk's completion time. Use observations from the current drive and connection. Record the operation, confirmed bytes, elapsed time, outstanding effects and any retries when investigating a slow run.

## Software environments

The [qualification matrix](../tools/validation_lanes.py) specifies the environments to exercise. Check `VALIDATION.json` for the observed versions and completed checks on the selected release.

| Group | Configured coverage |
| --- | --- |
| Python | CPython 3.8 through 3.15, plus a separate experimental 3.16 preview. |
| Linux userspace | Debian 12 and 13, Ubuntu 24.04, Arch, Fedora 44, Rocky Linux 9 and 10, Alpine 3.23, SystemRescue 13.03 and Red Hat UBI 8, 9 and 10. |
| Virtual station | Booted Linux guests with simulated controllers. The checks cover installed orders, recovery and transport observations. |

The userspace runs exercise different packages and interpreter environments. See the selected release evidence for reduced tool coverage. Neither a container nor a guest qualifies the operator's actual controller.

## What the checks establish

| Check | What it can show |
| --- | --- |
| Scripted observations and clocks | Scheduling, partial work, retry decisions, error handling and assessment under known conditions. |
| Disposable regular files | Independently readable contents, transfer boundaries, comparison and journal replay on that host. |
| Interpreter and Linux userspace matrix | Startup, fictional procedures, package behaviour and report verification in the listed environments. A container shares its host kernel. |
| Booted Linux guests | The installed command, simulated controllers, process separation, interruption and recovery under a guest kernel. |
| Concurrent terminal sessions | Responsiveness, separation of orders and output behaviour on the measured station. |
| Published downloads | Integrity and behaviour of the specific delivered files when checked against their release evidence. |

Check the [qualification status](0.9.0/QUALIFICATION-STATUS.md) and the selected release's `VALIDATION.json` for measured revisions and results. Use [the engineering record](WORK_0.9.0.md) for named earlier experiments and [the terminal gallery](TERMINAL_GALLERY.md) for screen coverage. Historical numbers belong to their named sources.

See [physical evaluation](PHYSICAL_QUALIFICATION.md) for the evidence needed from actual drives, firmware and controllers.
