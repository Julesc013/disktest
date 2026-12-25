"""W14-03/04/05 · A04/A11/A14/A16/A28. A delayed partition view of a private file.

Only the existing file worker can change bytes. The guest supplies a separate
read-only kernel view. Identity, health and the evidence device are fictional.
"""
from dataclasses import replace
from io import BytesIO, StringIO
import os
from pathlib import Path
import sys
from tempfile import TemporaryDirectory


def trial(unit, stop, expose):
    from disktest.binding import OpenView, guard
    from disktest.controls import Command, Effect, EffectReceipt
    from disktest.disposable import disposable_file
    from disktest.evidence import new_journal, replay
    from disktest.execution import control
    from disktest.file_provider import FileWorker
    from disktest.intake import Intake
    from disktest.model import Health, LayoutObservation, LayoutState, Report
    from disktest.records import Resolution
    from disktest.report import export_prefix, verify_saved_report
    from disktest.scratch import Reservation, ScratchFile
    from disktest.simulation.defaults import HDD, ORDER, RULES
    from disktest.topology import Block, Edge, Topology

    # Independent expected GPT locations and two changes of both tables.
    span, cost = {512: ((34, 95), 68608), 4096: ((6, 123), 90112)}[unit]
    target = replace(HDD, media="ssd", blocks=128, logical=unit)
    health = Health(10, 0, 90, 93)
    parent = Block((7, 0), target.instance, target.identity, True)
    child = Block((7, 1), 11, "guest-slot-one", False)
    evidence = Block((8, 32), 7, "fixture-evidence", True)
    reserved = Reservation(child, span)
    edge = Edge(child.device, parent.device, "partition")
    with disposable_file(128*unit) as image, TemporaryDirectory() as root, new_journal(root) as journal, \
            expose(image, unit) as reader:
        bare = Topology((parent, evidence), (), (), True)
        table = Topology(bare.blocks + (child,), (edge,), (), True)

        def view():
            current = reader.child()
            assert current is None or current == span, current
            return OpenView(target, parent.device, "guest", image, table if current else bare,
                            (evidence.device,), mapping=reserved if current else None)

        with guard(root, view, reserve=reserved) as lease:
            ui = Intake(RULES, allow_writes=True, scratch=True, session_id=os.urandom(16).hex(),
                        binding=lease, journal=journal)
            ui.answer(target)
            ui.answer(health, layout=LayoutObservation(target, LayoutState.BLANK))
            for response in (ORDER.number, ORDER.brand, "none", "approve"):
                ui.answer(response)
            s, changes = ui.session, []
            worker = FileWorker(s, image)
            layout = ScratchFile(s, image, changes.append)
            actions = []
            for _ in range(16):
                action = s.choose(0)
                name = action.method
                if name == "review":
                    break
                actions.append(name)
                ticket = s.launch(action, target, 0)
                if name in ("label", "clear"):
                    result = layout.execute(ticket)
                    assert result.result == "unknown"
                    s.settle(ticket, result, 0)
                    assert s.effect_ticket is ticket and name not in s.proofs
                    assert s.decision().grade is None and s.choose(0).method == "reconcile"
                    receipt = EffectReceipt(ticket, target, True, Effect.COMPLETE, "both-tables-and-slot")
                    try:
                        s.resolve_effect(receipt)
                    except PermissionError:
                        assert s.effect_ticket is ticket and not s.effect_conflict
                    else:
                        raise AssertionError("credited a stale partition view")
                    if stop == name:
                        assert control(s, Command.END)
                    reader.refresh()
                    assert reader.child() == (span if name == "label" else None)
                    assert s.resolve_effect(receipt) and s.proofs[name] == ticket.sequence
                    if name == "clear":
                        # Check the whole image before a later sample can hide a stale header.
                        assert reader.contents() == bytes(image.capacity)
                elif name in ("activity", "baseline", "health", "wear", "post"):
                    s.settle(ticket, Report(target, "ok", None if name == "activity" else health), 0)
                else:
                    s.settle(ticket, worker.execute(ticket), 0)
            assert s.choose(0).method == "review" and changes == [True, False], actions
            assert actions.count("label") == actions.count("clear") == 1
            assert actions.count("read") == int(stop != "label") and actions[-2:] == ["verify", "post"]
            assert control(s, Command.EXIT) and s.closed and not s.lost
            state = replay(root, s.journal_witness)
            assert state.verified and not state.history.unresolved
            assert sum(type(row) is Resolution for row in state.synced) == 2
            assert state.history.metadata_bytes == cost and state.history.child_bytes == 0
            sample = 0 if stop else unit
            assert state.history.sample_bytes == sample and state.history.principal_bytes == 0
            assert state.history.review.decision == s.decision()
            assert s.decision().grade == (None if stop else "PASS")
            report = StringIO()
            export_prefix(root, s.journal_witness, report)
            verify_saved_report(root, BytesIO(report.getvalue().encode()))
            reader.refresh()
            assert reader.child() is None
            assert reader.contents() == b"\xa5"*sample + bytes(image.capacity-sample)
            print("Partition verified", unit, stop or "complete", cost, sample, flush=True)
