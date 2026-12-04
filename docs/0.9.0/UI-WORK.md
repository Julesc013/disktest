# DiskTest 0.9 operator-interface development

This file records the isolated R3-13/14 work. The root development checkpoint
remains `docs/WORK_0.9.0.md`; the immutable planning handoff remains unchanged.

## Exact commands

Parent source: `dc0117619f7166b33929b17ec4bb6906f1b13c5a`.

Generic prose wrapping inserted real newlines into long invocation paths. A
dedicated argument-vector renderer now preserves shell quoting and one logical
command line, including a long administrator reinvocation. Planned and captured
commands identify their provenance separately. Ordinary prose keeps its width
limit. Control-bearing arguments are shown as escaped data and are explicitly
not presented as a copyable command.

Validation: `test_ui_09.py` 4/4 and inherited `test_ux_regressions.py` 19/19
passed under Python 3.12.16. The latter includes the previously failing long
administrator-invocation regression. No physical device was accessed.
This increment does not implement terminal input or close the UI acceptance gate.

## Semantic input adapter

The shared code-owned `UIAction` / `UIPanel` projection now drives terminal
focus and line choices. `--input-mode auto|keyboard|line` is a presentation-only
setting. Unsupported/noninteractive terminals fall back to line interaction;
`NO_COLOR` does not disable keyboard navigation. The decoder bounds split
CSI/SS3 and UTF-8 sequences, bracketed paste, input size and unfinished paste.
Mnemonics focus only; Enter submits one action. New decisions discard queued
TTY responses and reset focus. Paste cannot submit a choice. Escaping a draft
or protected Quit is distinct from submitting a default. The root-review
caller must explicitly select `escape_value="stay"` in the next increment.

`ControlInput.feed` / `poll` are nonblocking so Runner can retain its selector,
deadlines and custody. Runner integration deliberately waits for R3-04's
process-control changes. A local owned prompt region redraws without clearing
the screen; resize begins a fresh region to retain preceding history. Saved
terminal attributes are restored on normal, EOF and catchable termination
paths. No claim is made for SIGKILL or power loss, or for authenticating human
intent from unbracketed input.

Validation: 21 `test_ui_09.py` methods (including 12 real controlling-PTY
methods), 21 inherited settings methods, 12 prompt methods and 31 interruption
methods pass under Python 3.12.16. PTY evidence covers focus-only mnemonics,
Tab, split arrows/UTF-8, nested/root Escape, protected repeated Enter, paste,
queued submissions, resize/history, line fallback, EOF and SIGTERM restoration.
The first false-TTY mock exposed a missing descriptor check; the adapter now
requires both the stream's TTY report and `os.isatty(fd)` before using the fd.

## Effective settings and parent navigation

Options now has three numbered groups: Test coverage, Run behaviour, and
Display and recording. A separate visible Advanced action opens the existing
per-step editor. Every group's index is generated from the rows shown in that
snapshot; the old invisible HDD discard index has been removed. Nested Back
returns one level and keyboard focus returns to the edited row. Line Enter
still returns safely. Accepted edits record a concise before/after statement.

The setting projection carries requested preference, evaluated effect, reason
and editability. HPE's policy-required full read is explicitly required, with
no ineffective No toggle. Log detail is inactive while recording is off;
exploring that row cannot enable a file or change an inactive preference.
Presentation-only edits preserve authority; plan and coverage changes invalidate
the corresponding previous approvals. The explicit Enable recording handler
uses existing guarded log creation and discloses unavailable earlier output;
its main-session lifetime integration is in the next increment.

Validation: 26 new UI methods and 90 affected inherited methods pass on Python
3.12.16. The inherited menu input sequences now follow the visible hierarchy;
their configuration, coverage, authority and no-file assertions are retained.
New cases separately establish effective HPE coverage, disabled log dependency,
snapshot-only rows, parent context/change history and presentation authority.

## Next increments

Implement root Options/Details/Change drive/Help/Quit navigation, the explicit
pre-execution target-session transition and result-first presentation. Adapt
the source-bound capture journeys to the visible menus and retain separate
keyboard event/visual evidence.
