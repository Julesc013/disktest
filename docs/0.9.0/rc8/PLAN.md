# RC8 — operator-oriented transcript hierarchy

Owner direction, 9 December 2026 (AEDT). Start from the complete current RC7 development source, not the published RC6 runtime. RC7 has no published tag at intake. Owner update, 10 December 2026 (AEDT): this unpublished RC8 working scope is incorporated into RC7. The combined RC7 plan controls publication; the independent gates remain mandatory.

| Mode | Permanent screen/file content |
| --- | --- |
| None | No routine output; indispensable interactive safety controls remain available on the control terminal. No operator file if recording is None; mandatory private Debug remains. |
| Concise | RC7 Normal's procedure timeline: identity, safety, reviewed plan, each stage and progress, findings, verified coverage, Result / Why / Next. No routine executed-command echo. |
| Normal | Concise plus actual commands and the directly observed results relevant to disk diagnostics. State-changing actions, principal I/O and persistence barriers are visible on attempted launch and retain failures, not just successes. Selected successful disk reports retain native text or decoded result fields. Repetitive polling, host/tool discovery and non-material compatibility failures do not flood this mode. Required findings, unresolved work, and safety warnings are never hidden. |
| Verbose | Every attempted native command and human-readable observed result, including ancillary queries, failures, polling and additional disk diagnostic context. Structured data becomes labelled rows, not JSON envelopes, base64, internal event dumps, repetitive provenance or implementation chatter. Explicit truncation or non-text/invalid response notices refer to Debug. |
| Debug | Complete chronological JSONL events, exact argv and native byte chunks, stream closure/hash, input, provenance, internal decisions and custody. This is the byte-exact engineering record; it is not a human-readable command transcript. |

## Design

A single ordered EventStream owns command lifecycle and raw evidence. A bounded semantic transcript projection streams complete native text lines once in Verbose and assembles structured native streams into bounded results before choosing the human representation; both the terminal and journal consume the same projected text. The terminal alone applies semantic color, bold/dim weight, width and transient progress/control rendering. Equal-level plain unattended human output and recording must remain byte-identical. Append history retains every live progress observation; display history retains the actual settled terminal lines. All files append only; the mandatory internal Debug is always complete. The complete Debug stream must independently replay to the same human projection. A display policy cannot change command admission, native parsing, coverage or verdict.

The command selection rule is driven by code-owned effect and purpose, not a textual guess at whether a command was successful. Normal includes state-changing attempts, principal transfers and barriers; selected disk reports become visible on completed relevant observations, with material failures retained. Recovered optional probes remain accessible in Verbose and Debug. SMART uses the native text embedded in its already captured JSON; fio uses the observed job statistics and visibly distinguishes progress from final results. Generic structured results get labelled fields and tabular/record rows. Unknown/malformed or truncated data is explicitly identified, never portrayed as successful evidence. Suppress duplicate journal path/footer prose while retaining the independently verified post-close acknowledgement.

## Acceptance

- Prove Concise includes the former Normal process, including stage starts/completions and progress; prove Normal is an additive disk-facing view, Verbose a human diagnostic view and Debug byte-exact.
- Cover one-line/multiline native text, chunk boundaries, SMART native text/exit bit semantics, fio JSON/status frames, JSON inventory and kernel records, binary/malformed/truncated data, optional failed attempts, actual unsafe failed attempts, interrupted/unlaunched commands and a material read-only failure.
- Run equal and cross-level actual synthetic transcript captures and test the replay of the canonical Debug stream, distinct screen/file choices and current recording boundaries. Verify terminal width and semantic colors; deliver selectable-text color previews from the actual output instead of generated screenshots.
- Retain all prior acceptance gates and exact-version source, CLI, interpreter, native-file, screen, delivery and publication checks. Keep physical/operator/company/stable acceptance explicitly open.
