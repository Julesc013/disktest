"""Negative checks for source-bound terminal screenshot provenance.

Tiny synthetic file records exercise the verifier, not the program renderer.
Actual terminal visuals are generated separately by tools/capture_startup.py.
"""
import base64
import contextlib
import io
import copy
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import pty
import re
import select
import signal
import sys
import tempfile
import time
import unittest
from unittest import mock


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import capture_startup as startup_capture

spec = importlib.util.spec_from_file_location("verify_terminal_test083", ROOT / "tools/verify_release08.py")
verifier = importlib.util.module_from_spec(spec)
spec.loader.exec_module(verifier)
PNG = base64.b64decode("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+aHh8AAAAASUVORK5CYII=")
NAMES = ("hdd-80x50", "ssd-80x50", "startup-80x24", "startup-40x24", "hdd-40x25",
         "hdd-40x50", "ssd-120x50", "ssd-160x50", "settings-controls",
         "settings-ssd-performance", "review-routes", "scoped-exception", "logging-opt-in",
         "dumb-40x25", "no-color-80x50", "resize", "redirected",
         "diagnostic-gap-default", "diagnostic-exception", "diagnostic-exception-narrow",
         "diagnostic-exception-declined", "diagnostic-exception-cancelled",
         "locked-exception-unavailable", "diagnostic-command-exception",
         "diagnostic-exception-eof", "step-pauses", "diagnostic-safe-limited",
         "hdd-60x30", "hdd-100x50", "quit-enter-default", "quit-interrupt-return",
         "diagnostic-exception-60x30", "recovery-settings-accepted", "recovery-settings-declined",
         "keyboard-60x24", "keyboard-80x24", "keyboard-100x24", "keyboard-no-color-80x24",
         "keyboard-light-80x24", "prompt-retries-line", "prompt-retries-keyboard",
         "output-concise", "output-concise-persistence", "output-normal", "output-normal-persistence",
         "output-verbose", "output-verbose-persistence", "output-debug", "output-debug-persistence")


class VerificationIdentityTests(unittest.TestCase):
    def test_verifier_distinguishes_launcher_from_runtime_tree(self):
        receipt = {"release": "fixture", "check_count": 1,
                   "runtime_sha256": "a" * 64, "runtime_tree_sha256": "b" * 64}
        output = io.StringIO()
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "receipt.json"
            with mock.patch.object(verifier, "verify", return_value=receipt), \
                    mock.patch.object(sys, "argv", ["verify", "--output", str(path)]), \
                    contextlib.redirect_stdout(output):
                self.assertEqual(verifier.main(), 0)
            self.assertEqual(json.loads(path.read_text()), receipt)
        self.assertIn("Launcher SHA-256: " + "a" * 64, output.getvalue())
        self.assertIn("Runtime tree SHA-256: " + "b" * 64, output.getvalue())


class TerminalPromptFramingTests(unittest.TestCase):
    def test_repeated_log_label_keeps_startup_and_editor_offsets_distinct(self):
        # State-attribution unit fixture, not a rendered screenshot.
        prompts = [
            {"prompt": "Log level [Debug]:", "answer": "debug", "byte_offset": 10},
            {"prompt": "Device:", "answer": "1", "byte_offset": 20},
            {"prompt": "Start this procedure [No]:", "answer": "options", "byte_offset": 30},
            {"prompt": "Option group [0]:", "answer": "3", "byte_offset": 40},
            {"prompt": "Setting [0]:", "answer": "2", "byte_offset": 50},
            {"prompt": "Log level [Debug]:", "answer": "debug", "byte_offset": 60},
        ]
        frames = startup_capture.frame_offsets(b"x" * 80, prompts)
        self.assertEqual(frames["startup-log-level"], 10)
        self.assertEqual(frames["logging-detail"], 60)
        self.assertNotIn("logging-detail", startup_capture.frame_offsets(b"x" * 80, prompts[:2]))

    def test_capture_terminal_delivers_ctrl_c_as_a_real_signal(self):
        for inherited in ("default", "ignored", "blocked"):
            with self.subTest(inherited=inherited):
                self.assert_terminal_signal(inherited)

    def assert_terminal_signal(self, inherited):
        master, slave = pty.openpty()
        # The contract here is the controlling terminal's real SIGINT
        # delivery. Block it before readiness and consume it with sigwait so
        # input()/pause's ready-to-block gap cannot lose the Python wakeup.
        script = ("import os,signal,sys\n"
                  "assert os.tcgetpgrp(0) == os.getpgrp()\n"
                  "ignored=signal.getsignal(signal.SIGINT)==signal.SIG_IGN\n"
                  "blocked=signal.SIGINT in signal.pthread_sigmask(signal.SIG_BLOCK,[])\n"
                  "signal.signal(signal.SIGINT,signal.SIG_DFL)\n"
                  "signal.pthread_sigmask(signal.SIG_BLOCK,{signal.SIGINT})\n"
                  "print('Inherited ignored=%s blocked=%s' % (ignored,blocked),flush=True)\n"
                  "print('Ready for Ctrl+C: ',end='',flush=True)\n"
                  "received=signal.sigwait({signal.SIGINT})\n"
                  "assert received==signal.SIGINT\n"
                  "print('\\nReceived SIGINT',flush=True)\n")
        previous_handler = signal.getsignal(signal.SIGINT)
        previous_mask = signal.pthread_sigmask(signal.SIG_BLOCK, [])
        try:
            signal.signal(signal.SIGINT, signal.SIG_IGN if inherited == "ignored" else signal.default_int_handler)
            signal.pthread_sigmask(signal.SIG_BLOCK if inherited == "blocked" else signal.SIG_UNBLOCK,
                                   {signal.SIGINT})
            process = startup_capture.capture.launch_pty(
                [sys.executable, '-u', '-c', script], slave, dict(os.environ))
        finally:
            signal.signal(signal.SIGINT, previous_handler)
            signal.pthread_sigmask(signal.SIG_SETMASK, previous_mask)
            os.close(slave)
        data = bytearray()
        sent = False
        deadline = time.monotonic() + 5
        try:
            while b'Received SIGINT' not in data and time.monotonic() < deadline:
                if select.select([master], [], [], .1)[0]:
                    try:
                        chunk = os.read(master, 65536)
                    except OSError:
                        break
                    if not chunk:
                        break
                    data.extend(chunk)
                    if b'Ready for Ctrl+C: ' in data and not sent:
                        os.write(master, b'\x03')
                        sent = True
            self.assertTrue(sent, data.decode('utf-8', 'replace'))
            expected = ('Inherited ignored=%s blocked=%s' %
                        (inherited == "ignored", inherited == "blocked")).encode()
            self.assertIn(expected, data)
            self.assertIn(b'Received SIGINT', data)
            self.assertEqual(process.wait(timeout=5), 0)
        finally:
            if process.poll() is None:
                process.kill()
                process.wait(timeout=5)
            os.close(master)

    def test_prompt_reader_tolerates_every_split_of_colored_prompt_bytes(self):
        prompts = [
            ("Next action [Continue]", "Next action [Continue]:"),
            ("Continue with these changes [No]", "Continue with these changes [No]:"),
            ("Start this procedure [No]", "Start this procedure [No]:"),
            ("Quit this run? [No]", "Quit this run? [No]:"),
            ("Reuse these settings for a fresh run [No]", "Reuse these settings for a fresh run [No]:"),
            ("Continue with these changes [Yes / No (Enter)]", "Continue with these changes [Yes / No (Enter)]:"),
            ("After baseline: press Enter to continue", "After baseline: press Enter to continue:"),
            ("Start this procedure [Yes / No (Enter)]", "Start this procedure [Yes / No (Enter)]:"),
            ("Quit this run? [Yes / No (Enter)]", "Quit this run? [Yes / No (Enter)]:"),
            ("Reuse these settings for a fresh run [Yes / No (Enter)]", "Reuse these settings for a fresh run [Yes / No (Enter)]:"),
        ]
        for label, expected in prompts:
            # These are the controls emitted by the real narrow-screen capture.
            raw = ("\x1b[1mScoped continuation\x1b[0m\r\n"
                   "\x1b[1;36m" + label + ": \x1b[0m").encode("utf-8")
            for boundary in range(len(raw) + 1):
                with self.subTest(label=label, boundary=boundary):
                    partial = raw[:boundary].decode("utf-8")
                    result = startup_capture.prompt_reader(partial)
                    self.assertIn(result, (None, expected))
                    self.assertEqual(startup_capture.prompt_reader(raw.decode("utf-8")), expected)

    def test_debug_invocation_boundary_is_distinct_from_later_decision_delivery(self):
        prefix = b'{"kind":"invocation.finish","payload":{"exit_before_delivery":0}}\n'
        raw = prefix + b'{"kind":"journal.close"}\n{"kind":"message","payload":{"decision_id":"fixture"}}\n'
        offsets = startup_capture.frame_offsets(raw, [])
        self.assertEqual(offsets.get("finish"), len(prefix))
        self.assertEqual(offsets["conclusion"], len(raw))
        case = next(row for row in startup_capture.cases() if row["name"] == "output-debug")
        self.assertIn("finish", case["images"])
        self.assertIn("conclusion", case["images"])

    def test_split_status_after_echo_cannot_reopen_an_answered_destination(self):
        question = "Log destination [/tmp/drive.log.txt]: "
        self.assertEqual(startup_capture.prompt_reader(question), question.strip())
        echo = "/tmp/activity.log.txt\r\n"
        status = ("Procedure for this drive\r\n  Temperature: off\r\n"
                  "Recording destinations\r\n  Private Debug: active: /tmp/debug.jsonl\r\n")
        for boundary in range(len(status) + 1):
            with self.subTest(boundary=boundary):
                self.assertIsNone(startup_capture.prompt_reader(question + echo + status[:boundary]))
        new = "Start this procedure [No]: "
        self.assertEqual(startup_capture.prompt_reader(question + echo + status + new), new.strip())

    def test_short_keyboard_question_is_ready_only_after_its_final_default_prompt(self):
        prefix = ("\x1b[?2004hArrows/Tab: focus | Enter: select | Esc: stay here\r\n"
                  "Yes [y] | > No [n] < | Options [o] | Details [d]\r\n")
        question = "Start this procedure [No]: "
        # A footer/choice write alone must not submit an answer before the
        # final question. This fixture represents RC2's emitted order.
        self.assertIsNone(startup_capture.prompt_reader(prefix))
        previous = "\x1b[?2004hStart this procedure [No]: \r\n\x1b[?2004l\r\n"
        self.assertIsNone(startup_capture.prompt_reader(previous + prefix.split("Yes [y]", 1)[0].rstrip("\r\n")))
        self.assertIsNone(startup_capture.prompt_reader(prefix + question[:-2]))
        self.assertEqual(startup_capture.prompt_reader(prefix + question), question.strip())
        self.assertIsNone(startup_capture.prompt_reader(prefix + question + "\r\n\x1b[?2004l"))

    def test_prompt_reader_still_rejects_invalid_complete_controls(self):
        for control in ("\x1b[2J", "\x1b[1B", "\x1b]0;title\x07"):
            with self.subTest(control=repr(control)):
                with self.assertRaisesRegex(RuntimeError, "terminal control|cursor/screen control"):
                    startup_capture.prompt_reader(control + "Continue with these changes [Yes / No (Enter)]: ")

    def test_keyboard_redraw_waits_for_complete_footer_and_reads_current_choice(self):
        title = "Start this procedure"
        footer = "Arrows/Tab: focus | Enter: select | Esc: stay here"
        initial = "\x1b[?2004h" + title + "\r\nYes | > No <\r\n" + footer
        redraw = (initial + "\r\x1b[1A\x1b[1A\r\x1b[2K" + title +
                  "\r\n\r\x1b[2K> Yes < | No\r\n\r\x1b[2K" + footer)
        self.assertIsNone(startup_capture.prompt_reader(initial[:-1]))
        result = startup_capture.prompt_reader(redraw)
        self.assertIn("> Yes < | No", result)
        self.assertNotIn("Yes | > No <", result)
        self.assertTrue(result.endswith(footer))
        self.assertIsNone(startup_capture.prompt_reader(redraw + "\r\n\x1b[?2004l"))

    def test_keyboard_action_named_details_is_not_a_detail_prompt(self):
        raw = ("Start this procedure\r\nYes | > No < | Options [o]\r\n"
               "Details [d] | Change drive [c] | Help [h] | Quit [q]\r\n"
               "Arrows/Tab: focus | Enter: select | Esc: stay here")
        pattern = startup_capture.capture.old_gallery.PROMPT_LABEL.pattern + "|Detail"
        with mock.patch.object(startup_capture.capture.old_gallery, "PROMPT_LABEL", re.compile(pattern)):
            self.assertTrue(startup_capture.prompt_reader(raw).startswith("Start this procedure"))

    def test_incomplete_controls_are_waited_for_but_rejected_at_capture_end(self):
        for control in ("\x1b", "\x1b[", "\x1b[1;36", "\x1b[0"):
            with self.subTest(control=repr(control)):
                raw = "\x1b[1;36mContinue with these changes [Yes / No (Enter)]: " + control
                self.assertIsNone(startup_capture.prompt_reader(raw))
                with self.assertRaisesRegex(RuntimeError, "Unrecognized terminal control"):
                    startup_capture.capture.old_gallery.printable_terminal(raw)


class NarrowDecisionViewportTests(unittest.TestCase):
    def test_separate_choice_row_and_short_default_are_both_required(self):
        facts = "Issue: gap\nAdds: work\nData: erased\nResult: limited\nTarget: synthetic\n"
        choices = "Yes [y] | No [n] | Options [o] | Details [d] | Limited [l]\n"
        question = "Continue with these changes [No]:"
        startup_capture.require_decision_viewport(facts + choices + question)
        for changed in (choices.replace("Yes [y]", ""), choices.replace("No [n]", "")):
            with self.subTest(choices=changed), self.assertRaisesRegex(RuntimeError, "Enter default"):
                startup_capture.require_decision_viewport(facts + changed + question)
        for default in ("Yes", "", "No / Yes"):
            with self.subTest(default=default), self.assertRaisesRegex(RuntimeError, "Enter default"):
                startup_capture.require_decision_viewport(facts + choices + question.replace("[No]", "[" + default + "]"))

    def test_critical_scope_labels_cannot_scroll_above_the_prompt(self):
        # A structural verifier fixture, not an invented screenshot/session.
        lines = ["Issue: synthetic gap", "Adds: synthetic selected operation",
                 "Data: synthetic destructive consequence", "Result: missing evidence remains",
                 "Target: synthetic identity", "Continue with these changes [Yes / No (Enter)]:"]
        startup_capture.require_decision_viewport("\n".join(lines))
        for removed in range(len(lines)):
            with self.subTest(missing=lines[removed]):
                with self.assertRaisesRegex(RuntimeError, "Scoped decision"):
                    startup_capture.require_decision_viewport("\n".join(lines[:removed] + lines[removed + 1:]))

    def test_navigation_actions_preserve_the_explicit_default_no_requirement(self):
        facts = "Issue: gap\nAdds: work\nData: erased\nResult: limited\nTarget: synthetic\n"
        prompt = "Continue with these changes [Yes / No (Enter) / Options / Details / Change drive / Help / Quit / Limited]:"
        startup_capture.require_decision_viewport(facts + prompt)
        for changed in (prompt.replace("No (Enter)", "No"), prompt.replace("Yes / ", ""),
                        prompt.replace("No (Enter)", "Yes (Enter)")):
            with self.subTest(prompt=changed), self.assertRaisesRegex(RuntimeError, "Enter default"):
                startup_capture.require_decision_viewport(facts + changed)

    def test_keyboard_review_keeps_identity_scope_default_and_actions_visible(self):
        # Structural negative fixtures, not invented screenshots or sessions.
        required = ("Target: synthetic", "Erases existing partitions and data on this drive.",
            "Start this procedure", "> No [n] <", "Options [o]", "Details [d]",
            "Change drive [c]", "Help [h]", "Quit [q]")
        startup_capture.require_review_viewport("\n".join(required))
        for removed in range(len(required)):
            with self.subTest(missing=required[removed]), self.assertRaisesRegex(RuntimeError, "Keyboard review"):
                startup_capture.require_review_viewport("\n".join(required[:removed] + required[removed + 1:]))


class TerminalCaptureIntegrityTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)
        self.images = self.root / "docs/images"
        self.images.mkdir(parents=True)
        generator = self.root / "tools/renderer.py"
        generator.parent.mkdir()
        generator.write_text("# Synthetic verifier fixture, not a screenshot generator.\n")
        self.manifest = {"schema_version": 2, "complete_matrix": True,
            "program_version": "0.8.3", "source_sha256": "a" * 64,
            "generator_inputs": {"tools/renderer.py": verifier.digest(generator)},
            "cases": [self.case(name) for name in NAMES]}
        self.manifest["gallery"] = self.artifact("index.html", b"<html>Verifier fixture</html>")
        self.summary()

    def artifact(self, name, data):
        path = self.images / name
        path.write_bytes(data)
        return {"file": name, "bytes": len(data), "sha256": hashlib.sha256(data).hexdigest()}

    def case(self, name):
        files = [self.artifact(name + ".ansi.txt", b"source\n"),
                 self.artifact(name + ".txt", b"source\n"),
                 self.artifact(name + ".png", PNG),
                 self.artifact(name + ".viewport.txt", b"source\n")]
        return {"name": name, "program_version": "0.8.3", "source_sha256": "a" * 64,
            "command": ["python3", "run.py", "--simulate", "sata-hdd"],
            "columns": 80, "rows": 50, "files": files, "prompts": [],
            "images": [{"file": name + ".png", "source_sha256": files[0]["sha256"],
                "source_end_byte": 7, "viewport_sha256": files[3]["sha256"],
                "pixel_width": 1, "pixel_height": 1}]}

    def summary(self):
        self.manifest["summary"] = {"sessions": len(self.manifest["cases"]),
            "images": sum(len(c["images"]) for c in self.manifest["cases"]),
            "prompts": 0, "physical_hardware_qualified": False}

    def verify(self):
        (self.images / "startup-manifest.json").write_text(json.dumps(self.manifest))
        def require(value, message):
            self.assertTrue(value, message)
        verifier.verify_startup_captures(self.root, "0.8.3", "a" * 64, require)

    def test_current_capture_manifest_accepts_intact_records(self):
        self.verify()

    def test_decision_and_display_paths_cannot_be_omitted_from_complete_matrix(self):
        original = copy.deepcopy(self.manifest["cases"])
        for name in NAMES[22:]:
            with self.subTest(missing=name):
                self.manifest["cases"] = [case for case in original if case["name"] != name]
                self.summary()
                with self.assertRaisesRegex(AssertionError, "scoped exception decisions"):
                    self.verify()

    def test_gallery_is_bound_by_size_and_digest(self):
        (self.images / "index.html").write_text("<html>Altered</html>")
        with self.assertRaisesRegex(AssertionError, "index.html"):
            self.verify()

    def test_unlisted_old_image_cannot_survive_as_current_gallery_evidence(self):
        (self.images / "stale-screen.png").write_bytes(PNG)
        with self.assertRaisesRegex(AssertionError, "only manifest-bound"):
            self.verify()

    def test_transcript_change_cannot_keep_a_valid_image_receipt(self):
        (self.images / (NAMES[0] + ".ansi.txt")).write_bytes(b"forged\n")
        with self.assertRaisesRegex(AssertionError, "artifact hash/size"):
            self.verify()

    def test_viewport_binding_and_png_dimensions_are_checked(self):
        frame = self.manifest["cases"][0]["images"][0]
        frame["source_end_byte"] = 999
        with self.assertRaisesRegex(AssertionError, "byte offset"):
            self.verify()
        frame["source_end_byte"] = 7
        frame["pixel_width"] = 2
        with self.assertRaisesRegex(AssertionError, "PNG dimensions"):
            self.verify()

    def test_historical_comparison_requires_the_exact_pinned_source(self):
        case = self.case("baseline-081-fixture")
        case.update(program_version="0.8.1",
            source_sha256="aeba785c263c1794852ba15364172eb72f49b3cb8e78498e96fdc7a18e0a20b1",
            historical_commit="11a9c73f6b4ba06ad4a1f0494e4e0e94b656e723")
        self.manifest["cases"].append(case)
        self.summary()
        self.verify()
        case["historical_commit"] = "0" * 40
        with self.assertRaisesRegex(AssertionError, "runtime provenance"):
            self.verify()

    def test_historical_source_cannot_masquerade_as_current_coverage(self):
        case = self.manifest["cases"][0]
        case.update(program_version="0.8.1",
            source_sha256="aeba785c263c1794852ba15364172eb72f49b3cb8e78498e96fdc7a18e0a20b1",
            historical_commit="11a9c73f6b4ba06ad4a1f0494e4e0e94b656e723")
        with self.assertRaisesRegex(AssertionError, "Current and historical"):
            self.verify()

    def test_incomplete_matrix_and_inflated_summary_are_rejected(self):
        self.manifest["complete_matrix"] = False
        with self.assertRaisesRegex(AssertionError, "complete versioned"):
            self.verify()
        self.manifest["complete_matrix"] = True
        self.manifest["summary"]["images"] += 1
        with self.assertRaisesRegex(AssertionError, "summary counts"):
            self.verify()


if __name__ == "__main__":
    unittest.main()

