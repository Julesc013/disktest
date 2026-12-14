RC10 is a corrective workshop evaluation candidate following the recorded RC9 field rejection. Use the simulator first. A real procedure can erase data. Restrict workshop trials to authorized expendable drives.

### Scope and evidence

- [Controlling specification](0.9.0/rc10/README.md), [implementation and delivery sequence](0.9.0/rc10/IMPLEMENTATION-AND-DELIVERY.md) and [qualification status](0.9.0/QUALIFICATION-STATUS.md) record the corrected behavior, limits and outstanding gates. Historical evidence remains attached to its original source.
- The software-only release evidence must bind the exact tag, source and delivered archive. A built-in simulation or successful host command does not demonstrate physical media, firmware behavior, controller isolation or workshop acceptance.
- RC7, RC8, RC9 and the latest stable release remain separate preserved releases. Promotion to stable requires the independent physical, operator and company/design gates.

### Changes since RC9

- Use `run.py` in a full source folder or `install.py setup --scope user` for a guided installation. The first help screen includes a synthetic trial and the data-loss warning. Reviewed settings examples now live in `examples/disktest/`.
- Label simulated targets on the final screen and in the saved decision. A practice result gives no stock instruction. Review shows the effective read limits and local correction permission.
- Continue independent comparisons after a settled short read or I/O error. Report the exact verified intervals. A missing write or persistence record, a pattern mismatch or an outstanding gap prevents a full comparison claim.
- Continue independent read intervals after a clean challenge leaves an unresolved target medium finding. Keep disputed bytes uncredited. Require final health and a committed decision before publishing PASS.
- Recheck the active boot, earlier history files and required logs just before committing a result. Preserve an incomplete record on a detected interruption. Keep previous jobs available for inspection.
- Distinguish PASS, FAIL, STOP and DISKTEST ERROR. Preserve results from older versions in history. A temperature warning by itself remains advisory with the default settings.
- Retain canonical identity and required fresh health evidence, including context-specific ATA/SAT and SCSI reporting; unresolved current activity or true diagnostic gaps still restrict the procedure.
- Bound in-run read and expected-data comparison recovery by verified target, exact range, time and attempts. Preserve original faults and unverified intervals; do not replace comparison with mere readability.
- For an eligible, deliberately reviewed ordinary ATA/SCSI read plan, one corroborated aligned local correction per incident can be admitted with independent durable intent, barriers, expected-value comparison, stability reads and restored coverage. Review states the precise eligible domain and bounded attempted effect; human output distinguishes the suspect range from the authorized block, and later from its independently verified correction. Read-only/specialist rules and strict health policy remain unchanged. Ambiguous prior effects do not auto-repeat.
- Fix a false hold after a successful SCSI health recheck. Check job identity, transfer counts, settings and reported effects before accepting a recovery or switching engines. Preserve the distinction between a failed read that returned no bytes and an engine that issued no requests.
- Keep previous screenshots and compressed audit bundles in the repository. The installable ZIP includes the installer, operator guides, source, verification tools and anonymized fixtures. The portable application and wheel use standard ZIP compression and require Python with zlib.
- Configure separate activity, private Debug, job history and qualification directories. Job inspection reports historical intervals and explicit gaps; a new run still requires fresh review and cannot inherit old effects.
- Improve the verified installation journey and maintenance transactions, semantic focus, interrupt status and result layout. Actual device/operator acceptance and final performance/capture matrix remain outstanding.

### Intended delivery

| Asset | Use |
| --- | --- |
| DiskTest-0.9.0-rc.10-python.zip | Complete installable source, installer and documentation |
| DiskTest-0.9.0-rc.10.pyz | Portable Python application |
| disktest-0.9.0rc10-py3-none-any.whl | Ordinary-user virtual environment |
| disktest-0.9.0rc10.tar.zst | Source project for inspection and offline wheel rebuild |
| DELIVERY_MANIFEST.json | Format, source and payload identity |
| SHA256SUMS | Check canonical download bytes |
| VALIDATION.json | Exact-candidate automated qualification evidence |

Use a deliberately selected archive known from an independently trusted source and [the installation guide](INSTALLATION.md). Review and explicitly confirm managed effects. Run the installed version and target-free doctor, exercise the synthetic routes, and establish actual target eligibility and authorized workshop scope before a device operation. A recovered settings record supplies selections for a fresh review and does not establish old approval or coverage.

### Acceptance status

The [engineering review](0.9.0/rc10/SOFTWARE-REVIEW-2026-12-13.md) describes the software tests, corrections and known limits. The [nine software reviews](0.9.0/rc10/reviewed-gates/) cover controlled prerelease only. The measured exercise ran 168 simulated jobs in 1,201 seconds including idle intervals. The 12-hour and 63-hour cases used virtual clocks. Physical media behaviour, controller and power-loss recovery, unassisted operator use and company acceptance must be evaluated on the delivered candidate before stable. A synthetic PASS does not qualify a real drive.
