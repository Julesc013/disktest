# Recovery

## Which recovery path applies?

| Event | Action |
| --- | --- |
| Launched an old version | Use a fresh [local file](INSTALLATION.md) and check `--version`. The new application never imports a previous order. |
| Declined Start | Review the named target and plan from the beginning. |
| Named unmount failed | Close actual users of the data volume. Check whether earlier approved mounts were released. DiskTest never force-detaches a busy mount. |
| Operation still active | Use [status, Skip or End](RUN_RECOVERY.md) and wait for settlement. |
| Connection lost, process killed or unexpected layout | Treat the device as unfinished. Keep logs, isolate the device, establish that no writer survives and inspect identity and current state without destructive work. No saved approval, automatic repair or inferred partial coverage. |
| Identity no longer matches | Stop. Reconcile the physical unit independently before considering a new order. |
| No usable health | Check permissions and tools and the specific provider error. A technician may continue after an explicit warning only if the device is otherwise eligible. |

A loose copy can inspect a damaged installation without running it. See [software recovery and removal](INSTALLATION.md#recovery-and-removal). Do not use software recovery to infer what a terminated order wrote. For old managed installations use the documentation at the matching historical tag.

[Current operator guide](../README.md) · [Earlier guide through RC23](https://github.com/Julesc013/disktest/blob/v0.9.0-rc.23/docs/RECOVERY.md)
