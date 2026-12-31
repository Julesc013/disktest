# DiskTest 0.9 direct application and historical design

**31 December 2026 · Reading order.** Keep the existing paths so historic citations remain useful. The current sections in [decisions](DECISIONS.md#restart-decisions), [procedure](PROCEDURE.md#restart-procedure), [control flow](ENGINE.md#restart-control-flow), [workshop](WORKSHOP.md#restart-interface), [setup](ENGINE.md#installation-and-activation) and [acceptance](ACCEPTANCE.md#restart-examples) take precedence over the explicitly marked previous designs. See [the roadmap](../../ROADMAP.md) for release placement and [the current application](../../ARCHITECTURE.md#function-map) for implementation.

[TODO.md](../../../TODO.md) owns priorities and progress. The [handoff](HANDOFF.md) contains recovery commands. Read the [restart review](REVIEW.md) for observed faults and the [model record](../../../source/disktest/README.md) for the limits of the offline implementation. The [earlier managed entry](https://github.com/Julesc013/disktest/blob/v0.9.0-rc.23/source/disktest/README.md#dedicated-workshop-entry) belongs to RC23. Current setup behaviour needs independent evidence. The [release list](https://github.com/Julesc013/disktest/releases) identifies delivered builds. Hardware qualification remains separate.

[Procedure and policy](PROCEDURE.md) · [Execution and data](ENGINE.md) · [Workshop interface and resources](WORKSHOP.md) · [Acceptance](ACCEPTANCE.md) · [Decisions and sources](DECISIONS.md) · [Adjudication](ADJUDICATION.md) · [Fault families](FAULTS.md) · [Bench evidence](BENCH.md)

## First worked example

Name one whole device, inspect it and compare its identity independently. An unapproved or restricted order cannot write. With a permitted disposable target the operator reviews one plan. On a normal long read, the first accepted Skip returns to the remaining interval after health. A second Skip ends that interval for this order. Final health and assessment still follow. A verified sample may support a limited PASS while the order remains incomplete.

Change one fact at a time. Lost identity stops further effects. An unresolved comparison prevents clean proof. A competing writer prevents work. A broken optional tool leaves an explicit gap. A different display never changes the outcome. See the [paired cases](ACCEPTANCE.md#rc26-field-controls) and the [historical worked example](https://github.com/Julesc013/disktest/blob/fe94c79c863d17a7993e0ec16ed2c2202032ec1e/docs/0.9.0/rc14/README.md#first-worked-example).

## Project boundary

The [application](../../../source/disktest/README.md) is the executable reference. Selection, planning, eligibility, approval and evidence belong to one order. Use the [station checklist](../../INSTALLATION.md#workshop-station-checklist) and [supported paths](../../SUPPORT_MATRIX.md) for the available hardware routes. Design cases include additional capabilities exercised only with fixtures.
