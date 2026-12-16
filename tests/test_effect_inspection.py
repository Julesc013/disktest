"""A12-14/15. Stop on each side of dispatch, acknowledgement and persistence."""
import json
import unittest
from unittest.mock import patch

from disktest import job_history
from support import state


class EffectInspection(unittest.TestCase):
    setUp = state.StateFixture.setUp
    invoke = state.StateFixture.invoke

    def recording(self):
        actual = self.invoke("--simulate", "sata-hdd", "--yes", "--job-checked",
                             "--allow-destructive", "--no-log", "--color", "never")
        self.assertEqual(actual.returncode, 0, actual.stderr)
        job, = self.root.rglob("*.job.jsonl")
        records = job.read_bytes().splitlines(keepends=True)
        rows = [json.loads(line) for line in records]
        return job, records, rows

    def inspect_prefix(self, lines):
        prefix = self.root / "cut.job.jsonl"
        prefix.write_bytes(b"".join(lines))
        prefix.chmod(0o600)
        with patch("subprocess.Popen", side_effect=AssertionError("History must be offline")):
            report = job_history.inspect_job(prefix, {"uid": prefix.stat().st_uid})
        self.assertEqual(report["status"], "incomplete")
        self.assertFalse(report["operation_authorization"] or report["target_accessed"]
                         or report["accepted_runtime_coverage"])
        return report

    def test_settled_worker_loses_no_possible_write_before_barriers_are_recorded(self):
        _, records, rows = self.recording()
        index = next(i for i, r in enumerate(rows) if r["kind"] == "command.intent"
                     and "if=/dev/zero" in r["payload"]["argv"])
        key = rows[index]["payload"]["command_id"]
        capacity = rows[0]["payload"]["target"]["size"]
        for n, expected in enumerate(("intent", "admitted", "launched", "observed", "settled", "written")):
            with self.subTest(boundary=expected):
                report = self.inspect_prefix(records[:index + n + 1])
                effect, = report["unreconciled_effects"]
                self.assertEqual(effect["command_id"], key)
                self.assertEqual(effect["phase"], expected)
                self.assertEqual(effect["step"], "zero")
                self.assertEqual(effect["potential_range"], [0, capacity])
                self.assertEqual(report["outstanding_commands"], [key] if n < 4 else [])
        persist = next(i for i, r in enumerate(rows) if r["kind"] == "coverage.accepted"
                       and r["payload"]["step"] == "zero" and r["payload"]["kind"] == "persist")
        self.assertEqual(self.inspect_prefix(records[:persist])["unreconciled_effects"][0]["phase"], "written")
        self.assertEqual(self.inspect_prefix(records[:persist + 1])["unreconciled_effects"], [])

    def test_stage_proof_distinguishes_metadata_and_firmware_from_worker_exit(self):
        _, records, rows = self.recording()
        for step in ("short", "prepare", "filesystem", "teardown"):
            with self.subTest(step=step):
                i = next(i for i, r in enumerate(rows) if r["kind"] == "stage.accepted"
                         and r["payload"]["step"] == step)
                before = self.inspect_prefix(records[:i])
                self.assertEqual(before["outstanding_commands"], [])
                pending = before["unreconciled_effects"]
                self.assertTrue(pending)
                self.assertEqual({r["step"] for r in pending}, {step})
                self.assertTrue(all(r["phase"] == "settled" for r in pending))
                self.assertEqual(self.inspect_prefix(records[:i + 1])["unreconciled_effects"], [])

    def test_reopen_committed_decision_without_target_or_second_grade(self):
        job, records, _ = self.recording()
        original = job.with_suffix(".decision.json").read_bytes()
        decision = json.loads(original)
        for _ in range(2):
            report = self.invoke("job", "inspect", str(job), "--no-log", "--color", "never")
            self.assertEqual(report.returncode, 0, report.stderr)
            self.assertIn(decision["decision_id"], report.stdout)
            self.assertIn(decision["card"]["result"], report.stdout)
            self.assertIn("Historical", report.stdout)
            self.assertIn("SIMULATION", report.stdout)
            self.assertIn("SIM-SATA-HDD", report.stdout)
            self.assertIn("No real drive was tested", report.stdout)
        self.assertEqual(job.read_bytes(), b"".join(records))
        self.assertEqual(job.with_suffix(".decision.json").read_bytes(), original)
        self.assertEqual(list(self.root.rglob("*.job.jsonl")), [job])

    def test_scratch_proof_requires_both_bound_observations(self):
        import copy
        import hashlib

        _, _, rows = self.recording()
        end = next(i for i, row in enumerate(rows) if row["kind"] == "stage.accepted"
                   and row["payload"]["step"] == "prepare")
        for mutation in ("missing", "legacy", "mixed-legacy", "reordered", "body", "matching-hash-wrong-start",
                         "refresh-unlinked", "refresh-absent", "refresh-other-parent", "refresh-after-proof",
                         "guard-absent", "guard-health-failed", "guard-open-failed", "guard-hash-altered", "guard-foreign",
                         "guard-active-test",
                         "writer-absent", "writer-wrong-end"):
            with self.subTest(mutation=mutation):
                prefix = copy.deepcopy(rows[:end + 1])
                stage = prefix[-1]["payload"]
                sources = stage["source_observation_ids"]
                bodies = stage["details"]["kernel_views"]
                if mutation == "missing":
                    sources.pop()
                elif mutation in ("legacy", "mixed-legacy"):
                    del stage["details"]["kernel_views"]
                    if mutation == "mixed-legacy":
                        for row in prefix:
                            payload = row["payload"]
                            if payload.get("command_id") == sources[-1] and "argv" in payload:
                                payload["argv"] = ["udevadm", "settle", "--timeout=20"]
                        sources.remove(sources[-2])
                elif mutation == "reordered":
                    sources[-3], sources[-1] = sources[-1], sources[-3]
                    bodies.reverse()
                elif mutation == "guard-absent":
                    intents = [row["payload"] for row in prefix if row["kind"] == "command.intent"]
                    first = next(i for i, row in enumerate(intents) if row["command_id"] == sources[-3])
                    final = next(i for i, row in enumerate(intents) if row["command_id"] == sources[-1])
                    guard, = [row["command_id"] for row in intents[first + 1:final] if row["argv"][0] == "smartctl"]
                    sources.remove(guard)
                    prefix = [row for row in prefix if row["payload"].get("command_id") != guard]
                elif mutation.startswith("guard-"):
                    status = {"guard-health-failed": 8, "guard-open-failed": 2}.get(mutation, 0)
                    guard = sources[-2]
                    altered_digest = "f" * 64
                    if mutation in ("guard-foreign", "guard-active-test"):
                        body = stage["details"]["health_observation"]
                        observation = json.loads(body[0])
                        if mutation == "guard-foreign":
                            observation["serial_number"] = "foreign-serial"
                        else:
                            observation["ata_smart_data"]["self_test"]["status"] = {"value": 249}
                        body[0] = json.dumps(observation)
                        raw = json.dumps(dict(zip(("stdout", "stderr"), body)), sort_keys=True, ensure_ascii=False)
                        altered_digest = hashlib.sha256(raw.encode("utf-8")).hexdigest()
                    for row in prefix:
                        payload = row["payload"]
                        if payload.get("command_id") == guard and row["kind"] in ("observation.terminal", "command.settled"):
                            payload["status"] = status
                            if mutation in ("guard-hash-altered", "guard-foreign", "guard-active-test") and row["kind"] == "observation.terminal":
                                payload["raw_reference"]["sha256"] = altered_digest
                elif mutation.startswith(("refresh-", "writer-")):
                    def operation(argv):
                        return "mkpart" in argv if mutation.startswith("writer-") else argv[0] == "partprobe"
                    command = next(row["payload"]["command_id"] for row in prefix if row["kind"] == "command.intent"
                                   and operation(row["payload"]["argv"]))
                    if mutation == "refresh-after-proof":
                        prefix.extend(json.loads(json.dumps(row).replace(command, command + "-extra"))
                                      for row in prefix[:] if row["payload"].get("command_id") == command)
                    elif mutation in ("refresh-unlinked", "refresh-absent", "writer-absent"):
                        sources.remove(command)
                        if mutation.endswith("-absent"):
                            prefix = [row for row in prefix if row["payload"].get("command_id") != command]
                    else:
                        for row in prefix:
                            payload = row["payload"]
                            if payload.get("command_id") == command and "argv" in payload:
                                argv = payload["argv"]
                                argv[-1] = (str(int(argv[-1][:-1]) - 512) + "B" if mutation == "writer-wrong-end"
                                            else "/dev/other")
                else:
                    observation = json.loads(bodies[-1][0])
                    observation["blockdevices"][0]["children"][0]["start"] += 8
                    bodies[-1][0] = json.dumps(observation)
                    if mutation == "matching-hash-wrong-start":
                        native = next(row["payload"] for row in prefix if row["kind"] == "observation.terminal"
                                      and row["payload"]["command_id"] == sources[-1])
                        raw = json.dumps(dict(zip(("stdout", "stderr"), bodies[-1])), sort_keys=True, ensure_ascii=False)
                        native["raw_reference"]["sha256"] = hashlib.sha256(raw.encode("utf-8")).hexdigest()
                previous = "0" * 64
                encoded = []
                for sequence, row in enumerate(prefix, start=1):
                    row.pop("sha256")
                    row["sequence"] = sequence
                    row["previous_sha256"] = previous
                    previous = hashlib.sha256(job_history.canonical(row)).hexdigest()
                    encoded.append(job_history.canonical(dict(row, sha256=previous)) + b"\n")
                with self.assertRaisesRegex(job_history.runtime_errors.CheckError, "[Ss]cratch"):
                    self.inspect_prefix(encoded)

    def test_teardown_notification_deadline_reopens_with_exact_failed_receipt(self):
        import hashlib
        import subprocess
        import sys
        script = """
import sys
from unittest.mock import patch
sys.path.insert(0, sys.argv[1] + '/source')
from disktest import engine, execution_flow, simulation
observe = execution_flow.Execution.pending_parent_state
complete = simulation.SimRunner.command_finished
def view(self):
    current = observe(self)
    if sum(argv[0] == 'partprobe' for argv in self.runner.history) == 1:
        current.children = [self.partition]
    return current
def finish(self, result, source):
    if result.argv[0] == 'partprobe' and sum(argv[0] == 'partprobe' for argv in self.history) == 2:
        result.returncode, result.stop_kind = -15, 'timeout'
        result.timed_out = result.interrupted = True
        result.stdout = result.stderr = ''
    return complete(self, result, source)
with patch.object(execution_flow.Execution, 'pending_parent_state', view), patch.object(simulation.SimRunner, 'command_finished', finish):
    sys.exit(engine.main(['--simulate','hpe-hdd','--yes','--job-checked','--allow-destructive','--no-log']))
"""
        result = subprocess.run([sys.executable, "-I", "-S", "-B", "-c", script, str(state.ROOT)],
                                cwd=self.root, env=self.env, timeout=60, capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stderr + result.stdout[-2600:])
        job, = self.root.rglob("*.job.jsonl")
        rows = [json.loads(line) for line in job.read_bytes().splitlines()]
        stage = next(row for row in rows if row["kind"] == "stage.accepted" and row["payload"]["step"] == "teardown")
        failed = stage["payload"]["details"]["refresh_timeout"]
        self.assertNotIn(failed, stage["payload"]["source_observation_ids"])
        reopened = self.invoke("job", "inspect", str(job), "--no-log", "--color", "never")
        self.assertEqual(reopened.returncode, 0, reopened.stderr + reopened.stdout)
        self.assertIn("PASS", reopened.stdout)

        # Rehash a prefix with a prep notification in place of the failed
        # teardown notification. The earlier actual command cannot prove it.
        other = next(row["payload"]["command_id"] for row in rows if row["kind"] == "command.intent"
                     and row["payload"]["argv"][0] == "partprobe" and row["payload"]["command_id"] != failed)
        finding = next(row["payload"]["id"] for row in rows if row["kind"] == "finding.created"
                       and row["payload"]["source_observation_ids"] == [failed])
        closure_index = next(i for i, row in enumerate(rows) if row["kind"] == "finding.transition"
                             and row["payload"]["finding_id"] == finding)
        final_view = stage["payload"]["source_observation_ids"][-1]
        warning = "lsblk: warning: Could not report the requested partition"
        first = stage["payload"]["source_observation_ids"][0]
        first_intent = next(i for i, row in enumerate(rows) if row["kind"] == "command.intent"
                            and row["payload"]["command_id"] == first)
        insert = {"duplicate-before-barriers": first_intent, "duplicate-after-views": rows.index(stage),
                  "duplicate-after-acceptance": rows.index(stage) + 1}
        changes = ("omit-link", "prior-notification", "foreign-finding", "foreign-command", "foreign-closure",
                   "false-view", "matched-view-warning", *insert)
        for change in changes:
            with self.subTest(change=change):
                lines = []
                previous = rows[0]["previous_sha256"]
                end = rows.index(stage) if change == "omit-link" else closure_index
                prefix = rows[:end + 1]
                if change in insert:
                    at = insert[change]
                    duplicate = [json.loads(json.dumps(row).replace(failed, failed + "-duplicate"))
                                 for row in prefix if row["payload"].get("command_id") == failed]
                    prefix[at:at] = duplicate
                for row in prefix:
                    original = json.loads(json.dumps(row))
                    del original["sha256"]
                    payload = original["payload"]
                    if row is stage and change == "omit-link":
                        payload["details"].pop("refresh_timeout")
                        payload["details"].pop("refresh_observations", None)
                    elif row is stage and change == "prior-notification":
                        payload["details"]["refresh_timeout"] = other
                    elif row is stage and change == "matched-view-warning":
                        payload["details"]["refresh_observations"][-1][1] = warning
                    elif row["kind"] == "finding.created" and payload["id"] == finding:
                        if change == "foreign-finding":
                            payload["target_epoch"] = "foreign"
                        if change == "foreign-command":
                            payload["evidence"]["argv"][-1] = "/dev/foreign"
                    elif row is rows[closure_index] and change == "foreign-closure":
                        payload["target_epoch"] = "foreign"
                    elif row["kind"] == "observation.terminal" and payload["command_id"] == final_view and change == "false-view":
                        payload["raw_reference"]["sha256"] = "1" * 64
                    elif row["kind"] == "observation.terminal" and payload["command_id"] == final_view and change == "matched-view-warning":
                        out = stage["payload"]["details"]["refresh_observations"][-1][0]
                        raw = json.dumps({"stdout": out, "stderr": warning}, sort_keys=True, ensure_ascii=False).encode("utf-8")
                        payload["raw_reference"]["sha256"] = hashlib.sha256(raw).hexdigest()
                    original["sequence"] = len(lines) + 1
                    original["previous_sha256"] = previous
                    previous = hashlib.sha256(job_history.canonical(original)).hexdigest()
                    lines.append(job_history.canonical(dict(original, sha256=previous)) + b"\n")
                with self.assertRaisesRegex(job_history.runtime_errors.CheckError, "[Cc]leanup|[Dd]eadline"):
                    self.inspect_prefix(lines)

    def test_scratch_replay_checks_whether_thermal_safeguards_were_enabled(self):
        import copy
        import hashlib
        from itertools import product

        captures = {}
        for setting in ("off", "auto", "75"):
            directory = self.root / ("state-" + setting)
            self.env["XDG_STATE_HOME"] = str(directory)
            run = self.invoke("--simulate", "nvme-ssd", "--yes", "--job-checked", "--allow-destructive",
                              "--no-log", "--color", "never", "--max-temperature", setting)
            self.assertEqual(run.returncode, 0, run.stderr)
            history, = directory.rglob("*.job.jsonl")
            rows = [json.loads(line) for line in history.read_bytes().splitlines()]
            end = next(i for i, row in enumerate(rows) if row["kind"] == "stage.accepted" and row["payload"]["step"] == "prepare")
            captures[setting] = rows[:end + 1]
        for setting, (status, warning) in product(captures, ((8, 2), (0, 2), (0, 0))):
            with self.subTest(setting=setting, status=status, warning=warning):
                prefix = copy.deepcopy(captures[setting])
                stage = prefix[-1]["payload"]
                guard = stage["source_observation_ids"][-2]
                body = stage["details"]["health_observation"]
                observation = json.loads(body[0])
                observation["smartctl"]["exit_status"] = status
                observation["smart_status"]["passed"] = status == 0
                observation["temperature"]["current"] = 88
                observation["nvme_smart_health_information_log"]["temperature"] = 88
                observation["nvme_smart_health_information_log"]["critical_warning"] = warning
                body[0] = json.dumps(observation)
                raw = json.dumps(dict(zip(("stdout", "stderr"), body)), sort_keys=True, ensure_ascii=False)
                for row in prefix:
                    payload = row["payload"]
                    if payload.get("command_id") == guard and row["kind"] in ("observation.terminal", "command.settled"):
                        payload["status"] = status
                        if row["kind"] == "observation.terminal":
                            payload["raw_reference"]["sha256"] = hashlib.sha256(raw.encode("utf-8")).hexdigest()
                previous, encoded = "0" * 64, []
                for row in prefix:
                    row.pop("sha256")
                    row["previous_sha256"] = previous
                    previous = hashlib.sha256(job_history.canonical(row)).hexdigest()
                    encoded.append(job_history.canonical(dict(row, sha256=previous)) + b"\n")
                if setting == "off":
                    self.assertEqual(self.inspect_prefix(encoded)["unreconciled_effects"], [])
                else:
                    with self.assertRaisesRegex(job_history.runtime_errors.CheckError, "Scratch guard.*temperature"):
                        self.inspect_prefix(encoded)

    def test_gpt_deadline_notification_requires_the_settled_writer_and_barriers(self):
        import hashlib
        import os
        from disktest import execution_flow, gpt, simulation
        from support.gpt_image import image
        from support.invocation import invoke

        class Delayed(simulation.SimRunner):
            def command_finished(self, result, provenance):
                if "mkpart" in result.argv:
                    result.interrupted = result.timed_out = True
                    result.returncode, result.stop_kind = -9, "timeout"
                return super().command_finished(result, provenance)

        def observe(flow, expected):
            child, = flow.runner.device.children
            with image(flow.device.size, flow.device.logical, (child.start, child.size)) as table:
                return gpt.inspect(table.fileno(), flow.device.size, flow.device.logical, expected)

        with patch.dict(os.environ, self.env), patch.object(simulation, "SimRunner", Delayed), \
                patch.object(execution_flow.Execution, "observe_gpt", observe), \
                patch("subprocess.Popen", side_effect=AssertionError("Unexpected native command")):
            status, output, _, _ = invoke(["--simulate", "hpe-hdd", "--no-preferences", "--yes", "--job-checked",
                                          "--allow-destructive", "--no-log", "--color", "never"])
        self.assertEqual(status, 0, output[-2000:])
        job, = self.root.rglob("*.job.jsonl")
        raw = job.read_bytes().splitlines(keepends=True)
        rows = [json.loads(line) for line in raw]
        end = next(i for i, row in enumerate(rows) if row["kind"] == "stage.accepted" and row["payload"]["step"] == "prepare")
        prefix = rows[:end + 1]
        self.assertEqual(self.inspect_prefix(raw[:end + 1])["unreconciled_effects"], [])
        stage = prefix[-1]["payload"]
        failed = stage["details"]["reconciled_gpt"][0]["failed"]
        refresh = next(row["payload"]["command_id"] for row in prefix if row["kind"] == "command.intent"
                       and row["payload"]["argv"][0] == "partprobe")
        moved = [row for row in prefix if row["payload"].get("command_id") == refresh]
        prefix = [row for row in prefix if row["payload"].get("command_id") != refresh]
        cut = next(i for i, row in enumerate(prefix) if row["payload"].get("command_id") == failed)
        prefix[cut:cut] = moved
        admitted = set(stage["source_observation_ids"])
        stage["source_observation_ids"] = [row["payload"]["command_id"] for row in prefix if row["kind"] == "command.intent"
                                           and row["payload"]["command_id"] in admitted]
        previous, encoded = "0" * 64, []
        for sequence, row in enumerate(prefix, start=1):
            row.pop("sha256")
            row.update(sequence=sequence, previous_sha256=previous)
            previous = hashlib.sha256(job_history.canonical(row)).hexdigest()
            encoded.append(job_history.canonical(dict(row, sha256=previous)) + b"\n")
        with self.assertRaisesRegex(job_history.runtime_errors.CheckError, "reconciliation notification is out of order"):
            self.inspect_prefix(encoded)

    def test_later_scratch_receipt_cannot_relax_a_previously_lowered_temperature_limit(self):
        import copy
        import hashlib
        import os
        from disktest import simulation
        from support.invocation import invoke

        class LowerTrip(simulation.SimRunner):
            def command_finished(self, result, provenance):
                if (result.argv[:2] == ["smartctl", "--json=o"] and any("mklabel" in argv for argv in self.history)
                        and not any("mkpart" in argv for argv in self.history)):
                    report = json.loads(result.stdout)
                    report["temperature"]["drive_trip"] = 60
                    result.stdout = json.dumps(report)
                return super().command_finished(result, provenance)

        with patch.dict(os.environ, self.env), patch.object(simulation, "SimRunner", LowerTrip), \
                patch("subprocess.Popen", side_effect=AssertionError("Unexpected native command")):
            code, output, _, _ = invoke(["--simulate", "nvme-ssd", "--no-preferences", "--yes", "--job-checked",
                                         "--allow-destructive", "--no-log", "--color", "never", "--max-temperature", "auto"])
        self.assertEqual(code, 0, output[-2000:])
        job, = self.root.rglob("*.job.jsonl")
        raw = job.read_bytes().splitlines(keepends=True)
        rows = [json.loads(line) for line in raw]
        end = next(i for i, row in enumerate(rows) if row["kind"] == "stage.accepted" and row["payload"]["step"] == "prepare")
        self.assertEqual(rows[end]["payload"]["details"]["temperature_limit"], 60)
        self.assertEqual(self.inspect_prefix(raw[:end + 1])["unreconciled_effects"], [])
        for limit in (None, 70):
            with self.subTest(limit=limit):
                prefix = copy.deepcopy(rows[:end + 1])
                stage = prefix[-1]["payload"]
                body = stage["details"]["health_observation"]
                report = json.loads(body[0])
                report["temperature"]["current"] = 65
                report["nvme_smart_health_information_log"]["temperature"] = 65
                body[0] = json.dumps(report)
                if limit is None:
                    del stage["details"]["temperature_limit"]
                else:
                    stage["details"]["temperature_limit"] = limit
                digest = hashlib.sha256(json.dumps(dict(zip(("stdout", "stderr"), body)), sort_keys=True,
                                                    ensure_ascii=False).encode("utf-8")).hexdigest()
                guard = next(row["payload"] for row in prefix if row["kind"] == "observation.terminal"
                             and row["payload"]["command_id"] == stage["source_observation_ids"][-2])
                guard["raw_reference"]["sha256"] = digest
                previous, encoded = "0" * 64, []
                for row in prefix:
                    row.pop("sha256")
                    row["previous_sha256"] = previous
                    previous = hashlib.sha256(job_history.canonical(row)).hexdigest()
                    encoded.append(job_history.canonical(dict(row, sha256=previous)) + b"\n")
                with self.assertRaisesRegex(job_history.runtime_errors.CheckError, "retained temperature ceiling"):
                    self.inspect_prefix(encoded)

    def test_rehashed_history_cannot_use_another_barrier_or_ordinary_queries(self):
        import hashlib
        from disktest import runtime_errors
        _, _, rows = self.recording()
        persist = [i for i, row in enumerate(rows) if row["kind"] == "coverage.accepted"
                   and row["payload"]["kind"] == "persist"]
        front, zero = persist
        health = [row["payload"]["command_id"] for row in rows[:zero]
                  if row["kind"] == "observation.terminal" and row["payload"]["argv"][0] == "smartctl"
                  and row["payload"]["status"] == 0]
        actual = rows[zero]["payload"]["source_observation_ids"]
        for wrong in (rows[front]["payload"]["source_observation_ids"], actual[::-1], health[-2:]):
            with self.subTest(source=wrong):
                rows[zero]["payload"]["source_observation_ids"] = wrong
                digest = "0" * 64
                lines = []
                for row in rows[:zero + 1]:
                    content = dict(row, previous_sha256=digest)
                    del content["sha256"]
                    digest = hashlib.sha256(job_history.canonical(content)).hexdigest()
                    lines.append(job_history.canonical(dict(content, sha256=digest)) + b"\n")
                with self.assertRaisesRegex(runtime_errors.CheckError, "barrier|persistence"):
                    self.inspect_prefix(lines)

    def test_rehashed_native_relabel_and_inverted_barriers_are_not_coverage(self):
        import copy
        import hashlib
        from disktest import runtime_errors
        _, _, original = self.recording()
        for fault in ("read-for-write", "generation", "wrong-scope", "issued-early", "stage"):
            with self.subTest(fault=fault):
                rows = copy.deepcopy(original)
                write, persist = [row["payload"] for row in rows if row["kind"] == "coverage.accepted"
                                  and row["payload"]["step"] == "zero"]
                if fault == "read-for-write":
                    write["kind"] = "read"
                if fault == "generation":
                    for receipt in (write, persist):
                        del receipt["content_generations"]
                if fault == "wrong-scope":
                    for receipt in (write, persist):
                        receipt["scope"]["parent_endpoint"] = "/dev/other"
                if fault == "issued-early":
                    first, second = [next(i for i, row in enumerate(rows) if row["kind"] == "command.intent"
                                      and row["payload"]["command_id"] == key)
                                     for key in persist["source_observation_ids"]]
                    rows.insert(first + 1, rows.pop(second))
                if fault == "stage":
                    stage = next(row["payload"] for row in rows if row["kind"] == "stage.accepted"
                                 and row["payload"]["step"] == "prepare")
                    stage.update(predicate="irrelevant", details={})
                digest = "0" * 64
                lines = []
                for index, row in enumerate(rows, 1):
                    content = dict(row, previous_sha256=digest, sequence=index)
                    del content["sha256"]
                    digest = hashlib.sha256(job_history.canonical(content)).hexdigest()
                    lines.append(job_history.canonical(dict(content, sha256=digest)) + b"\n")
                with self.assertRaisesRegex(runtime_errors.CheckError, "dd|generations|endpoint|barriers|predicate"):
                    self.inspect_prefix(lines)

    def test_recovered_writes_retire_the_original_only_at_closure(self):
        result = self.invoke("--simulate", "write-resume", "--yes", "--job-checked",
                             "--allow-destructive", "--no-log", "--color", "never")
        self.assertEqual(result.returncode, 0, result.stderr)
        job, = self.root.rglob("*.job.jsonl")
        records = job.read_bytes().splitlines(keepends=True)
        rows = [json.loads(line) for line in records]
        closed = next(i for i, row in enumerate(rows) if row["kind"] == "finding.transition"
                      and row["payload"]["transition"]["evidence"]["remedy"] == "settled-surface-resume")
        original, = self.inspect_prefix(records[:closed])["unreconciled_effects"]
        self.assertEqual(original["phase"], "settled")
        self.assertEqual(original["potential_range"], [17179869184, 19327353344])
        self.assertEqual(self.inspect_prefix(records[:closed+1])["unreconciled_effects"], [])

    def test_missing_durable_intent_prevents_dispatch_and_commit(self):
        import subprocess
        import sys
        script = """
from pathlib import Path
import sys
from unittest.mock import patch
sys.path.insert(0, sys.argv[1] + '/source')
from disktest import engine, simulation, job_history
accept = job_history.JobHistory.accept_event
entered = simulation.SimRunner.dispatch_entered
def drop(self,event):
    if event.kind == 'command.start' and 'if=/dev/zero' in event.as_dict()['payload'].get('argv',[]):
        Path('dropped').touch()
        return
    return accept(self,event)
def record(self,argv,key):
    if 'if=/dev/zero' in argv:
        Path('dispatch').touch()
    return entered(self,argv,key)
with patch.object(job_history.JobHistory, 'accept_event', drop), patch.object(simulation.SimRunner, 'dispatch_entered', record):
    sys.exit(engine.main(['--simulate','sata-hdd','--yes','--job-checked','--allow-destructive','--no-log']))
"""
        result = subprocess.run([sys.executable, "-I", "-S", "-B", "-c", script, str(state.ROOT)],
                                cwd=self.root, env=self.env, timeout=60, capture_output=True)
        self.assertTrue((self.root / "dropped").is_file(), result.stderr)
        self.assertFalse((self.root / "dispatch").exists())
        self.assertNotEqual(result.returncode, 0)
        self.assertFalse(list(self.root.rglob("*.decision.json")))
