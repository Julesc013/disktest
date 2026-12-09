# RC7 procedure and transcript ownership

The ordinary workflow has one authority chain. Each owner answers a distinct question; presentation is not an authority or coverage source.

| Boundary | Owner | Contract |
|---|---|---|
| Accept a request | `requests.py`, `cli_schema.py`, `settings.py` | Normalize CLI/settings; preserve origin; no implicit approval. |
| Discover the selected target | `startup_inventory.py`, `linux_discovery.py` | Native advisory table; independent fresh identity, geometry and current-use observations. |
| Derive one procedure | `plan_model.py`, `operation_catalog.py`, `admission.py` | Determine which operations are required/optional/prohibited and the actual permitted effects. |
| Review and authorize | `operator_review.py`, `engine.py` | Confirm identity, work order and scope. Re-review materially changed scope. |
| Execute one stage | `execution_flow.py`, `command_runner.py` | Recheck prerequisites; choose a code-owned backend; supervise and settle its actor. |
| Establish the fact | `completion_checks.py`, `disk_health.py`, `evidence_ledger.py` | Attribute actual terminal evidence and exact coverage; do not infer work from an accepted start or an idle response. |
| Resolve a gap | `recovery_control.py`, `dispatch.py`, `surface_recovery.py` | Select a useful distinct admissible alternative; justified repeats use a separate bounded counter; stop on exhausted evidence/authority/custody, not an arbitrary number of unrelated queries. |
| Calculate the assessment | `result_model.py`, `reporting.py` | One public disposition; independent causes, work and persistence. |
| Present and record | `events.py`, `terminal_ui.py`, `journal.py` | One ordered transcript projection; terminal formatting only. Required sink failure blocks later work. |

## Recovery decision

A completed stage requires its original evidence predicate, whether the preferred backend or an applicable equivalent produced it. A failed preferred command does not by itself mean the disk failed.

1. Check whether settled evidence already answers the question.
2. Determine applicable alternatives for this question and bound target/evidence state. Do not repeat a path just because it failed.
3. Verify the alternative's authority, current geometry/use, permissible effects and worker settlement. Use the remaining question deadline and, for a repeat, its justified same-command/extent allowance.
4. Run only the selected action. Verify the actual result against the original predicate and retain the original failure. Resume the next satisfied dependency, or preserve the unresolved reason and continue independent eligible work.
5. Stop at a real authority, safety, custody, time, I/O or exhausted-evidence boundary. An operator-requested stop or unresolved write must never silently become a retry.

A fast SCSI self-test can produce the same newest value in the same power-on hour. An ordered shifted history or an observed matching execution transition can establish freshness; merely seeing idle, an identical unchanged full ring, a disappearing history, or a wrong-kind result cannot.

## Display economy and audit

Concise and Normal use the same selected facts as their corresponding files. Normal does not emit each native command, its associated JSON, repeated target observations or a second result footer. Verbose includes the complete human technical trace and actual native bytes, and Debug adds strictly framed machine records. The terminal adds color, wrapping, input control and transient redraw, not new conclusions. The same-level unattended stdout/file test compares bytes. A separate PTY verifier checks the real framed screens at different widths and controls.

The explicit per-drive log boundary synchronizes the previous target before starting another log; target-free early evidence is retained only if a recording choice was actually made. No existing file is overwritten. Disabling automatic retries does not disable fresh required safety checks.

## Limits

The retained runtime still includes explicit legacy Adaptive/custom-provider compatibility and a substantial execution/supervision implementation. The native Auto route does not need the companion. Full removal of compatibility installation paths must preserve existing independent companion installations and ownership; it is not implied by this change. Code volume alone is not a correctness measure. The separate completion, authority and actor-settlement contracts remain intentional and independently tested.

Synthetic and disposable-file evidence is not physical/controller qualification. Stable 0.9 and the planned 1.0 default change remain separate acceptance decisions.
