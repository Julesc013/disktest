# Terminal text evidence

The current release review uses actual emitted console bytes, permanent activity files and monospaced terminal-cell replay. No screenshot is required. A synthetic response tests the actual procedure, output and decisions, not the physical drive or controller.

## Reproduce

From a clean source checkout, run:

```sh
python3 -B tools/capture_transcripts_rc7.py --output /tmp/disktest-text/transcripts
python3 -B tools/capture_startup.py --text-only --retain-failures --output /tmp/disktest-text/startup
python3 -B tools/capture_control_rc5.py --text-only --output /tmp/disktest-text/control
python3 -B tools/capture_routes_rc5.py --text-only --output /tmp/disktest-text/route
python3 -B tools/verify_rc7_text.py --evidence /tmp/disktest-text
```

Use fresh destinations. Each scenario uses explicitly synthetic device data. The control exercises use disposable ordinary regular files, FIFO or Python workers; delivery paths use isolated ordinary-account prefixes. These commands require the development test dependencies, not a physical target.

## What to inspect

| Catalog | Contents |
|---|---|
| `transcripts` | Every built-in scenario in each equal display/file level, plus every independent combination on the SAS same-hour regression. `console.txt`, `activity.log` or `activity.jsonl` when enabled, a private `internal_debug.jsonl`, separate `control.txt`, and exact hashes/exit/stage assessments. |
| `startup` | Actual line/keyboard, resize, monochrome, log setup and fault, settings, safety and report journeys. `.ansi.txt` is the original stream; `.txt` is the printable buffer; `.viewport.txt` is the replay of one exact frame. |
| `control` | Actual native regular-file worker and control-channel cases, isolated custody and fault injection. |
| `route` | Target-free commands, native inventory/selector fixtures, exact delivered source, portable and installed entry paths. |

Concise is the complete operator procedure timeline. Normal adds relevant actual native command/results, Verbose adds the human technical trace including every attempted native command and normalized results, and Debug is the complete byte-exact ordered machine record. None produces an empty unattended buffer. Colour-preserving review can use actual ANSI terminal captures converted to selectable HTML; no screenshot is needed. Terminal-only input and redraw are intentionally separate from equal-level plain file/stdout projections. Full-surface progress is one replaceable task row; both human recording histories retain its settled result and material activity. Display history additionally coalesces other transient progress. Debug always retains every state, even when the optional operator file is disabled.

The verification program checks all declared cases, raw-file digests, actual exits, the reversible projection, prompt bindings, exact replayed bytes and the registered screen witnesses. It rejects stale, failed or partial catalogs. CI retains these raw text catalogs in its 3.12-lane evidence artifact and assembles the current text acceptance receipt into `VALIDATION.json`; a source/package check alone does not qualify the interface.

Earlier immutable release image galleries remain historical. They are not current acceptance evidence and must not be regenerated for this release.
