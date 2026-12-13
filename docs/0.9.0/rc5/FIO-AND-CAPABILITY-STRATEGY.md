# RC5 amendment: fio, workload backends and graceful degradation

**Current navigation (7 December 2026):** the observations in this document retain their original intake/source scope. Use [COMPLETION-PLAN.md](COMPLETION-PLAN.md), [completion-register.csv](completion-register.csv) and [TEST-PLAN.md](TEST-PLAN.md) for current implementation, remaining acceptance and evidence. Historical defects and proposed contracts below are not all present-day failures or completed features.

**Decision date:** 6 December 2026 AEDT. **Status:** source audit, reproducible ordinary-file investigation and proposed RC5 implementation; no production runtime or effect changes in this amendment. Baselines: published RC4 `ab611498f3c0c3a3e660eca3ac373bc44a391170`, postpublication dev `be47a64dbfa4670c7883852c10956b33e5eb10b5`. The original [RC5 charter](README.md), [51 work items](work-items.csv), [plan](PLAN.md), all 172 historical mappings and external release gates remain active. The additional [backend acceptance register](fio-capabilities.csv) makes the discussion here actionable within those work packages.

## 1. Decision

Prefer **a capability-qualified fio backend for operations where its semantics and evidence are useful**, particularly exact sample write/read verification, known-pattern comparison and optionally queued full reads. Keep a simple verified GNU dd route for exact sequential reads and the existing whole-disk zero writer. Keep protocol-native tools for health, topology, self-tests, metadata and actual persistence commands. Do not rank tools globally as “safe/high level” versus “unsafe/low level”: fio itself issues low-level I/O, can perform destructive writes, and is as safe as the bounded command, selected target, declared effects and independent evidence contract.

**Recommended RC5 design direction:** select fio first for a full sequential read when the exact engine/target/operation contract is qualified; use psync for a conservative depth-one HDD path and consider libaio for suitable SSDs. Retain verified GNU dd as an equivalent *read* alternative when the direct-I/O, byte-range, completion, custody and target contracts are proven. The current RC4 HDD default remains dd until the change is implemented and same-scope regression/performance evidence shows it is beneficial. The existing dd zero writer remains the approved writer; do not introduce a new writer or retry an ambiguous partial write just to reduce dependency count.

This is **per-operation planning**, not one preferred executable for every stage. A missing tool removes an available implementation, not a required obligation; useful independent permitted work can still proceed if the existing admission/recovery policy allows it. The final assessment must retain exactly what was not tested. The presence of fio does not prove it runs, that a compiled engine is permitted by the current kernel/sandbox, or that a target supports its I/O.

## 2. What published RC4 actually does

The following behavior was checked in the immutable RC4 source; the postpublication dev source has the same core builders, operation registry and fallback predicates. Current notes are observations, not approval to change physical media.

| Operation | Existing implementation | What it proves when all independent checks succeed | Without the tool |
| --- | --- | --- | --- |
| Front scratch sample | fio psync/direct, write + CRC32C verify, explicit length/offset, `end_fsync=1`, then separate protocol-specific flush | Within the approved sample: exact write and read counts and matching fio verification; persistence barriers have their own observed results | No alternate sample writer is implemented. Required sample remains missing; independent permitted stages may remain available. |
| Tail sample | Same fio pattern on the approved tail range | Same limited sample evidence; not full capacity | Same missing-sample limitation. |
| Full logical read | For verified SSDs fio is preferred, auto selects compiled libaio else psync; default depth 16 NVMe, 8 other asynchronous SSD, 1 psync. For other media GNU dd is initially preferred when a full read is selected. Ordinary HDD defaults instead to a full zero write, with no full readback unless selected/required. If dd is absent/unverified, fio can be selected during planning. | Exact direct-read byte count over the exposed approved range, including aligned fio tail. A read alone does not compare bytes against expected values or write data. | Verified dd and fio can substitute for the other at **plan selection**, subject to operation-specific checks. No arbitrary retry after a running tool fails. |
| Full HDD zero write | GNU dd, exact approved exposed size, direct I/O, fdatasync/nocreat and separate device flush | Completion and barrier evidence for the reviewed zero-write operation; no full readback unless independently selected and completed | Required zero coverage is missing. fio is **not** an implemented alternative for this operation. |
| Full zero readback | fio psync direct with read-only guard and zero-pattern verification | Exact exposed range read and compared with zero after a qualifying zero stage | No equivalent alternate comparison backend is implemented. A plain read does not satisfy comparison. |
| Bounded diagnostic reread | GNU dd with controlled offset/length | The specific approved diagnostic range only | No fio substitution is implemented for this helper. |

The front sample applies to the verified temporary partition; the tail sample uses the approved tail of the drive. RC4's common sample effects are real writes. At the audited RC4 baseline, HP/HPE procedures prefer a full read by default but may include scoped samples/metadata and, when explicitly selected and admitted, an HDD zero write.

**Correction, 7 December 2026:** the earlier unresolved-permission classification was wrong. The owner's confirmed 4 December clarification, the published 0.8.5 correction and inherited DT090-013 already establish a quicker HP/HPE full-read default with selected/required HDD zero admitted under ordinary gates. The subsequent RC5 brand-only planner/execution veto was corrected at d500212 under R5-FIO-24, with 234 focused methods and actual synthetic HP/3PAR captures. Final-source and physical qualification remain open. [POLICY-RECONCILIATION.md](POLICY-RECONCILIATION.md) records public evidence, exact affected owners and focused acceptance. Keep independent policy/effect/target/approval restrictions and SSD semantics; no alternate writer bypass is needed or permitted. Actual target authority, hardware and operator qualification remain separate and open. Historical receipts below retain their original source and results.

### Detection and existing alternatives

`capabilities.snapshot_tool_availability` checks GNU dd's version signature, the Flexible I/O Tester's version, advertised fio engines, status interval and thread help. It avoids mistaking the unrelated Python Fiona command named `fio` for the storage tester. A version string and help text are compatibility observations, not authenticity, a feature guarantee or proof a target/backend can execute.

The app has other deliberately scoped alternatives: `mkfs.ext4` / `mke2fs -t ext4`; `partprobe` / `blockdev --rereadpt` (with udev settle); and `journalctl` / `dmesg` for kernel observations. Freshness, feature and semantic equivalence need proof for each alternative; a matching name does not make all flags or evidence interchangeable. `smartctl`, `nvme-cli`, `sg3_utils`, `hdparm`, `blockdev`, `lsblk`, `parted`, `wipefs`, `e2fsck`, `blkdiscard` and other bounded helpers each have distinct roles. See [command builders](https://github.com/Julesc013/disktest/blob/75ff83f658c1d18e058910787a3d6544b6b2f268/disktest_core/command_builders.py), [operation registry](https://github.com/Julesc013/disktest/blob/75ff83f658c1d18e058910787a3d6544b6b2f268/disktest_core/operation_catalog.py) and [planner](https://github.com/Julesc013/disktest/blob/75ff83f658c1d18e058910787a3d6544b6b2f268/disktest_core/plan_model.py).

### Runtime recovery is narrower than pre-plan selection

When an actual fio read using libaio or io_uring fails, RC4 attempts **fio psync at depth one**, not an automatic switch to dd, and only for a recognized settled pre-transfer initialization rejection within the shared recovery guard. It rechecks the operation gate, target and range and closes only the corresponding compatibility finding after equivalent completed evidence. Other failures and ambiguous effects remain failures/holds. A successful earlier selection of fio does not imply that a later I/O failure may be silently retried with a different tool.

## 3. New F19: a real fallback opportunity is currently missed

**Observed on both exact RC4 and intake dev:** with the explicitly selected io_uring engine (not RC4's usual auto-libaio choice), a real fio development snapshot's io_uring engine was available in its engine listing but failed initialization in this environment with `Operation not permitted`. The kernel's `io_uring_disabled` value was 0; the precise cause of the denial was **not established**. The production Runner retained a terminated actor and complete output. The output began with a diagnostic text line followed by one JSON object reporting error 1 and **zero read/write bytes**. The existing predicate tries to parse all stdout as one JSON document, rejects the prefixed JSON and returns false. The intended synchronous alternative is therefore not selected for this representation.

An independent test-harness control split the exact same diagnostic and JSON into their respective streams; the existing predicate then returned true. A **separate explicit test-harness** psync read of the same pinned 4,096-byte regular file completed successfully and left it unchanged. This did not alter the product or demonstrate automatic retry. It demonstrates a false hold for this narrowly observed representation, not a data-loss event and not proof that every permission error should be retried.

- [Exact RC4 research receipt](receipts/fio-rc4-audit.json).
- [Exact dev research receipt](receipts/fio-dev-audit.json).
- [Assets, build and test context](receipts/fio-assets-and-test-context.json).
- [Amendment consistency checks](receipts/fio-amendment-validation.json).
- Existing synthetic mixed-fault controls: 11/11 passed in this audit; preserve them.

**RC5 acceptance:** extract a bounded recognized diagnostic prelude and one strictly parsed final JSON record without losing the original raw stream; require a recognized engine-init-only cause, zero read and write counters, no conflicting faults/short/drop/progress/ambiguous bytes, identical result and live target/range, a fully settled owned worker, an allowed read-only alternative, and the ordinary recovery gate. Prove the actual same-format case can proceed when eligible. Negative controls include generic path permissions, unrelated EPERM, EIO/media/path error in any order, partial or omitted work, malformed/multiple JSON documents, duplicate keys, output truncation, timeouts, live/unknown actors, prior progress, changed identity and failed or unsafe evidence sinks. No read error is converted to successful coverage by the compatibility parser. Treat F19 as a **P1 availability and correctness issue** with P0 safety constraints; implement it after the existing F01–F04 event controls and before broader backend expansion.

## 4. What fio adds, and what it cannot establish

| Capability | Value | Qualification limit |
| --- | --- | --- |
| Depth-one psync direct read | Same controlled sequential operation model across media with structured job output | May be no faster than dd; accepted direct-I/O constraints and exact bytes still need checking |
| libaio/io_uring | Multiple in-flight requests for devices that benefit; explicit engine/depth and achieved-depth statistics | Advertised != runnable; queue depth is not a performance guarantee and HDD/HBA overload is possible |
| Finite byte ranges and aligned tails | Supports one approved range, exact start/length and independently checked progress/completion | A count alone is not a complete range or target-identity proof |
| CRC32C sample write/read verify | Detects many corruptions across the written sample with block metadata; named read/write counters | Destructive on that range, not a full-disk test, not cryptographic authentication, not a long-term retention test |
| Compare known zero pattern | Checks the complete selected read range against zero after an actual qualifying zero write | Plain successful read or checksums of unrelated patterns cannot stand in for the comparison |
| JSON, progress, latency, bandwidth | Standard structured evidence, human-readable summaries and diagnostics | Counters must be strict integers and parsed with the job/exit/coverage contract; progress snapshots are not completion |
| Read-only guard | Additional fio-level check prevents declared write/trim jobs | Does not replace OS-level read-only access, code-owned effect validation or other tools' safety gates |
| `direct=1` | Requests non-buffered direct I/O, normally O_DIRECT on Linux | Does not by itself flush controller/drive caches or prove physical media persistence, secure erasure or actual HBA behavior |
| `end_fsync=1` | Requests an fsync after a fio write stage | Need observed completion plus DiskTest's separate required protocol barrier; no power-loss test or guarantee against dishonest/misconfigured hardware |
| Multiple fio versions/platforms | Practical packaged tests and potentially portable workload generator | Native OS discovery, target exclusion, identity, supervision and safety still require an independently designed backend |

The upstream fio manual says `--readonly` is a safety guard, `--status-interval` with JSON can produce several adjacent JSON documents, and synchronous engines do not automatically gain useful depth from an `iodepth` above one. It also documents the intended write/verify and direct-I/O options: [fio manual](https://fio.readthedocs.io/en/latest/fio_doc.html). Linux [open(2)](https://man7.org/linux/man-pages/man2/open.2.html) documents direct-I/O alignment and portability limits; [fsync(2)](https://man7.org/linux/man-pages/man2/fsync.2.html) describes the request and device-reported completion. Neither observation proves the physical path honored persistence during a power failure.

## 5. Proposed capability and degradation contract

Define small code-owned backend contracts for an operation's **effects and evidence**, reusing the existing registry and admission/ledger rather than adding executable plugins or a separate permission system.

Each candidate must declare: operation and permitted target class; observed executable identity and feature results; exact range, geometry/alignment and direct-I/O constraints; operation and effect; argv and process-custody strategy; parser and final-result contract; required flush/coverage; observable failure causes; timeout/settlement; validated alternatives; and whether a different candidate is preapproved or requires a new review.

1. Before workload approval, inventory the tools once in bounded, read-only fashion. Show the available operation, provider and reason. Do not run arbitrary workloads merely to discover a version.
2. Build the reviewed plan using supported capabilities and requested behavior. Separate `available`, `advertised`, `tested on this host`, `selected`, `unavailable`, `failed`, and `unknown`. Do not equate compiled, version-reported or container-smoke with target-qualified.
3. Record required, selected, attempted, completed and not-covered work separately. Continue separately permitted read-only/diagnostic work when the normal admission rules allow, while retaining every missing requirement and honest final result.
4. Before each effect, revalidate actual target identity, current use, backing, permissions, approved exact range, operation and process custody. Select a different backend only if its effect, target, range, verification and result contract are equivalent and currently authorized.
5. Auto-fallback after execution only for **known, bounded, settled, demonstrably non-transferring read-only initialization rejections**. Reassess identity/evidence before the retry; record both commands and close only the exact resolved capability finding.
6. Never automatically replay a partially completed or ambiguous write, discard, partition/filesystem mutation, self-test start or unknown worker. Read errors, data mismatches, transport/media faults, health changes and loss of log integrity remain visible.
7. Keep explicit engine selection meaningful: a requested/strict engine must not silently change. Auto mode may choose a documented equivalent; if user policy allows a fallback from an explicitly requested engine, show the change and require the appropriate existing review. Do not make an unreviewed fallback masquerade as the requested engine.
8. Keep exact native stdout/stderr bytes once in complete logs and preserve decoded diagnostics and provenance in normalized events. Incremental fio JSON framing handles bounded valid progress snapshots and one terminal result; parser/transport errors remain evidence limitations.

**Suggested display**, generated from the same capability model:

> Full read: fio / libaio, depth 8. If a known no-I/O initialization failure is proven and the worker stops, retry the same approved read with fio / psync, depth 1. Otherwise stop and retain the failure.

Do not expose raw implementation or silently downgrade behind the operator's back. Present detailed candidate/exclusion reasons in an expandable plan/doctor view and in the complete log; the ordinary screen should remain concise.

### Backend equivalence cannot be assumed

- fio and dd can be equivalent for a finite direct **read** only when the actual flags, exact range/offset/tail, error/exit handling, byte counters and actor settlement prove it.
- Neither a full read nor a firmware self-test establishes a full written-and-compared surface.
- dd's zero writer is not automatically equivalent to fio CRC32C sample verification, and a byte hash is not automatically equivalent to the existing fio verification format.
- A possible fio-based zero writer or non-fio verifier is a separately reviewed new backend: deliberate policy/preview, known zero data, exact no-create effect/range, flush sequence, completion/failure semantics, comparisons and actual qualification. No automatic post-write switch.
- A buffered read after direct-I/O refusal is a distinct evidence class. It may be informative if explicitly allowed, but must not receive direct-read credit or trigger an implicit new permission.
- Protocol-native flushes, self-tests and device identity cannot be replaced by a generic successful fio operation.

## 6. Additional tools: integrate narrowly

| Tool or class | Where it helps | Recommended scope |
| --- | --- | --- |
| fio | Qualified host workload and structured I/O evidence | Primary qualified workload backend; one reviewed function per contract |
| GNU dd | Exact finite sequential byte transfer/read and simple zero writer | Preserve and qualify existing read/write roles; no error-masking `noerror,sync` semantics |
| smartmontools | SMART/health, supported device firmware self-tests and logs | Continue with actual feature and exit-bit parsing; neither SMART pass nor long self-test replaces host coverage |
| nvme-cli | NVMe controller/namespace identify, health, self-test and protocol flush | Protocol-specific bounded commands, not generic ATA/SAS replacement |
| sg3_utils | SCSI inquiry, capacity, log pages, sense/protocol flush | Existing protocol-specific paths; sg read/verify for unusual sector formats is a separate project requiring sense, data/protection information and range proof |
| hdparm | Supported ATA identity and ATA cache-flush commands | Exact supported controller/path semantics; avoid broad ATA setters or security-changing commands |
| lsblk, util-linux, udev and kernel interfaces | Advisory listing, block topology, holders, mount and geometry checks | Complementary independent observations; unknown/missing backing remains restrictive |
| parted, wipefs, e2fsprogs | Existing approved temporary partition, signature and ext4 workflow | Metadata-altering and scratch-only effects remain separately gated; do not use fsck as a surface-test synonym |
| blkdiscard | Explicit selected SSD deallocation when eligible | Not automatically a zero write, comparison, secure sanitization or generic fallback |
| badblocks | Optional diagnostic scanning with multiple modes | **Do not enable automatically**. Write mode is destructive; “non-destructive” mode still writes and has interruption/data-risk limits. Needs an explicit reviewed scenario and direct-I/O/range/evidence contracts. |
| ddrescue | Specialist recovery and diagnostic copying to a distinct destination | Separate recovery workflow; destination writes, retry/policy, media health and operator intent differ from normal DiskTest qualification |
| ioping and other benchmark tools | Optional latency/performance investigation | Optional separate non-mutating or explicitly approved benchmark profile; samples do not establish full qualification |
| Python/C native I/O or protocol libraries | Potential reduced external dependencies/platform adapters | Only when their pinned descriptors, direct-I/O buffer alignment, errno and partial-read/write semantics, cancellation, flush, evidence, packaging and physical behavior are independently established. Not an automatic substitute. |

Do not add an alternative because it exists. A tool should earn inclusion by reducing a demonstrated limitation or improving evidence while retaining the reviewed procedure.

## 7. The supplied fio artifacts

All five provided Debian `fio_3.39-1` packages' exact SHA-256 digests match their respective [Debian trixie package download metadata](https://packages.debian.org/trixie/fio). Architectures: amd64 (x86-64), i386 (32-bit x86), arm64, ppc64el (little-endian POWER) and riscv64. They are not universal binaries, and architecture availability alone does not qualify DiskTest on those machines. The amd64 package declares glibc >= 2.38 and several distribution library dependencies. On this audit machine, extracting it showed missing shared libraries; it was **not installed or executed**. Prefer a distribution's package manager or an explicitly provisioned offline dependency set; do not silently install or run an untrusted user-writable binary with elevated authority.

The supplied `fio-3.43-x64.msi` matches the SHA-256 digest in the [upstream fio-3.43 release asset metadata](https://github.com/axboe/fio/releases/tag/fio-3.43). It is a Windows x64 installer; it was not executed, does not establish Windows 7/10 compatibility, and does not give DiskTest a Windows device backend.

The source ZIP has SHA-256 `0ca05864ac87178785430c9e8de978a34ada20acfd72cc9c98d72dfc1048fd00`. Its ZIP comment names upstream commit `14cb88074d190c5193ad062660ea31ce4aae57b0`. Every one of its **745 file blobs** matched the corresponding upstream Git tree `d8f3a5d70100cd23e5562a0a252a0443bdcb52e6`, with no missing or extra file blobs. The commit is 60 commits ahead of the official fio-3.43 tag. The archive has no Git history; its version generator therefore prints `fio-3.43` from the default even though it is a development snapshot. Record source commit, package/build and executable identities as well as `--version`; a version string alone is not reproducibility proof. Matching published hashes establishes byte identity relative to those published values, not a separate signature or malware audit.

A private uninstalled source build was used only for the ordinary-file investigation. The host lacks libaio development headers, so that build supports psync and advertises io_uring but does **not** include libaio. It cannot reproduce or replace the released RC4 libaio qualification. The official RC4 receipt separately records the native libaio supervision/coverage tests passing on its three interpreter lanes.

## 8. Actual ordinary-file investigation and limits

The separately compiled snapshot and actual production builders were used on fresh, owned, local regular files only. For each of RC4 and dev, 11 investigative controls completed with expected results: exact 2,101,248-byte sample write and CRC32C verification, untouched bytes outside that range, 4,198,400-byte psync full read with an aligned tail, the equivalent finite dd read, full zero-pattern comparison, rejection of a single altered byte, byte preservation on reads, refusal of a contradictory `--readonly` write, refusal to create an absent target, and correct reporting of the unavailable io_uring engine. The F19 supervisor observation is an **open defect**, even though the investigative test correctly identified it.

The published 61-check RC4 native-file harness was attempted in this environment but stopped before workloads because `mke2fs` is absent. The native async unittest run completed one io_uring observation and skipped four libaio tests. Ninety-two existing focused synthetic recovery, execution, unified-workshop and core-contract methods passed (11 + 43 + 16 + 22, with no skips). These results are not an RC5 release gate, cannot qualify 3.39 directly, and do not establish performance, controller behavior, media persistence or a physical disk pass. They must not be summed with overlapping RC4 method counts.

Reproduce the targeted audit after obtaining a separately reviewed fio executable:

```sh
python3 -B docs/0.9.0/rc5/audit_fio.py \
  --fio /absolute/path/to/fio \
  --output-dir /tmp/disktest-fio-audit
```

Use `--runtime-root /path/to/exact/checkout` to test an immutable source checkout. This creates and mutates only files in its own disposable directory. Results and missing dependencies must be retained, not recast as a pass of a larger suite.

## 9. RC5 delivery and qualification gates

Apply the [backend acceptance register](fio-capabilities.csv) alongside WP01–WP11:

- Add a native and deterministic red control for F19 and retain mixed-fault, unknown-actor and data-integrity negative controls. Implement/test the narrow proven fallback.
- Derive backend candidates and operator explanation from shared code-owned contracts, with separate selected/required/attempted/completed evidence. Avoid scattering platform and brand conditionals or parsing display prose for authority.
- Exercise actual released fio 3.39 on Debian 13, maintained distro builds, independently pinned fio-3.43 release and clearly labelled snapshot, real GNU dd versions, supported engines and busybox/missing-tool negatives. Fixture-only matrices and version strings do not replace native execution.
- Test psync/direct and actual libaio and io_uring where host permits. Capture an explicit unavailability result where blocked. Exact aligned tails, range overrun, engine rejection, JSON framing, telemetry, cancellation and worker/descriptor/lease custody all need controls.
- Prove same semantic outcomes and exact bytes on disposable regular files and authorized guest block devices. Compare before/after software overhead and sample-size/depth scaling; benchmark representative named workshop HDDs/SSDs/HBAs only on authorized expendable hardware. Do not infer performance or physical safety from a temporary file.
- Run the full suite with dependencies genuinely available, each supported Python, Debian first, named Linux/guest/SELinux/rescue lanes. Update simulator/no-fio workflows, planned and observed commands, screenshot gallery, operator docs and final conclusion wording from exact source.
- Stable 0.9/1.0 still requires named actual workshop hardware, OEM/sector/HBA restrictions and unassisted operator acceptance; absent external environments limit claims rather than becoming fake passing lanes.

See [PLAN](PLAN.md), [delivery](DELIVERY-AND-COMPATIBILITY.md), [UI/UX](UX-AND-DOCUMENTATION.md), and the [fresh-session handoff](IMPLEMENTATION-HANDOFF.md) for the wider programme. Do not confuse an existing RC4 qualification, this investigation or a proposed backend with a passing RC5 release.
