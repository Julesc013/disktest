"""W13-02 / T13-25. A Linux inquiry identity can differ from the verified SMART identity."""
import copy
import hashlib
import json
from pathlib import Path
import tempfile
import unittest

from disktest import job_history, journal_setup, runtime_errors
from support.question_pty import QuestionPTY


class ScratchAttribution(unittest.TestCase):
    def test_verified_discovery_guard_survives_job_finalization(self):
        with tempfile.TemporaryDirectory() as directory:
            program = """
import copy
import os
from disktest import simulation
os.environ.update(HOME=%r, XDG_STATE_HOME=%r)
original = simulation.SimProbe._discover
def rediscover(self, *args, **kwargs):
    runner = self.runner
    bind = runner.set_target_context
    def inquiry(device=None, reference=""):
        if device is not None:
            device = copy.copy(device)
            device.model = "KERNEL INQUIRY MODEL"
        return bind(device, reference)
    runner.set_target_context = inquiry
    try:
        return original(self, *args, **kwargs)
    finally:
        runner.set_target_context = bind
simulation.SimProbe._discover = rediscover
print("EXIT", d.main(["--simulate","hpe-hdd","--surface-action","skip",
                       "--interactive","--no-log","--color","never"]), flush=True)
""" % (directory, str(Path(directory) / "state"))
            terminal = QuestionPTY(self, program, width=110)
            try:
                for prompt, answer in (("Device:", "1"), ("Does this model and serial", "yes"),
                                       ("Brand/OEM on the physical", ""),
                                       ("Are all these work-order", "yes"), ("Start this procedure", "yes")):
                    terminal.wait(prompt, seconds=30)
                    terminal.send(answer + "\r")
                terminal.wait("Review job [Done]:", seconds=35)
                terminal.send("\r")
                terminal.wait("EXIT 5", seconds=30)
                job, = Path(directory).rglob("*.job.jsonl")
                report = job_history.inspect_job(job, journal_setup.log_operator_identity(), simulated=True)
                self.assertEqual(report["decision"]["result"]["disposition"], "pass-fast")
                records = [json.loads(line) for line in job.read_text().splitlines()]
                prepare = next(row["payload"] for row in records if row["kind"] == "stage.accepted"
                               and row["payload"]["step"] == "prepare")
                guard = prepare["source_observation_ids"][-2]
                capture = next(row["payload"] for row in records if row["kind"] == "command.intent"
                               and row["payload"]["command_id"] == guard)
                self.assertNotEqual(capture["target_epoch"], prepare["target_epoch"])
                self.check_refusals(job, records, prepare, guard)
            finally:
                terminal.close()

    def check_refusals(self, job, records, prepare, guard):
        endpoint = next(i for i, row in enumerate(records) if row["payload"] == prepare)
        prefix = records[:endpoint + 1]
        attribution = next(i for i, row in enumerate(prefix) if row["kind"] == "observation.attribution"
                           and row["payload"]["observation_id"] == guard)
        for fault in ("missing", "changed instance", "changed verified identity"):
            with self.subTest(fault=fault):
                changed = copy.deepcopy(prefix)
                receipt = changed[attribution]["payload"]
                if fault == "missing":
                    changed.pop(attribution)
                elif fault == "changed instance":
                    receipt["captured_target_context"]["diskseq"] = "unrelated"
                else:
                    receipt["verified_target_context"]["identity"][0] = "unrelated"
                previous = changed[0]["previous_sha256"]
                for sequence, row in enumerate(changed, 1):
                    row.pop("sha256")
                    row.update(sequence=sequence, previous_sha256=previous)
                    row["sha256"] = previous = hashlib.sha256(job_history.canonical(row)).hexdigest()
                job.write_bytes(b"".join(job_history.canonical(row) + b"\n" for row in changed))
                with self.assertRaisesRegex(runtime_errors.CheckError, "Historical scratch (stage|health attribution)"):
                    job_history.inspect_job(job, journal_setup.log_operator_identity(), simulated=True)
