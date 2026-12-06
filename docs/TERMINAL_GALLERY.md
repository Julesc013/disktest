# DiskTest 0.9.0 RC 4 terminal gallery

Every frame comes from an actual DiskTest process driven through a Linux terminal or a redirected descriptor. The hardware backend is synthetic. The complete matrix records 75 journeys, including the separately identified 0.8.1 comparison. The manifest records the exact image and prompt counts, runtime hashes, arguments, terminal sizes, responses, viewport bytes and PNG digests. [Browse all captures](images/index.html) · [Capture manifest](images/startup-manifest.json)

**Evidence identity:** this retained gallery is the published RC4 capture, not later dev runtime. Four runtime modules changed after RC4. The RC5 planning audit captured seven current-dev synthetic journeys and identified one first-match settings screenshot label error. Use [the intake observation](0.9.0/rc5/receipts/gallery-intake.json), [UX report](0.9.0/rc5/UX-AND-DOCUMENTATION.md) and [82-state acceptance register](0.9.0/rc5/screens.csv) for the planned complete replacement. The old RC4 gallery remains immutable in the published source, with its original evidence boundaries; the replacement must be verified against exact RC5 bytes. Neither gallery is an unassisted operator trial.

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

From a full Git checkout with Python, Pillow, DejaVu fonts and the retained 0.8.1 baseline commit available, run the following command. It uses synthetic scenarios throughout.

```sh
python3 -B tools/capture_startup.py --baseline --output /tmp/disktest-rc4-gallery
```

Current captures verify against the complete authored runtime. The baseline capture verifies against its own pinned commit. Earlier gallery reviews and timings belong to their original versions. [RC 3 gallery](https://github.com/Julesc013/disktest/blob/v0.9.0-rc.3/docs/TERMINAL_GALLERY.md) · [Current qualification](0.9.0/QUALIFICATION-STATUS.md)
