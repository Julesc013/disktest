# Terminal output and visual verification

These are screenshots of **actual DiskTest processes using synthetic hardware**.
They are rendered from captured terminal bytes, not illustrative layouts. No
physical drive was qualified by these sessions.

The 0.8.5 matrix contains **60 sessions, 129 images and 378 actual prompt
interactions**, including a separately identified authentic 0.8.1 comparison.
The [capture manifest](images/startup-manifest.json) binds the runtime and generator
hashes, arguments, terminal dimensions, responses, complete transcripts, viewport
offsets and PNG files. The [visual review record](TERMINAL_REVIEW_0.8.5.json) records
the inspected images, transcript measurements, review method and limitations.
All 129 retained screenshots were visually inspected for this source revision.

## Main workflow

### Optional settings — 80 × 24

Settings are grouped by test coverage, run controls and output. `0` or Enter
returns to the plan. Choosing an entry changes that setting or opens its focused
submenu; binary questions use **Yes / No**, with the Enter default shown. The
SSD discard entry is omitted for HDD and restricted procedures, while other
setting numbers stay stable.

![Optional settings](images/settings-80x24.png)

### Procedure — 80 × 50

The plan identifies the target, destructive effect, selected stages and required
coverage. Planned work is not presented as completed evidence. A supported
extended self-test appears as a conditional stage when it is the fallback for
missing full host coverage.

![HDD procedure](images/hdd-80x50-plan.png)

### Work-order check — 80 × 50

The confirmation retains the order, part, system and coverage checks. It uses
Yes/No with default No; unresolved facts are not a third approval choice. Ordinary
Start remains a later deliberate decision.

![Work-order check](images/hdd-80x50-work-order.png)

## One scoped continuation decision

After the work-order check, an eligible continuation shows the **Issue**, what
the revised scope **Adds** or **Omits**, its retained **Result** limitation, the
**Target** and the effect on **Data**. **Yes** or `y` approves and starts that
displayed scope. There is no second risk acknowledgement, typed target phrase or
later Start prompt for the same accepted continuation.

**No, `n` or Enter grants no approval and opens “Quit this run?”** Quit also defaults
to No: No or Enter returns to the pending decision. Repeated Enter neither starts
work nor quits the session. The explicit `limited` action keeps the original
permitted scope and asks its ordinary Start question; it is not the meaning of No.

Missing required health evidence still prevents qualification after permitted
host work. A drive lock or other ineligible condition does not become overridable
through this interface.

| Decision exercised | Actual captures |
| --- | --- |
| Accept the eligible health-gap continuation with one `y` | [Scope and consequences](images/diagnostic-exception-exception.png), [result and next action](images/diagnostic-exception-conclusion.png) |
| Keep the complete decision visible at narrow widths | [60 × 30](images/diagnostic-exception-60x30-exception.png), [40 × 25](images/diagnostic-exception-narrow-exception.png) |
| Press Enter, then deliberately confirm quit | [Default decision](images/diagnostic-gap-default-exception.png), [Not started result](images/diagnostic-gap-default-conclusion.png) |
| Explicitly choose the original limited scope | [Scope](images/diagnostic-safe-limited-exception.png), [ordinary Start](images/diagnostic-safe-limited-start.png), [retained health gap](images/diagnostic-safe-limited-conclusion.png) |
| Continue after eligible diagnostic-command failures | [Scope](images/diagnostic-command-exception-exception.png), [remaining diagnostic gap](images/diagnostic-command-exception-conclusion.png) |
| Decline with `n`, then confirm quit | [Decision](images/diagnostic-exception-declined-exception.png), [result](images/diagnostic-exception-declined-conclusion.png) |
| Request quit with `q` at 40 × 25 | [Decision](images/diagnostic-exception-cancelled-exception.png), [quit and result](images/diagnostic-exception-cancelled-conclusion.png) |
| End input before approval | [Input-ended result](images/diagnostic-exception-eof-conclusion.png) |
| Approve destruction of eligible inactive-layout metadata | [Changed scope](images/scoped-exception-exception.png), [completed result](images/scoped-exception-conclusion.png) |
| Request an unavailable exception for a locked target | [Restriction and returned decision](images/locked-exception-unavailable-exceptions-unavailable.png) |

## Pause, quit and saved settings

Ctrl+C at a question opens the interruption controls without approving work.
The captured Ctrl+C journey returns to Start after Enter declines quit, then
quits only after an explicit Yes. Completed-stage pauses are **off by default**;
when enabled, they ask for Enter to continue the approved plan, not another Yes.

A validated prior-run record shows the matching drive, age, interrupted stage
and earlier stop reason. Accepting it restores settings for a **fresh procedure**,
followed by fresh work-order and Start decisions. Completed stages, prior approval
and partial-write offsets are not imported. The recovery card explains that
earlier changes can be partial and starting again can overwrite the drive.

| Journey | Actual captures |
| --- | --- |
| Repeated Enter alternates between Start and default-no Quit | [Quit](images/quit-enter-default-quit.png), [returned Start](images/quit-enter-default-returned-start.png), [complete prompt sequence and result](images/quit-enter-default-conclusion.png) |
| Ctrl+C at Start, return, then deliberately quit | [Paused question](images/quit-interrupt-return-quit.png), [returned Start](images/quit-interrupt-return-returned-start.png), [final explanation](images/quit-interrupt-return-conclusion.png) |
| Optional Enter-only stage pauses | [Completed-stage prompt](images/step-pauses-step-pause.png), [completed result](images/step-pauses-conclusion.png) |
| Reuse matching saved settings | [Recovery card](images/recovery-settings-accepted-recovery.png), [fresh work-order](images/recovery-settings-accepted-work-order.png), [fresh Start](images/recovery-settings-accepted-start.png) |
| Decline saved settings and keep the current selections | [Recovery card](images/recovery-settings-declined-recovery.png), [current procedure and Start](images/recovery-settings-declined-start.png) |
| Choose an optional log destination | [Destination](images/logging-opt-in-log-destination.png), [saved and synchronized log](images/logging-opt-in-conclusion.png) |

The Ctrl+C screenshots demonstrate a real PTY interrupt at an input question.
They do not establish physical device or firmware pause behavior; supervised
worker interruption is covered separately by the software regression suite.

## HP/HPE and the extended-test fallback

An eligible HP/HPE HDD uses the common metadata and verified sample checks, with
a full logical read by default. The plan explicitly states that sample and
metadata checks write data. A required full write selects zeroing with independent
readback comparison. Eligible HPE SSDs use the common SSD procedure.

The default supported extended self-test is reviewed in advance and runs only if
no full host read, persisted write or comparison completes. Successful full host
coverage marks it **NOT NEEDED**. A missing tool or a safely rejected read can
leave the host checks incomplete while the approved extended test completes;
that internal test does not erase missing host requirements or produce PASS.

| Procedure | Actual captures |
| --- | --- |
| HP/HPE HDD: samples, metadata and full read | [Plan](images/hpe-plan.png), [verified coverage](images/hpe-conclusion.png) |
| HP/HPE HDD: explicit full-write requirement | [Zero-write and comparison plan](images/hpe-required-full-write-plan.png), [independently compared result](images/hpe-required-full-write-conclusion.png) |
| HPE SSD: common SSD procedure | [Plan](images/hpe-ssd-plan.png), [result](images/hpe-ssd-conclusion.png) |
| Missing host tools: short and extended tests complete | [Limited plan with reviewed fallback](images/missing-host-tools-plan.png), [missing host checks and next action](images/missing-host-tools-conclusion.png) |
| Host read safely rejected before transfer | [Reviewed plan](images/read-backend-unavailable-plan.png), [extended test completed, host coverage still incomplete](images/read-backend-unavailable-conclusion.png) |

## Results that explain the next action

The final **Result / Why / Next** card follows the detailed coverage and findings.
It distinguishes a drive failure from missing evidence, a connection problem,
an interrupted run or a procedure requiring a compatible system.

| Outcome | Actual capture |
| --- | --- |
| Required HDD tests completed | [PASS and remaining company acceptance step](images/hdd-80x50-conclusion.png) |
| Required SSD tests completed | [PASS with exact read and sample coverage](images/ssd-80x50-conclusion.png) |
| Confirmed media/health failure | [FAIL and keep-out-of-service action](images/media-error-conclusion.png) |
| Connection requires attention | [Cable, power and controller checks](images/path-error-conclusion.png) |
| Persistence barrier failed | [Incomplete write coverage and next action](images/persistence-error-conclusion.png) |
| Target identity changed | [Stopped work and fresh identity review](images/identity-change-conclusion.png) |
| Operation interrupted | [Incomplete coverage and partial-change warning](images/cancelled-conclusion.png) |
| Compatible storage system required | [EMC route](images/emc-conclusion.png), [Sun route](images/sun-conclusion.png) |
| Drive is locked | [Diagnostics collected and approved unlock route](images/locked-conclusion.png) |
| Configured temperature limit reached | [Cooling and fresh-health action](images/hot-guard-conclusion.png) |

## Width, navigation and display modes

Program-composed output uses the available width up to **100 columns**. The design
target is 60–100 columns; narrower captures verify a usable fallback. Every current
fixed-size transcript in this matrix fits `min(terminal width, 100)` display
columns. The 120- and 160-column sessions reach 99 columns of emitted text.

| View | Actual capture |
| --- | --- |
| 60-column plan and final result | [Plan](images/hdd-60x30-plan.png), [result](images/hdd-60x30-conclusion.png) |
| 100-column plan | [Plan](images/hdd-100x50-plan.png) |
| Wider terminals retain the output cap | [120 columns](images/ssd-120x50-plan.png), [160 columns](images/ssd-160x50-plan.png) |
| Narrow settings and attached required markers | [40 × 24 settings](images/settings-40x24.png), [40 × 50 plan](images/hdd-40x50-plan.png) |
| Focused controls | [Timing](images/settings-controls-timing.png), [SSD read performance](images/settings-ssd-performance-performance.png) |
| Detailed review on request | [Individual steps](images/review-routes-edit.png), [exact commands](images/review-routes-commands.png), [help](images/review-routes-help.png) |
| Text remains meaningful without color | [Dumb terminal](images/dumb-40x25-settings.png), [explicit no-color plan](images/no-color-80x50-plan.png), [redirected result](images/redirected-conclusion.png) |
| New output follows a resized terminal | [Settings after resize](images/resize-settings.png) |
| Authentic historical comparison | [0.8.1 plan](images/baseline-081-hdd-80x50-plan.png), [0.8.1 settings](images/baseline-081-hdd-80x50-settings.png) |

During a resize, subsequent output uses the new width. The retained renderer
preserves already-emitted cells and does not reproduce terminal-specific history
reflow; earlier lines can therefore be cropped in the resize viewport. Complete
printable and ANSI transcripts remain available.

## Measured normal-output length

Startup at 80 × 50, through the first Start prompt, includes the optional-logging
question:

| Session | Emitted lines | Prompts |
| --- | ---: | ---: |
| Authentic 0.8.1 HDD | 94 | 6 |
| Current 0.8.5 HDD | 66 | 6 |
| Current 0.8.5 SSD | 70 | 6 |

The current HDD startup emits 28 fewer lines than the historical comparison while
retaining six decisions. Complete successful synthetic runs in normal output
measure:

| Session | Full transcript lines | Maximum display columns |
| --- | ---: | ---: |
| HDD, 60-column terminal | 442 | 60 |
| HDD, 80-column terminal | 358 | 80 |
| SSD, 80-column terminal | 404 | 80 |
| HDD, 100-column terminal | 336 | 100 |

These are measurements of the retained journeys, not a universal scrollback
bound. Device reports, duration, repeated status updates and operator navigation
can add output. Normal mode bounds native excerpts and identifies omissions;
native/debug detail and independently configured logs can retain more information.

## Complete gallery and reproduction

Open `docs/images/index.html` from the Python release ZIP for the offline gallery.
It links every retained viewport and complete printable/ANSI transcript. On
GitHub, the [gallery source](images/index.html) and [image directory](images/) are
also available.

From a development checkout with the documented preview dependencies and the
recorded historical Git objects:

```sh
python3 -B tools/capture_startup.py --baseline
python3 -B tools/verify_release08.py --root . --output evidence/capture-verification.json
```

The verifier rejects stale source/generator hashes, altered transcripts or images,
misbound viewports and missing gallery coverage. Historical screenshots are
identified separately from current-source screenshots. Retain the full transcript
when a viewport starts partway through a longer section.
