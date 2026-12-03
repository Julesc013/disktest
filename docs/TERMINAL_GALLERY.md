# Terminal output and visual verification

These are screenshots of **actual DiskTest processes using synthetic hardware**.
They are rendered from captured terminal bytes, not illustrative layouts. No
physical drive was qualified by these sessions.

The [capture manifest](images/startup-manifest.json) records the executable and
generator hashes, session arguments, terminal dimensions, responses, transcript
hashes, viewport offsets and PNG sizes. The current matrix contains **39 sessions,
75 images and 217 actual prompt interactions**, including a separately identified
authentic 0.8.1 comparison. All retained layouts were visually inspected.

## Main workflow

### Optional settings — 80 × 24

Group headings are separate from editable numbers. `0`/Enter returns to the plan;
choosing a setting changes only that field or opens its focused submenu.
The SSD discard entry is omitted for HDD and restricted procedures; the other
setting numbers stay stable across devices.

![Optional settings](images/settings-80x24.png)

### Procedure — 80 × 50

The target, destructive effect, required stages and coverage remain visible.
Planned work is distinguished from evidence already obtained.

![HDD procedure](images/hdd-80x50-plan.png)

### Work-order check — 80 × 50

The confirmation retains separate order, part, system and coverage checks.
Start remains a later deliberate decision.

![Work-order check](images/hdd-80x50-work-order.png)

## Additional views

| View | Actual capture |
| --- | --- |
| Narrow settings | [40 × 24](images/settings-40x24.png) |
| Narrow plan, with required markers attached | [40 × 50](images/hdd-40x50-plan.png) |
| Timing and diagnostic limits | [Timing submenu](images/settings-controls-timing.png) |
| SSD engine and queue depth | [Read-performance submenu](images/settings-ssd-performance-performance.png) |
| Individual operations | [Step editor](images/review-routes-edit.png) |
| Exact planned commands | [Command review](images/review-routes-commands.png) |
| SSD work-order review | [SSD review](images/ssd-80x50-work-order.png) |
| Explicit scoped exception | [Reference and serial confirmation](images/scoped-exception-exception-confirmation.png) |
| Optional log destination | [Logging prompt](images/logging-opt-in-log-destination.png) |
| Successful HDD conclusion | [HDD conclusion](images/hdd-80x50-conclusion.png) |
| Successful SSD conclusion | [SSD conclusion](images/ssd-80x50-conclusion.png) |
| Relevant connection fault | [Connection hold](images/path-error-conclusion.png) |
| Incomplete persistence | [Persistence hold](images/persistence-error-conclusion.png) |
| Specialist handoff | [EMC diagnostic conclusion](images/emc-conclusion.png) |
| Plain/dumb terminal | [40 × 25](images/dumb-40x25-settings.png) |
| No-color output | [80 × 50](images/no-color-80x50-plan.png) |
| Resized terminal | [Settings after resize](images/resize-settings.png) |
| Wider terminal | [120-column plan](images/ssd-120x50-plan.png), [160-column plan](images/ssd-160x50-plan.png) |
| Authentic historical comparison | [0.8.1 plan](images/baseline-081-hdd-80x50-plan.png), [0.8.1 settings](images/baseline-081-hdd-80x50-settings.png) |

The full offline gallery is `docs/images/index.html` in the Python release ZIP.
It links every retained viewport and complete printable/ANSI transcript. On GitHub,
the [gallery source](images/index.html) and [image directory](images/) are also
available.

## Measured startup transcript

At 80 × 50, through the first Start prompt, including the normal optional-logging
question:

| Session | Emitted lines | Prompts |
| --- | ---: | ---: |
| Authentic 0.8.1 HDD | 94 | 6 |
| Current 0.8.3 HDD | 66 | 6 |
| Current 0.8.3 SSD | 70 | 6 |

The HDD path emits 28 fewer lines while retaining all six decisions. This measures
these captured journeys; it is not a promise that every device or diagnostic path
produces the same line count.

## Reproduce

From a development checkout with the documented preview dependencies and the
recorded historical Git objects:

```sh
python3 -B tools/capture_startup.py --baseline
python3 -B tools/verify_release08.py --root . --output evidence/capture-verification.json
```

The verifier rejects stale source/generator hashes, altered transcripts or images,
misbound viewports and missing gallery coverage. A historical screenshot is never
treated as a current-source screenshot. Retain the full transcript when a viewport
starts partway through a longer section.
