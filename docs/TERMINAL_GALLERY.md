# DiskTest terminal gallery

Every frame comes from an actual DiskTest process or managed disposable-file
fixture driven through a Linux terminal. The canonical procedure hardware is
synthetic. The native-control supplement uses actual GNU dd/Python processes and
owned regular files, never disk devices.

The canonical, native-control and delivery/provider manifests retain exact
runtime/generator identity, arguments, dimensions, responses, raw/printable
buffers, viewport text and PNG hashes. The integrated runtime
`963589403b0ebca4851e8ba1e1b01b538cab3becdf1ccc5fe2c7b784c4067124`
has 128 startup sessions (408 images, 1,162 prompts), 19 control sessions
(44 images) and 135 delivery/provider sessions (218 images).
Earlier manifests and frames remain at their original Git commits.

[Browse procedure captures](images/index.html) ·
[Canonical manifest](images/startup-manifest.json) ·
[Browse native controls](0.9.0/rc5/control-gallery/index.html) ·
[Control manifest](0.9.0/rc5/control-gallery/control-manifest.json) ·
[Route manifest](0.9.0/rc5/route-gallery/route-manifest.json)

**Evidence boundary:** see the [live checkpoint](WORK_0.9.0.md) for the current
source-bound qualification and any outstanding failed or unreviewed routes.
The executable [screen-by-screen evidence map](0.9.0/rc5/screen-evidence.json)
links all 82 registered IDs to actual cases, frames and semantic assertions. Native platform/refusal and administrator-scope variants have separate actual command receipts in the current review. A complete generator invocation
or an image count does not prove every registered variant. Screenshots and
fixture interactions do not substitute for unassisted operators or actual
hardware qualification. Historical galleries stay available at their original
Git commits and releases.

## Corrected procedure and actual controls

| Decision or observation | Actual retained frame |
| --- | --- |
| HP/HPE full-read default with metadata/sample effects visible | [HP default plan](images/hpe-plan.png) |
| Required HP/HPE full zero plus independent comparison | [Required-zero plan](images/hpe-required-full-write-plan.png) |
| Specialist local read, with intended-system acceptance outstanding | [EMC read conclusion](images/emc-read-conclusion.png) · [3PAR read conclusion](images/3par-read-conclusion.png) |
| Required specialist mutation remains unmet | [3PAR required-write hold](images/3par-conclusion.png) |
| Last reported byte count survives a quiet interval | [Stalled native read](0.9.0/rc5/control-gallery/native-stalled-dd-80x40-stalled.png) |
| Ctrl+C shows observed userspace suspension and writer state | [Paused native read](0.9.0/rc5/control-gallery/native-stalled-dd-80x40-paused.png) |
| Quitting requires a separate default-No decision | [Protected quit](0.9.0/rc5/control-gallery/native-stalled-dd-80x40-quit.png) |
| Boundary worker continues while controls stay open | [Repeated Ctrl+C status](0.9.0/rc5/control-gallery/continuing-boundary-100x40-refreshed.png) |

The paused native-worker view is not an all-actor dashboard. Userspace suspension
does not establish that queued I/O or firmware is quiescent. In narrow live rows,
the retained count/state and no-increase age have priority; trailing freshness
fields can clip. The expanded control view wraps the detailed fields.
Some canonical fixtures explicitly choose no file recording to isolate the UI.
That choice does not change the unset 0.9 debug-log default.

## From setup to result

| Decision | Observed terminal |
| --- | --- |
| Choose where to record | [New journal destination](images/logging-opt-in-log-destination.png) · [Final synchronization](images/logging-opt-in-conclusion.png) |
| Verify the target | [HDD identity card](images/hdd-80x50-identity.png) · [Work-order questions](images/hdd-80x50-work-order.png) |
| Review and start | [Generated plan](images/hdd-80x50-plan.png) · [Start on an 80-column terminal](images/keyboard-80x24-start.png) |
| Adjust the plan | [Options](images/keyboard-80x24-options.png) · [Settings on a 40-column terminal](images/settings-40x24.png) |
| Respond to missing evidence | [Scoped continuation decision](images/diagnostic-exception-exception.png) · [Result with its limitation](images/diagnostic-exception-conclusion.png) |
| Interrupt or correct an entry | [Stage pause](images/step-pauses-step-pause.png) · [Line-mode retry](images/prompt-retries-line-options-retry.png) · [Keyboard retry](images/prompt-retries-keyboard-settings-retry.png) |
| Inspect a completed procedure | [HDD conclusion](images/hdd-80x50-conclusion.png) · [Full printable transcript](images/hdd-80x50.txt) |

## Compare the display levels

These results use the same synthetic persistence-failure scenario. The display changes the presentation. The missing durability evidence still affects the result.

| Display | Evidence from the actual session |
| --- | --- |
| Concise | [Result](images/output-concise-persistence-conclusion.png) · [Transcript](images/output-concise-persistence.txt) |
| Normal | [Result](images/output-normal-persistence-conclusion.png) · [Transcript](images/output-normal-persistence.txt) |
| Verbose | [Result](images/output-verbose-persistence-conclusion.png) · [Transcript](images/output-verbose-persistence.txt) |
| Debug | [JSONL viewport](images/output-debug-persistence-conclusion.png) · [Machine stdout](images/output-debug-persistence.ansi.txt) |

Debug machine stdout preserves each JSON event on one line. Interactive control uses a separate foreground terminal. Concise and normal activity files summarize events independently of the display. Verbose and debug activity files cover complete events during their active segment.

## Reproduce a capture

From a full Git checkout with Python, Pillow, DejaVu fonts and the retained 0.8.1 baseline commit available, run the following command. The first command uses synthetic hardware throughout; the second starts only its owned disposable regular-file/Python fixtures.

```sh
python3 -B tools/capture_startup.py --baseline --output /tmp/disktest-rc5-gallery
python3 -B tools/capture_control_rc5.py --output /tmp/disktest-rc5-control-gallery
```

Current captures verify against the complete authored runtime. The baseline capture verifies against its own pinned commit. Earlier gallery reviews and timings belong to their original versions. [RC 3 gallery](https://github.com/Julesc013/disktest/blob/v0.9.0-rc.3/docs/TERMINAL_GALLERY.md) · [Current qualification](0.9.0/QUALIFICATION-STATUS.md)
