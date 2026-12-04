# Independent review of the R3 master specification

Reviewed on 4 December 2026. The complete 499-line master specification was read against the fresh runtime report, reproduction receipts and previously inspected runtime boundaries. No new tests or production changes were performed.

Reviewed source SHA-256: `c6f6fcf6b003bb43852ba087374f0add7f8e5e2010fa6f47c430f3a509155a54`.

## Verdict

The runtime evidence, finite process-contract strategy, custody limitations, settings-only recovery and external qualification gates are accurately represented. The master correctly avoids claiming that the constructed closed-pipe case proves actual fio behavior or early lock release. It also correctly distinguishes bug-presence assertions from corrected release acceptance.

Ready for finalization after the following small semantic corrections; these refine existing requirements rather than reduce or expand release scope.

| Priority | Section | Actionable correction |
| --- | --- | --- |
| Required clarification | 7.2, Ctrl+C row | Qualify opening interruption controls with usable interactive input. Add SIGINT without usable interactive input: request orderly containment/stop, no unanswerable prompt or new work. This preserves the actual baseline noninteractive behavior. |
| Required clarification | 7.2, EOF/HUP/TERM row | Replace an unqualified bounded containment/finalisation promise. Requests, escalation and individual observations are bounded; actual termination of kernel-blocked work may not be. Finalize after the supported termination condition, otherwise retain stop-pending/unknown without replacement work. |
| Recommended precision | 5.3, retry allowances | Define the route allowance against the original logical failure and target epoch; selecting a different adapter does not create a fresh route allowance. The shared budget remains the global bound. |
| Recommended precision | 5.3, mandatory work exemption | Required containment/safety work is exempt, but an optional fallback after a failed observation cannot evade Ask/Stop/zero-budget rules merely because its desired evidence is required by the overall procedure. Define such transitions before execution. |
| Optional wording precision | 7.2, paste wording | Bind the cross-context input guard to recognized paste and obsolete buffered events. Preserve the stated limit that unbracketed pasted bytes can be indistinguishable from ordinary typing; do not promise proof of human-origin input. |

## Strong decisions to retain

- Thread mode is a qualified candidate, not a universal process-containment solution.
- A finite native tool/mode inventory is preferable to an unbounded daemon supervisor.
- No process-group/pipe/timer-only proof of worker termination; no replacement work with unresolved actors.
- Typed first cause and cleanup cause, one truthful terminal event only after supported termination, and pending state otherwise.
- No guarantee of lock retention after SIGKILL, host crash or power loss.
- Old recovery records confer no approval, completed-byte credit or process ownership; migration is explicit.
- Physical and novice qualification are named gates; absent evidence yields a candidate, not an invented stable qualification claim.
- Exact merge/source/artifact verification and product-specific publication routing.
- Root Escape and target Change drive lifecycle are explicit; old contradictory preview examples are superseded.

The 20-work-package count is a dependency map rather than an arbitrary commit quota, and the master explicitly leaves conditional adapters disabled when evidence is missing. No additional runtime blocker or unjustified reduction was identified in this review.

## Resolution review

All four requested clarifications were inspected in the amended master: per-original-failure/target-epoch route budgets, no mandatory-work relabelling escape, interactive versus noninteractive SIGINT, and bounded control actions without a guaranteed kernel termination deadline. The corresponding R3 interface acceptance wording explicitly covers no-input SIGINT and stop-pending/unknown behavior. The recovery work package remains governed by the master contract. No new test run was necessary for this document-only resolution.

**Final verdict: ready for the consolidated planning handoff.** No open required correction remains from this review. The optional paste wording suggestion remains non-blocking because the text already states that unbracketed paste cannot always be recognized.

Updated master SHA-256: `c51596c0d4da5eb5571d904fc414a9d57c776933f08dd15bd0cec310ba3ef664`.

Reviewed work-packages SHA-256: `37b27a6c0cdbb06c9990ba497f283b84062a5243c007fefd4ebf1c3633d3ade9`.
