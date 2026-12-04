# DiskTest 0.9 synthesis: operator interface and companion integration review

Date: 4 December 2026. Scope: planning and verification of supplied artifacts; no production implementation, installation, Git change, publication or hardware qualification.

## Findings that should change the consolidated plan

### UI-SYN-01 — Resolve the root Escape contradiction explicitly

The authored UX audit says root-review Escape keeps the current review because there is no invisible parent (`research/ux/UX_AUDIT_AND_INTERACTION_CONTRACT.md`, §4.3, line 146). The stored preview markup says Escape opens protected Quit at review, and `research/ux-preview/preview-checks.json` records that behavior as a passing check. The main amendment does not settle that discrepancy explicitly. Both can be implemented safely, but leaving both normative causes contradictory tests.

Selected consolidation decision: Escape returns one declared level from a subview or cancels a draft field; at root review it stays on review because there is no parent; Escape at Quit declines quitting and returns to the pending state with safe focus. Explicit visible Quit/q opens the protected default-No confirmation. Escape during active work cannot silently cancel. Display the applicable behavior in the current footer. This supersedes the historical preview's root-Escape-to-Quit check. The textual contract and terminal tests now govern.

### UI-SYN-02 — Give the textual contract precedence over the incomplete preview

The attachments contain `state-markup.json` and `preview-checks.json`, but no `disktest-090-controls.html`. The receipt identifies an external `/workspace/disktest-090-controls.html` hash and states that browser layout/native keyboard behavior were UNVERIFIED; its tests used a minimal DOM adapter. The pasted amendment response literally contains “An error occurred inside the visualization.” These materials are design evidence only. They do not constitute a usable delivered preview, a working terminal interface, browser acceptance, or novice acceptance. Preserve them as historical design records and implement/test the textual state contract against the actual terminal runtime.

### UI-SYN-03 — Settle one navigation vocabulary and one settings hierarchy

The main amendment/pasted response select Options, Details, Change drive and Help, with three ordinary groups: Test coverage, Run behaviour, Display and recording; Advanced holds lower-level controls. The subordinate UX audit example uses Plan/Diagnostics/Advanced and slightly different group labels. Consolidate these aliases without displaying every synonym as a separate top-level action. Recommended main review: Yes, No, Options, Details, Change drive, Help and Quit. Details provides purpose-based plan, exact planned commands and observations. Advanced is inside Options. Retain existing full-word `settings`, `plan`, `commands`, `investigate`, `exceptions` as documented semantic aliases or explicit Advanced actions; do not create two independent control paths.

Use stable semantic IDs internally. Numeric aliases, where helpful for many peer items, resolve only against that displayed snapshot and may not accept an omitted/inapplicable row. Numbers are not persisted operation identity. This reconciles the audit's stable-ID requirement with the amendment's consecutive visible numbering.

### UI-SYN-04 — Make pending controls and durable output different layers

The base plan §10.3 requires Result / Why / Next at the end; amendment §5.2 requires it before detailed coverage. Satisfy the operational purpose with an immediate concise stop/result card, followed by optional detail. If detail follows in normal terminal output, finish with a compact outcome/next-action footer rather than another full duplicate dossier. No continuing diagnostic dump may bury the only actionable result.

Only the active interaction region is redrawable. Preserve an append-only human record of accepted material changes, approval, command transitions and final outcome above/below it. This makes the “preserve terminal history” requirement compatible with bounded No→Quit-No redraws when logging is off. Runtime containment must not wait for a renderer or input loop.

### UI-SYN-05 — Preserve explicit privilege boundaries even when the launcher itself is started under sudo

The base plan requires user-privileged inventory and root-controlled permanent engine paths, but “run listing as the calling user” is underspecified for `sudo disktest`, a root login shell, preserved user environment and system-installed launchers. Select a concrete rule before shell code is written. Recommended default: optional user shell providers run before elevation in the user-owned shell hook; a launcher already elevated must not load/execute a user-writable provider, user startup file, user-controlled installation manifest or arbitrary environment-selected program as root. It can skip convenience listing or use the explicitly trusted system route. Root's deliberate selection of an administrator-managed provider is a distinct trusted configuration.

Tests need actual identity/path ownership cases, not merely a mocked `sudo` word: user-owned interpreter/runtime/config/parent symlink; inherited `LSBLK_AUTO_REAL`; `SUDO_UID` ambiguity; unavailable elevation; bare direct engine invocation; and ordinary user alias→listing→selected engine privilege policy. Neither the display nor its installation record grants destructive authority. Do not add automatic setuid helpers or sudoers changes.

### UI-SYN-06 — Specify change-drive and late-save transactions before wiring their buttons

Current 0.8.5 `Back` with an active log terminates at `disktest.py:12384–12398`; the inherited UX audit already demonstrates this. Choose a single initial 0.9 behavior: close/finalize the old target-bound session and open a distinct reviewed target session while remaining in the UI, or explain the required new invocation and route through protected Quit. A button named Back must never be the hidden exit. After an active test, Change drive is unavailable until worker termination/activity state and required cleanup are established.

Late Save evidence must state which earlier data exist in memory, which were never retained, the observation time and the destination. It cannot reconstruct a full earlier native log. Use the existing output-file identity/collision/target-storage guards. On save failure, keep the displayed result and distinguish unsaved evidence from a device fault; failure to satisfy a job-mandated reporting requirement remains a separate unmet requirement. Do not let merely opening Log detail enable recording.

### UI-SYN-07 — Freeze machine interfaces separately from new friendly wording

The baseline has `--doctor-json`, which is a host/tool inventory, not a qualification result (`disktest.py:12034–12078`, parser at 11707–11708). The new versioned qualification report must not silently repurpose it or expose recovery-file internals as the public schema. Specify outcome/exit mapping and stdout/stderr behavior before implementation: human wording can improve while canonical result values and current exit meanings remain stable. Add separate report schema_version and report_type, explicit unknown/null values, integer byte ranges and exact approved profile identity. No launcher inventory or ANSI controls may contaminate an existing machine-output stream. Qualification export is an opt-in file report; a new streamed JSON/stdout interface is separate scope and is not implied by this plan. File logging/reporting stay opt-in.

### UI-SYN-08 — Preserve the component bytes while supplying current integration instructions outside them

The frozen standalone companion README recommends replacing an existing lsblk alias/function during manual setup (`review/lsblk/README.md:5–12`). The new integrated installer contract requires reuse first and no implicit binding takeover. Do not edit the frozen README to reconcile this. Put the authoritative integrated setup instructions and precedence in the outer distribution README; present the embedded README as the standalone 2.0 manual. Replacing a selected binding is an explicit component/shell activation action with a preview and backup, not a side effect of DiskTest installation.

The original asset `lsblk-auto-2.0.zip` remains unchanged. A `2.0.0` distribution must be clearly named and map package version 2.0.0 to runtime version 2.0. An outer package or separate support asset may add the installer; it may not silently insert support files into the original ZIP. Do not resolve product identity with generic repository source zipballs or the repository-wide latest release.

### UI-SYN-09 — Finish the transaction model at the file boundary

The retained integration plan already specifies staging, managed blocks, ownership, backup, concurrent edits and rollback. Make its tests concrete: two installers competing; a changed managed file since installation; symlinked destination/startup file; installation interrupted between stage and activation; partial rollback; preservation of permissions and existing unrelated text; relocation of portable installations; one-product uninstall leaving the other runnable; and external-provider references never becoming owned files. Atomic rename of one path is not an atomic multi-file transaction. Use a small recoverable transaction journal and activation point if needed; do not claim universal all-or-nothing writes across arbitrary filesystems. No new package-manager framework is warranted.

### UI-SYN-10 — Distinguish release gates from an unlimited compatibility promise

The inherited acceptance matrices are proposed, not executed integration tests. Five unfamiliar operators are a formative design sample, not a statistically meaningful safety or population-accuracy estimate. Name the supported shell/interpreter/terminal/tool/connection envelope. The original companion targets Python 3.8 source compatibility but some test harness code requires newer Python; running those tests on 3.12 is not proof of every interpreter. Ten seconds is an initial proposed overall inventory budget, not measured hardware startup latency. Retain the self-contained direct runtime and safe line mode where a richer terminal/provider route is unsupported.

Do not silently weaken a blocker to meet a next-turn date. If implementation and deterministic tests complete before named hardware/human evidence exists, call the artifact a software-complete candidate with the remaining gates named. Missing evidence is not a newly discovered software failure; it is also not a passing gate.

## Fresh verification in this review

All tests below ran against the supplied unchanged lsblk-auto runtime under Python 3.12.16. No physical device was opened. These results verify the old companion, not the planned new launcher/installer/UI.

| Check | Fresh result | Receipt |
| --- | --- | --- |
| Archive identity | 3/3 archive copies have SHA-256 `7f82119bb3205ba2aec1347e3e357f8c99d2eae5e7a885449b75d1fc0a32c367` | `frozen-equality.json` |
| Extracted member equality | All 30 original members match across all three extracted copies | `frozen-equality.json` |
| Focused synthetic regression | 43 methods passed | `focused.stderr.txt` |
| Main frozen output oracle | 16 configurations × 10,000 widths = 160,000 comparisons passed | `golden-results.json` |
| Supplementary Unicode oracle | 2 configurations × 10,000 widths = 20,000 comparisons passed | `unicode-results.json` |
| Mock native/process/PTY suite | 23/23 scenario groups passed | `process-results.json` |
| Test commands, statuses, timing | All four commands exited 0 | `test-receipts.json` |

Runtime SHA-256: `7353784acbc85ce30788566a76e894ba18839371aa3825c3ba74110a260803ad`. The aggregate 180,000 width comparisons are two oracle runs, not 180,000 independent scenarios. No oracle was regenerated. No live terminal mode, shell integration, installer, browser preview, novice participant or physical-drive qualification was freshly performed by this review. Historical receipts retain their original dates and scope.

## Retained code defects and required corrections

These are source-confirmed/inherited reproduced findings, not newly discovered defects in this turn. The parent runtime/evidence audit handles fresh core-engine checks.

| Baseline behavior | Source | Required correction |
| --- | --- | --- |
| Binary-looking review accepts hidden navigation words; invalid input describes only y/n | `UI.question`, 2780–2908; review 12302–12344 | Visible semantic actions; valid-value feedback from the same action model |
| Essential review controls use faint `secondary` styling | Review line 12302; UI roles 2365–2375 | Normal readable emphasis, textual focus, no color-only meaning |
| Settings menu disappears after edits, leaving detached row/prompt | `settings_menu`, 8974–9052 | Parent/focus retention, bounded active panel, concise change record |
| HDD menu omits index 5 while accepting it | `settings_rows`, 8956–8971; parser 8987 | Visible snapshot and accepted action set agree |
| HPE additional-read editor uses generic/default preference rather than effective required full read | `settings_rows`, 8947–8954; editor 9026–9037 | Requested value, effective value, reason and editability derived from planner |
| Nested step editor says Return to plan when actual parent is Settings | `edit_steps`, 8895–8898; caller 9024–9025 | Explicit parent destination |
| Log detail is editable while no save action exists in that panel | `SETTING_SPECS`, 8658–8659; settings 8970 | Enable-first action or clearly future-only preference |
| Logged Back exits without a protected quit decision | 12384–12398 | Explicit Change drive transaction or protected new-run exit |

## Minimal consolidated interface contract

One code-owned Panel/Action/Setting projection consumes the authoritative plan. It declares title, target context, purpose, allowed actions, local keys, current focus/default, parent, current effective values, availability/reason and consequences. Keyboard and line modes only translate input and render that projection; neither grants authority independently.

Keyboard mode: arrows/Tab move focus, visible letters focus their action, Enter activates. A mnemonic alone never approves or changes a setting. Line mode: y/n and visible short/full action labels are submitted with Enter; it advertises no unavailable key navigation. Color is independent of mode. Consequential state changes reset to No, establish a new input generation and discard obsolete queued events. Repeated Enter cannot approve or exit absent a fresh affirmative selection; deliberately focusing Yes and then pressing Enter is the intended scoped approval. The guarantee concerns safe defaults and prevention of queued/cascading consent, not disabling deliberate keyboard approval. Bracketed paste is text data in appropriate fields, never approval events; do not claim that all unbracketed paste is distinguishable from typing.

Start or material delta: one deliberate Yes approves the exact reviewed admissible scope. No opens protected Quit, default No; No there returns. At stage boundaries the optional pause uses Enter to continue already approved work. Focus/navigation never starts or stops work. EOF, HUP, TERM and unusable terminal have bounded termination semantics and no unanswerable prompt loop. Actual worker pause/quiescence claims come from the supervisor, not a UI label.

Required, conditional, optional and unavailable are plan states; completed, failed, interrupted and not run are execution states. Do not collapse them into one Boolean. A control's displayed state must match the evaluated procedure; unsupported geometry or active-use restrictions cannot be overridden by a UI checkbox. Expert step omission cannot erase the original requirement or manufacture PASS.

At 60/80/100 columns and 24 rows the pending decision shows the target, effects, safe default and action controls together for named normal fixtures. Long exact identifiers remain available without misleading truncation; short-height fallback remains operable. Test actual PTY events, light/dark/monochrome palettes and output failure. A screenshot or static mockup does not prove input behavior or understanding.

## Reading and evidence boundary

This review read the complete dedicated UX audit and integration audit, main amendment/Rev2 UX and integration sections, relevant base-plan sections, pertinent baseline implementation, all source code of the four executed companion tests, the stored preview records, direct user requirements at the end of `LSBLKnDISKTEST.txt`, and relevant pasted-response sections. It used the retained 113-item source inventory and original complete-read receipt for the rest of the 205 KB historical LSBLK discussion; it does not claim a fresh line-by-line reread of every repeated historical exchange. The retained UI viewport text was inspected; no new original-theme or image-based contrast measurement was performed.
