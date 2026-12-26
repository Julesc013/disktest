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


CUTS = ("baseline", "intent", "submitted", "active", "terminal", "settled", "reviewed")


def interrupt(base, pipe, unit, cut):
    tempfile.tempdir = str(base)
    station = Station()
    with trial(unit=unit, firmware=station) as (order, image, root, *_):
        session = start(order, station)

        def stop():
            record = dict(witness=vars(session.journal_witness), directory=str(root.relative_to(base)),
                          image=str(image.relative_to(base)), commands=len(station.commands), cut=cut)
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
        poll = order.submit(ticket, session.clock)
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
    if (retained["commands"] != int(cut not in ("baseline", "intent"))
            or any((base / retained["image"]).read_bytes())):
        raise AssertionError("unexpected command count or changed image")
    if state.history.review and state.history.review.decision.grade is not None:
        raise AssertionError("a diagnostic alone cannot grade this order")
    result = dict(unit=unit, cut=cut, commands=retained["commands"], frames=witness.sequence,
                  pending=state.history.outstanding, text=False, verified_incomplete=False)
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
