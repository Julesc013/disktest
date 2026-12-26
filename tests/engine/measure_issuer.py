"""A12/A13/A28. Stop the fictional diagnostic issuer and inspect its last acknowledged prefix.

Run with python3 -B -m tests.engine.measure_issuer on Linux. The pipe retains
an independent witness for this experiment only. No command can reach a disk.
Measure report availability separately from rejection of false completion.
"""
from io import BytesIO, StringIO
import json
import os
import tempfile
from unittest.mock import patch

from disktest.evidence import PrefixWitness, replay
from disktest.report import export_prefix, verify_saved_report
from disktest.simulation.direct_fixture import Station, trial
from disktest.simulation.host_fixture import _workspace
from .test_direct_diagnostic import start
from .test_direct_order import launch, step
from .test_parent_process import ParentProcess


CUTS = ("baseline", "intent", "before", "returned", "submitted", "active", "terminal", "settled", "reviewed")


def interrupt(base, pipe, unit, cut, records=None):
    tempfile.tempdir = str(base)
    station = Station()
    with trial(unit=unit, firmware=station, records=records) as (order, image, root, *_):
        session = start(order, station)

        def stop():
            if records is not None:
                # No last-minute witness, hash, path or session from the issuer.
                os.write(pipe, json.dumps(len(station.commands)).encode("ascii"))
                os._exit(0)
            record = dict(witness=vars(session.journal_witness), directory=str(root.relative_to(base)),
                          image=str(image.relative_to(base)), commands=len(station.commands), cut=cut,
                          native_bytes=order.recorder.size, native_digest=order.recorder.digest.hexdigest())
            os.write(pipe, json.dumps(record).encode("ascii"))
            os._exit(0)

        if step(order, session) != "baseline":
            raise AssertionError("expected a fresh baseline")
        if cut == "baseline":
            stop()
        ticket = launch(session)
        if ticket.action.method != "short-self-test":
            raise AssertionError("unexpected diagnostic")
        if cut == "intent":
            stop()
        if cut in ("before", "returned"):
            send = station.submit

            def unrecorded(raw, header):
                if raw[:1] != b"\x1d":
                    return send(raw, header)
                # The device can start running before an acceptance row exists.
                before = session.journal_witness, (root/"sas.jsonl").read_bytes()
                if cut == "returned":
                    if send(raw, header) != 0 or not station.running:
                        raise AssertionError("expected the simulated command to be active")
                if before != (session.journal_witness, (root/"sas.jsonl").read_bytes()):
                    raise AssertionError("submission changed the retained sources")
                stop()

            station.submit = unrecorded
        poll = order.submit(ticket, session.clock)
        if cut in ("before", "returned"):
            raise AssertionError("missed diagnostic submission")
        if cut == "submitted":
            stop()
        poll(1)
        if cut == "active":
            stop()
        if cut in ("terminal", "settled"):
            # The response arrived. Stop before committing the indicated row.
            method = "settlement" if cut == "terminal" else "review"
            with patch.object(session.journal, method, side_effect=lambda row: stop()):
                poll(2)
            raise AssertionError("diagnostic never reached " + method)
        poll(2)
        if cut != "reviewed" or session.active is not None:
            raise AssertionError("diagnostic never reached review")
        stop()


def measure(base, unit, cut):
    retained = ParentProcess().observe_exit(base, interrupt, unit, cut)
    directory = base / retained["directory"]
    witness = PrefixWitness(**retained["witness"])
    state = replay(directory, witness)
    if not state.verified or replay(directory).history is not None:
        raise AssertionError("recovery must require the witnessed prefix")
    if (retained["commands"] != int(cut not in ("baseline", "intent", "before"))
            or any((base / retained["image"]).read_bytes())):
        raise AssertionError("unexpected command count or changed image")
    if state.history.review and state.history.review.decision.grade is not None:
        raise AssertionError("a diagnostic alone cannot grade this order")
    result = dict(unit=unit, cut=cut, commands=retained["commands"], frames=witness.sequence,
                  pending=state.history.outstanding, text=False, verified_incomplete=False)
    from disktest.report import DiagnosticCheckpoint
    checkpoint = DiagnosticCheckpoint(witness, retained["native_bytes"], retained["native_digest"])
    before = {p.name: p.read_bytes() for p in directory.iterdir()}
    saved = StringIO()
    export_prefix(directory, checkpoint, saved)
    body = saved.getvalue().encode("utf-8")
    if b"Result  No grade" not in body or b"No authority to resume" not in body:
        raise AssertionError("unexpected grade or missing warning")
    if state.history.outstanding:
        prefix = b"Submission unknown" if cut in ("intent", "before", "returned") else b"Acceptance recorded"
        if prefix+b". Settlement unconfirmed." not in body or b"Effect  #" in body:
            raise AssertionError("pending diagnostic must remain uncertain")
    if (b"Review outstanding" in body) != (cut == "settled"):
        raise AssertionError("review differs from the acknowledged settlement")
    for options in ({}, {"incomplete": True}, {"checkpoint": checkpoint}):
        try:
            verify_saved_report(directory, BytesIO(body), **options)
        except ValueError:
            continue
        raise AssertionError("misclassified interruption")
    verify_saved_report(directory, BytesIO(body), incomplete=True, checkpoint=checkpoint)
    if before != {p.name: p.read_bytes() for p in directory.iterdir()}:
        raise AssertionError("a report changed the original sources")
    entry, = [line for line in saved.getvalue().splitlines() if line.startswith("Diagnostic observation  ")]
    result.update(verified_checkpoint=True, diagnostic=entry.split("  ", 1)[1])
    output = StringIO()
    try:
        export_prefix(directory, witness, output)
    except ValueError as error:
        if output.getvalue():
            raise AssertionError("partial report leaked") from error
        return dict(result, projection_error=str(error))
    result["text"] = True
    data = output.getvalue().encode("utf-8")
    if b"Result  PASS" in data or b"Result  FAIL" in data:
        raise AssertionError("incorrect drive grade")
    try:
        verify_saved_report(directory, BytesIO(data))
    except ValueError:
        pass
    else:
        raise AssertionError("interrupted order accepted as closed")
    try:
        verify_saved_report(directory, BytesIO(data), incomplete=True)
    except ValueError as error:
        return dict(result, verification_error=str(error))
    return dict(result, verified_incomplete=True)


if __name__ == "__main__":
    for size in (512, 4096):
        for point in CUTS:
            with _workspace(size) as folder:
                print(json.dumps(measure(folder, size, point), sort_keys=True), flush=True)
