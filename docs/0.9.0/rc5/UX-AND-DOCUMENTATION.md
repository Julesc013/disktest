# RC5 interface, first-use tutorial and demonstration plan

**Current navigation (7 December 2026):** the observations in this document retain their original intake/source scope. Use [COMPLETION-PLAN.md](COMPLETION-PLAN.md), [completion-register.csv](completion-register.csv) and [TEST-PLAN.md](TEST-PLAN.md) for current implementation, remaining acceptance and evidence. Historical defects and proposed contracts below are not all present-day failures or completed features.

**Status:** verified RC4/current-dev observations plus proposed UX contract. Read [design](DESIGN.md) and [plan](PLAN.md) for implementation boundaries. This is a terminal application; “screens” below are actual views, menus, prompts, transitions and machine-output contracts, not a promise of a GUI.

## 1. What the user sees today

The [published RC4 gallery](https://github.com/Julesc013/disktest/blob/v0.9.0-rc.4/docs/TERMINAL_GALLERY.md) contains 75 actual synthetic journeys (including an authentic historical comparison), 179 PNG viewport captures, 555 prompts, complete stdout/ANSI and printable transcripts, and source-bound manifest. It covers normal HDD/SSD, small terminals, line and keyboard controls, work-order review, options, several settings, exception decisions, pause/quit/retry, recorded recovery and many restricted/failure conclusions. The operator notes, [README](../../../README.md), [INSTALLATION](../../INSTALLATION.md), [SETTINGS_AND_POLICY](../../SETTINGS_AND_POLICY.md), [WORKSHOP_PROCEDURE](../../WORKSHOP_PROCEDURE.md) and [diagnostics guide](../../DIAGNOSTICS_AND_LIMITS.md) already provide tutorial/reference material. A full first-use journey is still spread over several long documents.

The runtime at intake dev is newer than those screenshots (four module hashes differ). I captured seven **current-dev** journeys using the real capture harness; 16 images, 41 prompts, all expected exits. [Intake gallery receipt](receipts/gallery-intake.json). These are not a complete refreshed release gallery.

Examples of what actually appeared:

![Actual current dev synthetic review/start on an 80-column terminal](receipts/visual/keyboard-80x24-start.png)

The work-order context and physical target warning are visible, and Start defaults to No. The repeated review choices consume lines and the long action row wraps at 80 columns. Visual hierarchy is much better than the old flat optional settings list; keep the useful context while making navigation more concise.

![Actual current dev synthetic options screen](receipts/visual/keyboard-80x24-options.png)

The Options groups and separate zero Back action are sensible. Repeated parent prompts and contexts above the menu can obscure where the user is. The claim “optional evidence file” needs a clear distinction between default-on logging and the opt-out. The settings group should show selected values, effective applicability and changed-from-default state consistently, with one location for every setting.

![Actual current dev frame labelled settings-output / logging-detail by the old capture generator](receipts/visual/settings-output-logging-detail.png)

This last frame is a demonstrated screenshot-label error, not a mockup: it is the first startup Log level prompt at byte offset 486, not the later settings editor. The later target-session options log prompt occurs after the display-detail question. The generic first-label regex in tools/capture_startup.py matches both and keeps the first. It also illustrates the present simulation default None rather than operational debug. RC5 must produce evidence of the *correct screen state* with the selected level and user task, not merely a PNG with matching bytes.

### Measuring output density

Published RC4 capture manifest: first Start in the 80-column HDD case follows 92 printable lines and 6 prompts; SSD 96/6, 40-column HDD 141/6. Its named concise and normal 80-column startup cases both show 92/6; concise is not substantially less dense at startup. The old comparison has 94 lines/6 prompts on a different source; this is a descriptive capture, not a controlled speed/usability claim.

The [new intake mode matrix](receipts/baseline.json) used exact current dev, synthetic fixtures and noninteractive regular output, no file log for the screen comparison. These are actual captured line counts and byte counts under the test environment:

| Output | Successful SATA SSD screen | Persistence HOLD screen |
| --- | ---: | ---: |
| Concise | 250 lines, 13,531 B | 238 lines, 12,336 B |
| Normal | 370 lines, 19,053 B | 351 lines, 17,852 B |
| Verbose | 3,266 lines, 311,951 B | 2,889 lines, 274,997 B |
| Debug | 682 JSONL records, 471,718 B | 600 JSONL records, 414,424 B |

With normal display, the successful SSD's activity files ranged from ~48 kB concise to ~63 kB normal, ~322 kB verbose and ~477 kB debug. File/display are independent and amounts vary with actual events and paths. The much larger modes are intentional; user wants full evidence, not truncated “debug.” The current console and journal still disagree on some inclusion policy (see F01–F05 in [report](REPORT.md)). The 40 synthetic results retained expected dispositions; they do not prove every rendering or machine failure boundary.

## 2. RC5 interaction design

### 2.1 One novice workflow, clear expert entry points

At entry, identify version/delivery, whether simulation, and required host capability succinctly. A user must immediately know they are in DiskTest, where evidence will be recorded and what to do. A pure helper does not become the wizard. When a human chooses the wizard, the default adaptive/stock/basic advisory listing appears before the drive-selector, with clear label/provider and next step. The selected log default is visible; use explicit one-choice recording setup, no repeated yes/no question.

Then select the physical drive (blank unless an explicit ref was supplied). Show compact table and exact identifier/serial/capacity; filter/refresh/page, direct stable identifier. Mark current usage/layout observed/unknown, not inferred free. Keep the selected row and fresh identity comparison prominently visible; incorrect/stale selection returns through a clear fresh list rather than treating it as approval. Mounted/system/active/unknown necessary state is a hard restriction and has actionable next steps. Partition/signature warnings explain possible existing data and the specific reviewed changes. Never mark an unrelated disk safe.

Next review work-order and procedure using a compact consistent step/state language: status selected / required / conditional / not applicable / unavailable / held, what will happen, what evidence is missing, exact effect scope. Show target/path/serial and essential effects at review and at the deliberate Start decision. Authoritative exact commands and detailed evidence are one visible Details action away. A late expert edit invalidates only affected approval and re-review scope, never grants permission. Changes to display/log settings must not alter evaluated operation or scope.

### 2.2 Navigation rules

- Consistent hierarchy: review root; Options (Test coverage, Run behaviour, Display and recording, Startup/inventory if editable for future/reselection, Advanced); Details (procedure, exact commands, observations/health, requested read-only recheck, scoped exception details). Clearly identify current group and parent. Do not duplicate whole menus in help; show the available actions at the question once.
- Separate navigation footer (0 / Back, Help, Quit) from numbered editable fields. Use stable action IDs; visible indices map to the displayed snapshot, not hidden positions or stale lists. All currently accepted meaningful expert words are either visible or documented aliases for a visible action. Keep labels and defaults consistent between line and keyboard.
- Deliberate keyboard focus (arrows/Tab/mnemonics); Enter selects focused choice, reset consequential choices to safe No on each fresh decision. Plain line mode uses bracketed defaults. No accidental approval from queued typeahead or pasted responses, resize or new prompt generation. Escape/Back returns exactly one parent; root review stays open.
- At Start, “No” / default means no new workload. Preserve the protected default-No Quit question and return when declined, or deliberately improve the wording while keeping the two-step protection and positive repeated-Enter controls. Do not introduce a default that exits or approves by accident. Ctrl+C during an active stage pauses/interrupts under the actual custody contract; during input opens safe controls. Resume an already approved settled stage by Enter only when appropriate; no new effects granted by Enter. Skip required evidence is incomplete, not PASS.
- Common result view from authoritative outcome: compact Result, Why, Next, target, relevant effects and evidence. Make verdict and first actionable next step readable together at 80×24; details/health/ranges/assessment/report delivery available below or on demand. Do not repeat identical data in two unrelated output paths. If file/output delivery failed, distinguish it from a device failure. No color-only meaning.
- For concise, use a bounded owned menu region with local redraw; preserve relevant scrollback and no whole-terminal clears. Initial viewport retains target/decision, active log, and short actions. Normal should retain useful scrollback and a comfortable density; verbose retains complete human semantic evidence independent of layout. Debug is a stream, not a menu screen; separate validated human control TTY and no machine-output text contamination. Unsupported ANSI/width or redirected use falls back to plain display without lost warnings or control.

### 2.3 Settings and copyable details

Each setting row carries label, explicitly selected state, effective state/reason, applicable units/range, default, origin and editability. Required or prohibited operations are visibly locked with explanation; no confusing inactive toggle. Editing a parameter is transactional, invalid value keeps previous settings. Reuse the canonical setting registry for CLI/help/JSON schema and the editor. Group settings coherently; Advanced shows actual operation selections and parameters, not a second permission model.

Keep exact copyable command vectors (including long/Unicode/spaces) intact even if a token exceeds the ordinary width. Preview commands, executed commands and retained historical commands are explicitly different. The complete debug log includes important typed settings transitions, actual decision/validation and source; human display can compact presentation without changing data.

Configuration/discovery: show active route and current version/build, profile scopes, log path/choice, inventory provider/fallback and applicable tools. Provide clear errors for missing Python/tools, incomplete extraction, bad preferences/policy, unsupported OS, privilege/trust or unavailable machine control. Suggest the next safe exact action using current route/prefix rather than hard-coded /usr/local for every install. No package/source-layout details in ordinary wizard unless relevant to remedy.

## 3. Every screen and meaningful transition

[screens.csv](screens.csv) is the required screen/state register. Rows cover every distinct view and meaningful transition known at intake plus planned RC5 screens. The implementation must additionally generate/check one screenshot entry per reachable editable setting, step and dialogue form from the canonical registry. New screens, action IDs or settings fail the gallery completeness check until deliberately recorded. Use explicit not-applicable only with reason and a relevant boundary control. The register is a design checklist, not a completed gallery.

Examples of required screen families:

| Journey area | Required surface coverage |
| --- | --- |
| Open / install | Source and pyz entry, installed and wheel entry, version/help, prerequisites/doctor and machine document, config show/validate, managed status, preview/apply upgrade/rollback/recover/uninstall, PATH/permission/conflict errors |
| Invocation evidence and startup | Five log choices, default/none/destination/errors/changes, adaptive/stock/kernel/custom/none and timeout fallback, cancellation and unresolved actor, clear log saved/partial receipts |
| Select and observe | Blank list, filter/page/refresh, no row/exact path, wrong reference/stale selection/target change, identity/layout/health and current-use/system hold cards, recovery accept/decline |
| Review | Work order Yes/No, correct allowed scope, plan/details (all detail pages), Start default/no/quit loop, help, scoped exception accept/decline/limited/unavailable, changed plan |
| Options | All top-level groups and Back; each setting editor and invalid/range/help/locked state; individual operation view, required selection, typed parameter, report path; safe display and log transitions, inventory configuration |
| Execute and settle | Running live/plain progress, quiet command/excerpts, pause/resume, protected quit/skip, cancellation/timeout, unavailable tool/fallback, identity/safety stop, sink failure, unresolved work and recovery |
| Final | Each canonical outcome PASS/FAIL/HOLD/incomplete/transfer/safety stop/interrupted, no-work/inspect/plan, result-first, complete details, report Save and errors, delivery close, return or new run |
| Machine / expert | Strict JSONL success and every relevant failure/early error/signal, separate interactive control, doctor/config machine document, all five file log choices independent of all four display levels; actual sample outputs and schema explanation |

### 3.1 Actual capture contract

Replace brittle first-label/first-match screenshot tagging with explicit screen, state, action/decision occurrence and source-bound capture markers. The capture harness must know the screen ID and actually assert expected context, selected value/choices/default and relevant warning before saving the image. Preserve exact raw bytes, printable transcript, current viewport and terminal dimensions, prompt/action/response IDs, event/log file(s) and SHA-256; record selected input mode, terminal palette and expected result/exit. Render through the actual program and terminal replay, not fabricated output. A screenshot of debug machine text is illustrative; validate its full underlying JSONL with strict parser/sequence/stream checks. Capture an actual human control terminal for interactive debug.

Required gallery:

- One actual primary capture of each screen/state in screens.csv using synthetic targets, at 80×24 or 80×50 as appropriate, plus complete runnable end-to-end journeys from download/install to conclusion. Use actual safe disposable installer paths for install/status screenshots.
- Critical select/review/approval/options/pause/quit/result screens on 32 or 40-column narrow terminals, 60, 80, 100, 120 and 160 (wide human prose capped at 100); 24-row and taller views, resize mid-menu/transfer. Exercise ANSI/TTY, plain line/TERM=dumb, no-color, light/dark palette, Unicode/wide combining characters, redirected output and separate debug control route. Use targeted pairwise variations, not a claim of every possible terminal.
- All 43 existing synthetic fixture verdicts retained (extend for newly identified states: active/system use, layout, reselect/provider/hang etc.). Screen and file level matrix includes two representative full procedures (ordinary HDD/SSD), a restriction and a failure, all 4×5 combinations, prompt-heavy journeys and explicit none/default/segment changes. Verify no lost critical warnings, correct exit/disposition, exact stream hashes and no duplicated/missing events. Retain current fault corpus, independent positive controls and actual native regular-file evidence.
- Captures are generated after final runtime/capture-generator changes at the new immutable candidate version. An independent manifest verifier checks appropriate state IDs/coverage, whole authored runtime tree, image/transcript/viewport hashes and exact bytes. It must reject the present first-label miscapture even if hashes match. Archive historical version-specific galleries transparently; current docs point to current candidate, not an old screenshot with new title.
- Add a compact gallery index by task (first run, safe use, options, restrictions, interruption, reporting, installation), searchable screen IDs and directly linked example buffers/logs. Offer actual complete concise, normal, verbose, debug examples for the same synthetic success/failure, with a short readable schema/format guide and no private workshop data. For complete files include correct extensions and how to inspect JSONL. Raw native bytes are preserved losslessly; explain that a saved normal screen buffer is a summary, not complete command evidence.

### 3.2 Measurable UX acceptance

Record initial same-scenario startup line/prompt count and time separately from the advisory inventory and intentional logging setup. Improve unnecessary repetition (especially concise startup versus normal, currently both 92 lines on the named 80-column journey), with a target of fewer repeated context/menu lines and no regression of safety meaning. Do not set a prompt-count goal that would remove necessary review. At common widths the current question, selected target and consequential effect/choices/default are visible/reachable; no inaccessible hidden option, duplicated prompt or clipped required label. Test field validation/back/quit loops with repeated Enter and keyboard focus.

Run a small **unassisted task pilot** before stable (suggest at least three first-time users and two experienced operators, synthetic workflow first; report actual sample size, no population claim). Give a download link and task, not live coaching: choose correct format; verify version; try without install; install/update/uninstall; discover log path/level; select and match target; identify blocked/system and data warning; review required coverage/change setting; decline Start/quit safely; interrupt/resume; interpret HOLD versus FAIL/PASS; save/read report/log; find config/help. Record completion, assistance, errors, misunderstood terms, time and comments. Zero mistaken approval/wrong-target selection or bypassed hard hold under the test protocol; repair repeated confusion and rerun relevant task. Actual physical workshop cases require authorized expendable targets and separate evidence. Screenshots and automated PTY cases are strong design feedback but not operator acceptance.

## 4. Documentation deliverables and maintenance

The newly linked [quick start](../../QUICKSTART.md) documents existing routes explicitly. RC5 implementation updates it from actual final bytes. Provide a consistent version-neutral README as the landing page: what it is, limitations, try simulation, choose delivery, safe workflow and links. Put detailed step/tutorial and screenshots in the start guide and gallery rather than growing a release-specific root monolith.

Required current docs at freeze: README, installation/update/rollback/uninstall and ownership, launcher/startup provider/config, CLI reference generated/checked from current grammar, settings/policy/config customization, workshop procedure & safety/admission, diagnostics/command/evidence/exit guide, log/JSONL schema and examples, report/recovery, support and qualification matrix, architecture/source-owner guide, tests/build/release/contributing, changelog/release notes, verified full gallery, roadmap and source-bound development checkpoint. Provide actual novice examples for source/pyz/installed/wheel and expert script/config wrappers; avoid invented paths, old flags and untested examples. Explain migration and unsupported routes and how to get help with redacted evidence.

Keep archived released notes, captures and original receipts anchored to their original versions. Current docs must separate implemented results, proposed RC5 features and unknown/external gates. The gallery should consume the same setting/verb/screen catalog and tests as actual code, with independent state/semantic assertions. Require every published tutorial command and link to be verified on the intended package/host. No fake examples of actual disk results.
