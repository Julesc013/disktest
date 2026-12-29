# Terminal text evidence

## RC18 Read and Verify

Run `python3 -IBS run.py --fixture hdd --scripted read --record none --display concise` in the checkout. This excerpt uses a disposable 16,384-byte image. The first block was overwritten and verified. The long pass was a read.

```text
  Assessment
  Result                PASS
  Target                EXAMPLE
  Approved work         Read
  Samples verified      1/1   512 bytes
  Confirmed bytes       Long pass only   read 16384   written 0   persisted 0   compared 0
  Health change         No change in reported counters
  Procedure             complete
```

With the same fixture and `--scripted verify`, the plan distinguishes the size of the image from the combined transfer.

```text
  Long step             Verify
  Bytes to test         16384 bytes
  Write and read back   32768 bytes
```

## RC14 operator gallery

The [capture driver](../tools/operator_gallery.py) follows the managed foreground application on disposable file providers with simulated SAS and SAT responses. Each technician selects a drive, enters a fictional order, checks the plan, enables a report, approves once, interrupts twice, reads Details, resumes and exits at review. An independent reader checks the retained report against the private journal. These are software tests. No physical drive is involved.

| Workload | SAS terminal | SAT terminal |
| --- | --- | --- |
| Read | 80 × 50 and 60 × 24 | 120 × 50 |
| Write | 80 × 25 | 43 × 50 and 100 × 24 |
| Verify | 160 × 80 | 40 × 25 |

The [application workflow](https://github.com/Julesc013/disktest/blob/dev/.github/workflows/workshop.yml) retains the eight sets of terminal text in the `operator-journeys` artifact. It checks the ordered states again at assembly and keeps only the digests in the gallery section of `VALIDATION.json`. The [parallel run](../tests/engine/measure_held_terminals.py) also replaces an output directory and disconnects a terminal while neighbouring orders are at review. The [resize experiment](../tests/engine/measure_terminals.py) runs separately.

### Read example

These two excerpts come from the 80 × 50 fictional SAS run on the controller at [a9371f65](https://github.com/Julesc013/disktest/commit/a9371f65656296faa69fbfecd90eefce6382cebc). Colour and cursor controls have been removed. The 16 KiB disposable target has a 512-byte logical block. The displayed amounts are allowances. Zero principal write bytes still allow destructive sampling.

```text
  Test plan
  Long step             Read
  Principal transfer    16384 bytes
  Samples               First block
  Write allowances      Sample 1024 B   Retry 1073741824 B
  Principal write       0 bytes  Limit  16384 bytes
  Recovery observation  60 seconds
  Discard               off
  Grade alternative     Sample + health   Incomplete read
  Planned content       sampled   Layout blank
  Health checks         Baseline health
  Sample checks         Write sample / Persist writes / Check sample
  Surface checks        Read surface
  Finish checks         Check final layout / Final health
  Approval required     Destructive   Samples + recovery included
```

After the operator resumes and the final checks complete, the same run shows the following assessment.

```text
  Assessment
  Result                PASS
  Procedure             complete
  Elapsed               00:00:01
  Review action
```

## Earlier terminal evidence

The following commands and records describe prior versions. Use the commands from the matching historical checkout.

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

Concise is the complete operator procedure timeline. Normal adds relevant actual native command/results, Verbose adds the human technical trace with grouped routine transfers and firmware polling, and Debug is the complete byte-exact ordered machine record. None produces an empty unattended buffer. Colour-preserving review can use actual ANSI terminal captures converted to selectable HTML; no screenshot is needed. Terminal-only input and redraw are intentionally separate from equal-level plain file/stdout projections. Full-surface progress is one replaceable task row; both human recording histories retain its settled result and material activity. Display history additionally coalesces other transient progress. Debug always retains every state, even when the optional operator file is disabled.

The verification program checks all declared cases, raw-file digests, actual exits, the reversible projection, prompt bindings, exact replayed bytes and the registered screen witnesses. It rejects stale, failed or partial catalogs. CI retains these raw text catalogs in its 3.12-lane evidence artifact and assembles the current text acceptance receipt into `VALIDATION.json`; a source/package check alone does not qualify the interface.

Earlier immutable release image galleries remain historical. They are not current acceptance evidence and must not be regenerated for this release.
