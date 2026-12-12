# RC10 terminal implementation and local evidence

Scope W6b, requirements R10-09/20 and T10-12/24/34/35/42. The source at this review's starting point was 6edb40049a7cc39f1e0315c314defee09bff0595. Only synthetic CLI sessions, generated events, PTY controls, autonomous model and disposable regular-file workers were exercised. No physical drive or operator acceptance is claimed.

The W2 [red transcript](receipts/w2-ui-red-20261212.txt) reproduces missing focus spans, block progress, compact pause context and incident presentation, and continued historical progress credit after invalidation. The correction at local source checkpoint 5847256bd0eab3bdf00a676e8bf0248cdc772f83 implements the canonical action strip and layout, capability-aware transient progress, stage current-proof subtraction, typed incident rows and compact pause with optional Details. Execution supplies the cached procedure snapshot; rendering does no probing and adds no effect or progress authority. It retains the original native actor and guard. A low-level supervisor without a procedure provider displays its technical status. The later correction preserves the canonical activity.snapshot kind and adds an explicit runner-control schema 2 for the fourth, read-only Details action. The independent control verifier requires the exact choice set and matching schema while retaining the legacy reader.

## Actual checks

- python3 -B -m unittest discover -s tests -p 'test_rc10_ui.py' -v: 11 methods pass. Covers seven actual PTY widths (40/60/80/100/120/160/200), resize, wide/combining character focus cell replay, UTF-8 block/box and plain fallbacks, explicit Details during an actual controlled autonomous boundary, repeated Ctrl+C, 25 independent display/file combinations × 2 histories, exact native output reconstruction, current range invalidation, distinct incidents, and no program ANSI in human or machine files.
- PYTHONPATH=tests python3 -B -m unittest -v test_display_05 test_display_071 test_rc8_transcript test_rc8_surface_presentation test_rc5_pause_status test_prompts_rc2 test_review_08 test_activity_lifecycle_rc5 test_ui_09: 139 methods passed at the first passing runtime checkpoint.
- A broader historical 94-method control regression initially found two errors in the independent verifier's old three-action schema and expected event kind; two native-tool tests skipped. The targeted follow-up (test_rc10_ui, test_rc5_control_finishing, test_rc5_pause_status and test_rc5_control_verification) passed all 51 methods after explicit schema compatibility and event-kind correction.
- python3 -B tools/capture_startup.py --text-only --case hdd-80x50 --case ssd-80x50 --case hdd-40x50 --case ssd-160x50 --case keyboard-60x24 --case keyboard-80x24 --case keyboard-100x24: 7 actual sessions, 81 prompts, 35 viewports, zero capture failures at the intermediate UI runtime. A subset marker check found all 19 available historical screen bindings in the captured startup/control viewports. No raw terminal history is copied into the repository.
- python3 -B tools/capture_control_rc5.py --text-only --case continuing-boundary-80x40 --case debug-firmware-model-80x40 --case native-dd-80x40: 3 actual sessions, 6 viewports. The independent verify_case and verify_extra_case checked each manifest's file sizes and SHA-256, actual native result and event/custody sequence and replayed viewport witnesses: 3/3 passed after schema correction.

The [RC10 screen map](screen-evidence.json) retains all 82 existing registered screen IDs and expected bindings as the starting independent oracle. S60 additionally requires the actual Details action. Every row remains explicitly open until all present and new job/settings/installer bindings are revalidated against exact integrated source. The earlier RC9 map and original receipts are unchanged. After integrated capture, use the current checker without --require-complete to validate actual matching frame semantics, review outstanding new states and actual evidence, then close only the reviewed rows and rerun the complete gate with --require-complete.

## Normal text and remaining presentation objective

A fixed redirected Normal comparison of 10 same-scenario executions used the immutable 6edb400 source and the UI-only development source with --simulate, --yes, --job-checked, --allow-destructive, --no-log, --accept-optional-smart-gap, --color never, --progress plain and --output normal. Excluded exact native command lines and sampled transfer lines, stripped clock prefixes; results are word counts of remaining prose, not a metric of actual operator comprehension. Exits did not change. Median runtime is not claimed: the parallel elapsed samples are only exploratory and include system load.

| Scenario | RC9 words | UI-only words | Exit |
| --- | ---: | ---: | ---: |
| sata-hdd | 979 | 982 | 0 |
| hpe-hdd | 1065 | 1068 | 0 |
| read-resume | 1178 | 1181 | 0 |
| write-local-fault | 1124 | 1126 | 3 |
| write-growing-fault | 1224 | 1226 | 2 |
| medium-error | 1316 | 1318 | 2 |
| crc-error | 1008 | 1011 | 3 |
| emc-520 | 1120 | 1121 | 4 |
| missing-host-tools | 925 | 928 | 3 |
| diagnostic-command-gap | 1041 | 1041 | 3 |

The 25% fewer redundant Normal words objective remains OPEN. The UI groups typed incident transitions and separate SMART counters but cannot remove primary execution prose by merely suppressing matching text. The existing execution owner repeats the native error, an error echo, a failure including the complete argv, the final Failure replay, the stage summary and repeated Finding rows. Integrate the typed incident producer with the new renderer, retain exact relevant native commands/results and causal evidence, and repeat the measure on the integrated runtime. Review truthful stage-specific proof and final Result / Why / Next together. Final candidate captures, complete current software suites, native controls, workload resource measurements, actual hardware and operator acceptance remain separate gates.
