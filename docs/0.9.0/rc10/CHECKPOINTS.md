# RC10 remote checkpoints and integration

Adopted 12 December 2026 after an interrupted session left descriptions of working changes with no recoverable implementation on the inspected refs. The objective is a restart from GitHub with the exact next action, including when a test fails.

## Operating rule

1. Fetch before starting. Inspect the remote dev tip, active RC10 work branches, staged, unstaged and untracked files, recent commits and the newest entry in [the work log](../../WORK_0.9.0.md). Preserve newer work. Record the starting SHA. Never clean an unfamiliar checkout to make it match a plan.
2. Use a short branch such as `work/rc10/w3-identity` from the verified dev tip for unfinished changes. Push the smallest useful fixture, oracle or failing witness before changing that behavior. Save the actual command, source under test, expected result, observed failure and negative controls. Keep intentionally failing tests off the integrated branch until fixed. A coherent documentation correction or passing independent control may land directly on dev.
3. Commit and push each useful increment, including work in progress. Aim for at most 15 minutes of active editing between remote checkpoints, sooner before a long run, risky edit, handoff, context pressure or stopping. No empty timer commits. Use a small unfinished commit with explicit outstanding failures if needed. Include new files deliberately. Check staged names, content, whitespace, size and privacy. No raw workshop records, private identifiers, secrets, generated dependencies or unreviewed archives.
4. Confirm the actual branch SHA using a separate remote read. Verify the intended commits are reachable and the files and diff match. An object upload, command started, local commit, pending CI run or unchecked push is insufficient. If the remote moved, fetch and reconcile. Never overwrite another tip or rewrite a published checkpoint. If pushing fails, preserve a private bundle of committed refs plus a separate binary diff and untracked material where needed, verify recoverability and report the last confirmed remote SHA. Resume remote checkpointing before accumulating more implementation.
5. Integrate every coherent passing slice into dev immediately, normally within the same working session. Fetch again. Fast-forward when ancestry permits, otherwise merge after reviewing conflicts and rerunning affected checks. Preserve the red and green history. Use the repository's allowed PR route if direct updates are unavailable. Verify remote dev contains the slice, then inspect the remote diff. Keep the work ref until verified. Never use a publication branch as a backup.
6. Record hosted run links and exact SHA. Verify on dev cancels superseded work for that ref. A work-branch push alone has no promised full CI. Run focused checks before integration. At milestones let the decisive full run finish before advancing that source. Record failed, skipped, cancelled, pending and unavailable lanes separately. A green older SHA cannot qualify a newer one. Keep the final reviewed inputs frozen while sealing and qualifying the candidate.

The 15-minute target is an editing practice, not a scheduled backup or a reason to interrupt a long-running check against already pushed source. Report the confirmed ref, SHA, current result and next action at handoff. If no remote checkpoint is possible, say so immediately.

## Commit and work-log record

Use a subject such as `fix(rc10/W3): bind the selected ATA representation to its discovery evidence`. Write the body so another person can reproduce the decision without the chat. Include the following fields in ordinary prose.

- **Problem and scope** — work package, R10/T10 IDs, observed failure, source SHA and relevant owner.
- **Change** — paths, behavior, data/schema migration, protected boundaries and what was deliberately deferred.
- **Evidence** — exact commands, interpreter, fixture origin, actual red and green counts, errors, skips and limits. Mark work in progress explicitly. Identify synthetic, disposable, physical and operator evidence separately.
- **Restart** — most recent verified predecessor, remaining blocker, next file/function and command, rollback implications. Include receipt paths or durable run URLs. State whether any release or device effect occurred.

Keep a short current entry in the work log and update TODO at integration. A commit cannot include its own future SHA. Use a parent or tested source in the entry, Git history for the containing commit and the remote readback for its verified ID. Store source-bound receipts before the readiness seal. Record final publication evidence afterwards in a separate documentation commit on dev. Do not move the tag.

## Restart check

Compare the remote branch with dev, including any red-only or interrupted slices. Check the actual test files and evidence before crediting a claim. If a working directory reappears, follow the [preservation steps](INTERRUPTED-IMPLEMENTATION-HANDOFF-2026-12-12.md) before modification. Reproduce a divergence on the recorded source, then reconcile deliberately. A reverted software change cannot undo drive effects or grant an old job permission to resume.
