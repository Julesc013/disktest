"""W14-05/06 A24–A29. Private detail must survive a quiet operator view."""
from dataclasses import replace
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from disktest.diagnostics import recording
from disktest.operator_io import LEVELS, Output
from disktest.preferences import Preferences
from .test_diagnostics import entries
from .test_file_workloads import exercise


class Contract(TestCase):
    def test_partial_health_text_preserves_measured_zero_and_independent_gauges(self):
        from disktest.echo import health_text
        from disktest.model import Health
        for row, expected in (
                (Health(None, None), "Media errors unknown   Non-medium unknown"),
                (Health(None, 0, life_used=50, spare=98),
                 "Media errors 0   Non-medium unknown   Wear 50%   Spare 98"),
                (Health(0, None), "Media errors unknown   Non-medium 0"),
                (Health(11, 0), "Media errors 0   Non-medium 11")):
            with self.subTest(row=row):
                self.assertEqual(health_text(row), expected)

    def test_preserve_a_complete_large_event_and_the_following_error(self):
        with TemporaryDirectory() as d:
            with recording(Preferences(debug_directory=d), "fixture") as trace:
                value = "data" * 400000
                trace.event("reading", value=value)
                trace.event("problem", result="missing")
            rows = entries(trace.path)
            self.assertEqual([r["event"] for r in rows], ["open", "reading", "problem", "close"])
            self.assertEqual(rows[1]["value"], value)
            self.assertEqual(rows[-1]["dropped"], 0)

    def test_debug_belongs_only_to_automatic_collection(self):
        self.assertEqual(LEVELS, ("none", "concise", "normal", "verbose"))
        for screen, log in (("debug", "none"), ("none", "debug")):
            with self.assertRaises(ValueError):
                Output(screen, StringIO(), log, StringIO())

    def test_all_human_levels_preserve_a_fault_among_thousands_of_checkpoints(self):
        from types import SimpleNamespace
        from disktest.echo import CommandStats
        from disktest.simulation.direct_fixture import reply
        sample = reply("diagnostics", bytes(404))
        with exercise("read") as (session, _, _, _):
            start = session.journal.history.review
            action = replace(start.next_action, method="read")
            ordinary = replace(start, method="read", next_action=action, health=None)
            for level in ("concise", "normal", "verbose"):
                with self.subTest(level=level):
                    screen, log = StringIO(), StringIO()
                    commands = CommandStats()
                    output = Output(level, screen, level, log, trace=SimpleNamespace(commands=commands))
                    output.emit(session.journal.history.preview, 1)
                    for n in range(10240):
                        commands.observe((sample,))
                        output.emit(replace(ordinary, ticket=n+1, span=(n, n+1),
                                            result="fault" if n==5021 else "ok"), n+2)
                    output.emit(replace(start, method="post", ticket=10241), 10242)
                    body = log.getvalue()
                    self.assertEqual(screen.getvalue(), body)
                    self.assertIn("fault", body)
                    self.assertNotIn("0001   read", body)
                    self.assertNotIn("0001-", body)
                    self.assertIn("5021", body)
                    self.assertIn("10240", body)
                    if level == "verbose":
                        self.assertIn("5021 replies", body)
                        self.assertIn("5218 replies", body)
                    self.assertLess(len(body.splitlines()), 60)

    def test_custody_deduplication_cannot_hide_another_ticket_or_wait_reason(self):
        with exercise("read") as (s, *_):
            first = s.journal.history.review
            wait = replace(first.next_action,method="wait",reason="connection")
            lost = replace(first,method="custody",result="lost",health=None,next_action=wait)
            changed = replace(lost,next_action=replace(wait,reason="check attachment"))
            for level in LEVELS[1:]:
                with self.subTest(level=level):
                    screen, log = StringIO(), StringIO()
                    output = Output(level,screen,level,log)
                    newer = replace(changed,ticket=changed.ticket+1)
                    for i,row in enumerate((lost,lost,changed,newer),1):
                        output.emit(row,i)
                    self.assertEqual(screen.getvalue(),log.getvalue())
                    self.assertEqual(screen.getvalue().count("Custody"),2)
                    if level != "concise":
                        self.assertEqual(screen.getvalue().count("check attachment"),2)

    def test_silent_verify_rebuilds_intake_and_decodes_every_committed_frame(self):
        import json
        from disktest.evidence import _record
        from disktest.sas_capture import capture
        from disktest.sas_wire import Reply
        from disktest.picker import Drive
        from disktest.model import Target
        from disktest.simulation.rehearse import exercise as run
        with TemporaryDirectory() as d:
            defaults = Preferences(debug_directory=d)
            self.assertEqual(run("verify", display="none", record="none", defaults=defaults), 0)
            path, = Path(d).iterdir()
            events = entries(path)
            self.assertEqual(events[-1]["dropped"], 0)
            frames = [e for e in events if "frame" in e]
            self.assertTrue({"preview","intent","settlement","review"} <= {f["event"] for f in frames})
            self.assertEqual([f["frame"] for f in frames], list(range(1,len(frames)+1)))
            for f in frames:
                _record(json.dumps(dict(kind=f["event"], value=f["value"])).encode())
            self.assertEqual(frames[-1]["value"]["decision"]["grade"], "PASS")
            drive = next(e["drive"] for e in events if e["event"]=="inspection")
            drive["target"] = Target(**drive["target"])
            drive["device"] = tuple(drive["device"])
            batch = next(e["batch"] for e in events if e["event"]=="sas")
            replies = iter(Reply(*[bytes.fromhex(v) for v in row[:3]], *row[3:]) for row in batch["replies"])
            initial = capture(Drive(**drive), lambda name: next(replies))
            self.assertIsNone(next(replies, None))
            self.assertEqual(initial.inspection().media_errors, frames[0]["value"]["health"]["media_errors"])

    def test_previous_debug_preferences_keep_their_paths_without_adding_a_debug_choice(self):
        import json
        from disktest.preferences import load, save
        with TemporaryDirectory() as d:
            save(d, load(d), recording="verbose", log_directory="/example/normal", debug_directory="/example/debug")
            path = Path(d)/"preferences.json"
            old = json.loads(path.read_text())
            old.update(display="debug", recording="debug")
            path.write_text(json.dumps(old))
            current = load(d)
            self.assertEqual((current.display, current.recording), ("verbose", "verbose"))
            self.assertEqual(current.debug_directory, "/example/debug")
            self.assertEqual(current.log_directory, "/example/normal")
            self.assertEqual(json.loads(path.read_text()), old)

    def test_arrow_choices_and_zero_never_approve_and_both_destinations_freeze_progress(self):
        import os
        from unittest.mock import patch
        from .measure_terminals import Terminal
        with TemporaryDirectory() as home, patch.dict(os.environ, HOME=home, TERM="xterm", NO_COLOR="",
                                                        XDG_CONFIG_HOME=home+"/cfg"):
            term = Terminal(home, 5)
            self.addCleanup(term.close)
            term.resize(80)
            for expected, reply in ((b"Select drive", b"\n"),
                                    (b"Quality Order", term.order.encode()+b"\n"),
                                    (b"Brand on order", b"HPE\n")):
                term.expect(expected)
                term.send(reply)
            term.expect(b"Start or change")
            term.send(b"0\n")
            self.assertNotIn(b"Approved", term.expect(b"Start or change"))
            term.send(b"\x1b[B\n")
            term.expect(b"Apply")
            term.send(b"\x1b[C"*3 + b"\nrecording normal\napply\n")
            preview = term.expect(b"Start or change")
            self.assertIn(b"Verify", preview)
            self.assertNotIn(b"Approved", preview)
            term.send(b"yes\n")
            term.expect(b"Approved  revision 1")
            term.send(b"\x03")
            screen = term.expect(b"Command  ")
            self.assertEqual(screen.count(b"Resume"),1)
            self.assertNotIn(b"eligible skip",screen)
            self.assertIn(b"End run [e]",screen)
            for _ in range(3):
                term.send(b"\n")
                repeat = term.expect(b"Command  ")
                self.assertNotIn(b"Paused between steps",repeat)
                self.assertNotIn(b"Resume",repeat)
            term.send(b"r\n")
            screen += term.expect(b"Result") + term.expect(b"PASS")
            term.finish("resume")
            logfile, = Path(home).glob("*.log.txt")
            log = logfile.read_text()
            self.assertNotIn("\x1b", log)
            self.assertNotIn("Approval SHA-256", log)
            self.assertIn("Paused between steps", log)
            self.assertIn("If ended now", log)
            bars = [line for line in log.splitlines() if "ETA " in line and ("│" in line or "[" in line)]
            self.assertEqual(len(bars), 3, bars)
            for line in bars:
                self.assertIn(line.strip().encode(), screen)
            self.assertIn("100%", bars[-1])

    def test_one_supervised_helper_per_sweep_plus_the_independent_sample(self):
        import subprocess
        from unittest.mock import patch
        from contextlib import redirect_stdout
        from disktest.simulation.rehearse import exercise as run
        with TemporaryDirectory() as d, redirect_stdout(StringIO()), \
                patch.object(subprocess, "Popen", wraps=subprocess.Popen) as spawn:
            self.assertEqual(run("verify", defaults=Preferences(debug_directory=d)), 0)
            self.assertEqual(spawn.call_count, 3)
            path, = Path(d).iterdir()
            events = entries(path)
            sweeps = [(e["value"]["method"], e["value"]["span"]) for e in events
                      if e["event"] == "review" and e["value"]["method"] in ("pattern","readback")]
            self.assertEqual(sweeps, [("pattern", [0,32]), ("readback", [0,32])])

    def test_technical_rows_use_real_reply_counts_without_dumping_the_wire_into_text(self):
        import contextlib
        from disktest.simulation.rehearse import exercise as run
        with TemporaryDirectory() as d, contextlib.redirect_stdout(StringIO()) as display:
            defaults = Preferences(debug_directory=d+"/debug", log_directory=d+"/logs")
            self.assertEqual(run("verify", record="verbose", display="normal", defaults=defaults), 0)
            trace, = (Path(d)/"debug").iterdir()
            log, = (Path(d)/"logs").iterdir()
            text = log.read_text()
            self.assertIn("INQUIRY", text)
            self.assertIn("READ CAPACITY", text)
            self.assertIn("LOG SENSE", text)
            self.assertNotIn("LOG SENSE", display.getvalue())
            self.assertIn("Surface checks", text)
            self.assertIn("Finish checks", text)
            self.assertNotIn("Required checks", text)
            counts = [len(e["batch"]["replies"]) for e in entries(trace) if e["event"] == "sas"]
            self.assertGreaterEqual(len(counts), 3)
            self.assertEqual(text.count("SCSI result"), len(counts))
            for n in counts:
                self.assertIn("%d replies" % n, text)
            self.assertNotIn("12000000ff00", text)
            self.assertEqual(text.count("Media errors 0"), 1)
            self.assertIn("Final health", text)
            self.assertIn("unchanged", text)
            common = [line for line in display.getvalue().splitlines()
                      if "Order and drive" in line or "Health  " in line or "Compare surface " in line]
            self.assertTrue(common)
            self.assertTrue(all(line in text.splitlines() for line in common))

    def test_idle_repeats_keep_ordinal_boundaries_and_do_not_hide_a_changed_reply(self):
        from hashlib import sha256
        from .test_diagnostics import decoded
        with TemporaryDirectory() as d:
            with recording(Preferences(debug_directory=d), "idle") as trace:
                for n, payload in enumerate(("AA","AA","BB","BB","BB"), 1):
                    trace.activity(dict(ordinal=n, idle=True, ticket=2), [payload])
            path, = Path(d).iterdir()
            events = entries(path)
            self.assertEqual([(r["source"],r["additional"],r["last_ordinal"]) for r in events
                              if r["event"] == "activity-repeat"], [(2,1,2),(4,2,5)])
            self.assertEqual([r["reply"] for r in events if r["event"]=="activity"], [["AA"],["BB"]])
            body = b"".join(decoded(path).splitlines(keepends=True)[:-1])
            self.assertEqual(events[-1]["prefix_sha256"], sha256(body).hexdigest())

    def test_separate_sample_proof_from_a_read_or_firmware_order(self):
        from contextlib import redirect_stdout
        from disktest.simulation.rehearse import exercise as run
        for job in ("read", "smart"):
            with self.subTest(job=job), TemporaryDirectory() as home:
                paths = Preferences(log_directory=home+"/activity", debug_directory=home+"/debug",
                                    report_directory=home+"/reports")
                output = StringIO()
                with redirect_stdout(output):
                    self.assertEqual(run(job, display="concise", record="concise",
                                         save_report=True, defaults=paths), 0)
                log, = (Path(home)/"activity").glob("*.log.txt")
                report, = (Path(home)/"reports").glob("*.report.txt")
                self.assertIn("Charged samples  512 bytes", report.read_text())
                for stream in (output.getvalue(), log.read_text()):
                    review = stream.split("Assessment")[-1]
                    self.assertIn("Samples verified      1/1   512 bytes", review)
                    if job == "read":
                        self.assertIn("Long pass only   read 16384   written 0", review)
                        self.assertNotIn("Long pass left", review)
                    else:
                        self.assertIn("No surface pass requested", review)
                        self.assertNotIn("written 0", review)

    def test_assessment_execution_and_destination_values_share_the_field_column(self):
        from contextlib import redirect_stdout
        from disktest.simulation.rehearse import exercise as run
        with TemporaryDirectory() as home:
            paths = Preferences(log_directory=home+"/activity", debug_directory=home+"/debug",
                                report_directory=home+"/reports")
            output = StringIO()
            with redirect_stdout(output):
                self.assertEqual(run("verify", display="normal", record="verbose",
                                     save_report=True, defaults=paths), 0)
            log, = (Path(home)/"activity").glob("*.log.txt")
            for rows, screen in ((output.getvalue().splitlines(), True),
                                 (log.read_text().splitlines(), False)):
                expected = {"Order":"Approved  revision 1", "Result":"PASS", "Procedure":"complete",
                            "Baseline health":"OK", "Final health":"OK"}
                if screen:
                    expected.update({"Recording":home+"/activity/", "Saved report":home+"/reports/",
                                     "Diagnostic file":home+"/debug/"})
                for key, value in expected.items():
                    with self.subTest(screen=screen, field=key):
                        self.assertEqual(sum(r.startswith("  "+key.ljust(22)+value) for r in rows), 1)


class OperatorObservations(TestCase):
    """A21/A24–A29. Preserve facts without replaying forecasts or unchanged polls."""

    def observation(self):
        from disktest.model import Action, Decision
        with exercise("read") as (s, _, _, _):
            return replace(s.journal.history.review, ticket=10, clock=0, method="verify",
                           result="unrecognised-content", span=None, health=None,
                           decision=Decision("FAIL", ("end layout", "final health"), ("medium fault",)),
                           next_action=Action("post", "fresh final health"))

    def test_unfinished_checks_are_not_failure_reasons_or_announced_as_launched(self):
        row = self.observation()
        for level in LEVELS[1:]:
            with self.subTest(level=level):
                screen, log = StringIO(), StringIO()
                output = Output(level, screen, level, log)
                output.emit(row, 1)
                live = log.getvalue()
                self.assertIn("FAIL   medium fault", live)
                self.assertNotIn("fault, end layout", live)
                self.assertNotIn("fresh final health", live)
                output.finish()
                self.assertIn("Outstanding", log.getvalue())
                self.assertIn("end layout, final health", log.getvalue())
                self.assertEqual(screen.getvalue(), log.getvalue())

    def test_same_observation_is_immediate_then_counted_until_a_change(self):
        from disktest.model import Action
        row = self.observation()
        for level in LEVELS[1:]:
            with self.subTest(level=level):
                screen, log = StringIO(), StringIO()
                output = Output(level, screen, level, log)
                for i in range(721):
                    wait = Action("wait", "await path", wake=60*(i+1))
                    output.emit(replace(row, ticket=10+i, clock=60*i, next_action=wait), i+1)
                    if i == 0:
                        self.assertIn(row.result, log.getvalue())
                        self.assertIn("await path", log.getvalue())
                output.emit(replace(row, ticket=731, clock=43201, result="blank"), 722)
                output.finish()
                body = log.getvalue()
                self.assertEqual(screen.getvalue(), body)
                self.assertEqual(body.count(row.result), 1)
                self.assertEqual(body.count("await path"), 1)
                self.assertIn("+720", body)
                self.assertIn("12:00:00", body)
                self.assertLess(body.index("+720"), body.index("blank"))

    def test_scope_changes_and_intervening_events_break_a_repeat(self):
        from disktest.echo import Echo
        from disktest.model import Action
        row = self.observation()
        for change in (dict(approval="renewed"), dict(revision=2), dict(session="another"),
                       dict(ticket=12), dict(next_action=Action("post", "different")),
                       dict(decision=replace(row.decision, failures=("different fault",)))):
            with self.subTest(change=change):
                echo = Echo()
                tuple(echo.rows(row))
                other = replace(replace(row, ticket=11), **change)
                self.assertIn(row.result, " ".join(line.text for line in echo.rows(other)))
        echo = Echo()
        tuple(echo.rows(row))
        tuple(echo.rows(replace(row, ticket=11)))
        self.assertIn("+1", " ".join(line.text for line in echo.flush()))
        self.assertIn(row.result, " ".join(line.text for line in echo.rows(replace(row, ticket=12))))

    def test_repeated_report_with_new_command_evidence_stays_visible(self):
        from disktest.echo import CommandStats, Echo
        from disktest.simulation.direct_fixture import reply
        row = self.observation()
        echo = Echo()
        tuple(echo.rows(row))
        commands = CommandStats()
        commands.observe((reply("diagnostics", bytes(404)),))
        lines = tuple(echo.rows(replace(row, ticket=11), commands))
        self.assertIn(row.result, " ".join(line.text for line in lines))
        self.assertIn("404 B", " ".join(line.text for line in lines))
