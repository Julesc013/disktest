DiskTest takes an order from drive selection through final health and a verifiable report in one Linux application. **Approving an order can erase data, even when the long operation is Read.** Use a disposable target and check the serial number, samples, write allowances and proposed end state in the preview.

## Try the application

From the extracted installer ZIP, an ordinary account can run `python3 -IBS run.py --scripted read --report` with a fictional drive. The [quick start](https://github.com/Julesc013/disktest/blob/v0.9.0-rc.14/docs/QUICKSTART.md) includes a retained report example. Check the [installation and station requirements](https://github.com/Julesc013/disktest/blob/v0.9.0-rc.14/docs/INSTALLATION.md#workshop-station-checklist) before selecting a device. The [operator guide](https://github.com/Julesc013/disktest/blob/v0.9.0-rc.14/source/disktest/README.md#dedicated-workshop-entry) describes the managed system installation, technician account and dedicated station requirements. Installing the program does not designate hardware for testing.

- Read covers the logical address space. Write performs a zero pass. The HDD Auto profile selects Write. A supported SAS HDD can offer Extended SMART instead of a full surface operation.
- Verify writes and checks a pattern. One local mismatch can receive a funded one-block rewrite, flush and independent comparison. A failed host read alone cannot authorise a write. The same limits apply when a disputed zero pass needs checking.
- A missing health page can be collected again while the same drive remains held. A complete failure record still matters when the page is truncated or the history command reports a transport error. A conflicting reply cannot earn a PASS. An isolated link count needs corroboration at the host and device, followed by a stable recheck.
- Ctrl+C opens the controls. End drains submitted work. An operator can review incomplete work and reopen eligible orders with a new approval. A condition grade and full procedure completion are separate. A sample-based PASS never certifies an entire disk was zeroed.
- Skip excludes the selected operation. An independently ordered diagnostic can still run once pending effects are settled. A failed history observation can be retried on the same issued test while identity and custody remain confirmed.
- The report keeps Skip, Finish and End requests made during a transfer. A failed drive may have no checks outstanding. A retained media alert remains visible after a fresh health check. Scripted report delivery failure returns status 3 even when the drive passes.

## Scope of this candidate

The managed selector covers single-path SAS hard disks, specific SATA hard disks directly attached through a SAS adapter and a limited SAS SSD profile with independent spare and wear evidence. Other devices can appear in inventory without being eligible. See the [station and protocol limits](https://github.com/Julesc013/disktest/blob/v0.9.0-rc.14/docs/0.9.0/rc14/PROCEDURE.md#current-direct-sas-development-route).

Software qualification uses fictional orders, disposable files and virtual controllers. It does not establish physical drive, firmware or controller compatibility. Preserve the private job directory and the operator report when investigating a result. The release validation attachment describes the exact software checks and their limits.
