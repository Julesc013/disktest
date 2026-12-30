# Direct-order test design

Start in [the isolated tree](../README.md). [B01–B15](../../docs/0.9.0/rc14/ACCEPTANCE.md#restart-examples) specify the expected behaviours. Each pending test names both a positive observation and a counterexample. A skip means the application work has not been done. Never use the suite exit code as a qualification receipt while applicable tests are skipped.

## What exists

- [test_scaffold.py](test_scaffold.py) checks only that the unfinished entry points refuse to act and that all modules resolve to this checkout. Retire each refusal assertion when its matching implementation and operational counterexample replace it. Preserve the import-origin check.
- [test_fixtures.py](test_fixtures.py) checks the independent input tables for consistency. No input table is imported by production code.
- [intake.json](fixtures/intake.json) gives synthetic rows of case name, host attachment, reported command family and medium. Vary active use independently. Exercise every attachment with both an eligible device and protected system backing from the first proof. Add native sanitised captures as they become available.
- [assessment.json](fixtures/assessment.json) gives eleven grading witnesses and a zero-long-byte case. Check grade and disclosure text independently of order completion, current contents and delivery.
- [menu.json](fixtures/menu.json) declares the intended ordering, H-only rows and exclusions. It is future evidence. Do not build this menu in front of direct input.

## First development test

1. Replace B01's skip. Keep the normal entry and real argument handling. Substitute only device observations, access and tool responses in a test harness outside the application. No hidden production flags, launcher fallbacks or host devices. Give an external test driver a fresh ordinary file with nonzero bytes and sentinel regions.
2. Independently prescribe the target identity, typed answers, expected effects, exact requested interval, return state and outcome. Drive the normal input. Compare the recorded command sequence, actual changed bytes, preserved sentinels, final observations and both copies of the durable transcript. Do not call the implementation's grading, range or formatting functions to manufacture expected answers.
3. Change one fact. B02 supplies a system alias. B03 supplies a vanished unrelated descriptor, then a real conflicting writer or substitution. Observe no target operation in the forbidden cases. Record the first unexpected transition with prior event, input, expected effect, observed effect and native error. A missing test import is an invalid witness.
4. Commit the failing witness before the correction. Implement the narrowest working sequence, re-run unchanged positive and adverse inputs and check the diff. Expand the proof to a real child on disposable files, then an offline isolated guest with synthetic devices. Record the evidence level with each result. Never treat a fixture label as physical compatibility.
5. Replace each remaining skip in the file that owns the behaviour. Split tests when a failure has more than one plausible cause. Capture stderr, exit status, clocks, binding, command count, pending work and artifacts independently. Keep full known-answer tests alongside adversarial cases. Keep time simulation separate from observed latency.

## Independent GPT observation

From `direct/` run `python3 -IB tests/fixtures/gpt_probe.py` on Linux with `wipefs` available. The script accepts no target. It creates six private 32 MiB sparse regular files with 512-byte synthetic geometry, queries only those files using the no-action inspection mode and checks their contents did not change. It records detected signatures alongside the known backup header and entry-array markers. It does not create a loop device, mount a filesystem, issue an erasure or invoke DiskTest.

Probe output depends on the installed tool. The key control is an image containing both entry arrays with no headers. Compare that with a blank image. Absence of recognised signatures cannot establish that the intended metadata extents were cleared. The [guest exercise](../../docs/0.9.0/rc14/PROCEDURE.md#temporary-partition-and-file-test) must also prove actual child binding, ext4, release, removal of both GPT copies and scoped persistence on both supported sector sizes.
