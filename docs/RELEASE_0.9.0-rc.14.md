**Unpublished draft. No RC14 package is available for physical testing.** Continue to use the fictional orders. A managed system installation now recognises `--workshop` in an isolated foreground session. That command can change a real disk. It has been exercised in a disposable Linux guest. No physical station has been qualified.

The new engine takes a drive selection through an editable order, a preview, per-operation approval checks, independent readback and a final health assessment. A request to read can still include destructive preparation or samples. Check the complete preview before approving any order. A stop or missing evidence can leave an order without a grade.

## What has been exercised

- Fictional HDD and SSD orders run through a temporary installation, with separate screen output, optional operator recording and private evidence. An exported report can be checked against the journal for its own session.
- Installed Read, Write and Extended SMART orders have run against file-backed virtual SAS disks, including a confirmed failure and competing opens at approval and review. The saved verifier rejects a substituted grade.
- A separate short test and the long SMART option depend on live SAS capabilities. A conflicting response, uncertain command or unreadable result cannot silently become PASS. SATA through a SAS adapter and protection-enabled SAS have separate tests on substituted hosts.
- A Verify discrepancy can use one approved block correction, flush and independent reread. A repeated discrepancy leaves the affected block unverified. Ordinary Read and Write need no comparison retry.
- A narrow SAS SSD reader checks spare capacity independently of the wear indicator. An unsupported or inconsistent measurement cannot clear the SSD for testing.
- Parallel terminal trials include competing orders, pause, resume and early end. Interrupted writes need a settled effect before another operation can proceed.

## Qualification boundary

The [operator guide](../source/disktest/README.md#dedicated-workshop-entry) describes the managed command, required station controls, possible writes and exclusions. The image lock in the guest does not establish isolation from a physical controller or another host. The [work plan](../TODO.md#implementation-and-verification) tracks the remaining ownership, protocol, procedure and delivery work. The [engineering record](WORK_0.9.0.md) identifies tested revisions and evidence limits. Before publication, identify the reviewed runtime, supported combinations, exclusions, installation steps and verified assets. Physical acceptance follows the candidate release.
