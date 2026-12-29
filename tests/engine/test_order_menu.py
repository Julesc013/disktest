"""A24–28. Fresh consent belongs to one foreground prompt and one plan."""
from pathlib import Path
import os
import time
import select
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from .measure_terminals import Terminal
from .test_diagnostics import entries


class OrderMenu(TestCase):
    def at_brand(self, width=80, term="xterm", args=()):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        home = directory.name
        with patch.dict(os.environ, HOME=home, TERM=term, NO_COLOR="1",
                        XDG_STATE_HOME=home+"/state", XDG_CONFIG_HOME=home+"/cfg"):
            t = Terminal(home, 9, args=args)
        self.addCleanup(t.close)
        t.resize(width)
        t.expect(b"Select drive")
        t.send(b"\n")
        t.expect(b"Quality Order")
        t.send(b"\n")
        t.expect(b"Brand on order")
        return t, Path(home)

    def guided(self, width=80, term="xterm", args=()):
        t, home = self.at_brand(width, term, args)
        t.send(b"\n")
        preview = t.expect(b"Start or change")
        self.assertIn(b"No reference", preview)
        self.assertIn(b"(observed)", preview)
        self.assertNotIn(b"1 Write", preview)
        self.preview_text = preview.decode("utf-8")
        return t, home

    def test_enter_and_no_stay_quiet_arrow_enter_commits_current_plan(self):
        t, home = self.guided(60)
        t.expect(b"[No]")
        t.expect(b"Exit")
        t.send(b"\n"*256 + b"n\nNo\n")
        self.assertFalse(select.select([t.fd], [], [], .2)[0], "unchanged focus produced output")
        t.send(b"\x1b[D\n")
        t.expect(b"Approved  revision 1")
        t.expect(b"Result")
        t.expect(b"PASS")
        t.expect(b"Review action")
        t.send(b"exit\n")
        t.expect(b"Rehearsal closed")
        self.assertFalse(list(home.glob("*.log.txt")))

    def test_cancel_unchanged_draft_and_paste_are_never_consent(self):
        t, home = self.guided()
        for keys in (b"\x1b[200~yes\n\x1b[201~", b"1\n", b"ye\n", b"start\n",
                     b"\x1b[Ay\n", b"y\x1b[D\n"):
            t.send(keys)
            self.assertNotIn(b"Approved", t.expect(b"Start or change"))
        for end in (b"\x1b", b"cancel\n", b"apply\n"):
            t.send(b"c\n")
            t.expect(b"Apply")
            t.send(end)
            text = t.expect(b"Start or change")
            self.assertNotIn(b"Revised plan", text)
            self.assertNotIn(b"Approved", text)
        t.send(b"E\n")
        t.expect(b"Rehearsal closed")
        self.assertFalse(list(home.glob("*.log.txt")))

    def test_right_and_down_change_once_and_discard_buffered_approval(self):
        t, home = self.guided(120)
        t.send(b"\x1b[C\n")
        t.expect(b"Apply")
        t.send(b"\x1b[C"*3 + b"\napply\nyes\n")
        preview = t.expect(b"Start or change")
        self.assertEqual(preview.count(b"Revised plan"), 1)
        self.assertIn(b"Compare surface", preview)
        t.expect(b"[No]")
        t.send(b"\x1b[B\x1b[C\x1b[C\n")
        self.assertNotIn(b"Approved", t.expect(b"Rehearsal closed"))

    def test_fragmented_bracketed_paste_never_launches_from_a_later_line(self):
        for offset in (1, 2, 4, 5):
            with self.subTest(offset=offset):
                t, _ = self.guided(110)
                payload = b"\x1b[200~\nyes\n\x1b[201~"
                t.send(payload[:offset])
                time.sleep(.2)
                t.send(payload[offset:])
                time.sleep(.25)
                t.send(b"exit\n")
                t.expect(b"Exit")
                time.sleep(.15)
                while select.select([t.fd], [], [], 0)[0]:
                    try:
                        part = os.read(t.fd, 8192)
                    except OSError:
                        break
                    if not part:
                        break
                    t.pending += part
                self.assertNotIn(b"Approved", t.pending)
                self.assertIn(b"Rehearsal closed", t.pending)

    def test_resize_during_split_arrow_cannot_activate_the_new_prompt(self):
        for code in (b"[D", b"[A", b"OD"):
            with self.subTest(code=code):
                t, _ = self.guided(110)
                t.expect(b"[No]")
                t.send(b"\x1b"+code[:1])
                time.sleep(.16)
                t.resize(40)
                time.sleep(.17)
                t.send(code[1:]+b"\n")
                time.sleep(.35)
                if select.select([t.fd], [], [], 1)[0]:
                    t.pending += os.read(t.fd, 8192)
                self.assertNotIn(b"Approved", t.pending)
                self.assertIn(b"[No]", t.pending)
                t.send(b"exit\n")
                t.expect(b"Rehearsal closed")

    def test_no_interrupted_word_can_commit_any_of_its_suffixes(self):
        from disktest import menu
        for word in (b"yes", b"Yes", b"deny", b"stay", b"no yes", b"!yes", b"y", b"no", b"change", b"exit"):
            for cut in range(1, len(word)+1):
                # Two resize checks per character, before and after decoding.
                for when in (cut*2-1, cut*2):
                    times = iter(range(2*(len(word)+1)))
                    events = [bytes([value]) for value in word+b"\n"]
                    with self.subTest(word=word, cut=cut, when=when), patch.object(menu, "_byte", side_effect=events):
                        stream = menu._commands(-1, {"y","yes","no","change","exit"}, lambda: next(times)==when)
                        self.assertEqual(next(stream), "invalid")

    def test_resize_discards_the_entire_line_including_a_consent_suffix(self):
        for token in (b"deny", b"stay", b"x-yes"):
            with self.subTest(token=token):
                t, _ = self.guided(110)
                t.expect(b"[No]")
                t.send(token[:2])
                time.sleep(.15)
                t.resize(80)
                time.sleep(.15)
                t.send(token[2:]+b"\n")
                time.sleep(.35)
                if select.select([t.fd], [], [], 1)[0]:
                    t.pending += os.read(t.fd, 8192)
                self.assertNotIn(b"Approved", t.pending)
                t.send(b"exit\n")
                t.expect(b"Rehearsal closed")

    def test_resize_cancels_focused_and_partial_consent(self):
        for action in (b"\x1b[D", b"yes", b"\x1b[A"):
            with self.subTest(action=action):
                t, _ = self.guided(110)
                t.expect(b"[No]")
                t.send(action)
                if action.startswith(b"\x1b"):
                    t.expect(b"[Yes]")
                time.sleep(.1)
                t.resize(60)
                if action == b"\x1b[A":
                    t.resize(110)
                time.sleep(.2)
                t.send(b"\n")
                time.sleep(.3)
                if select.select([t.fd], [], [], .3)[0]:
                    t.pending += os.read(t.fd, 8192)
                self.assertNotIn(b"Approved", t.pending)
                self.assertIn(b"[No]", t.pending)
                t.send(b"exit\n")
                t.expect(b"Rehearsal closed")

    def test_late_recording_includes_the_same_inspection_summary(self):
        t, home = self.guided(120, args=("--fixture", "sas-direct", "--display", "verbose",
                                        "--record", "verbose"))
        t.send(b"yes\n")
        accepted = t.expect(b"Approved  revision").decode("utf-8")
        t.expect(b"Result")
        t.expect(b"PASS")
        log, = home.glob("*.log.txt")

        def summaries(text):
            return [" ".join(row.split()) for row in text.splitlines()
                    if row.strip().startswith(("SCSI commands", "SCSI result"))]

        # Discovery + inspection, then a separate idle log. Acceptance reads
        # another idle log and refreshes identity. Compare both sinks before
        # the first worker, including the observed bytes and elapsed time.
        inspection, approval = summaries(self.preview_text), summaries(accepted)
        self.assertEqual(len(inspection), 2)
        self.assertEqual(len(approval), 2)
        self.assertEqual(inspection[0], "SCSI commands INQUIRY x8 READ CAPACITY x2 LOG SENSE x5")
        self.assertEqual(approval[0], "SCSI commands LOG SENSE x1 INQUIRY x4 READ CAPACITY x1")
        self.assertTrue(inspection[1].startswith("SCSI result 15 replies "))
        self.assertTrue(approval[1].startswith("SCSI result 6 replies "))
        header = log.read_text().split("Approved  revision", 1)[0]
        self.assertEqual(summaries(header), inspection + approval)
        t.expect(b"Review action")
        t.send(b"exit\n")
        t.expect(b"Rehearsal closed")

    def test_long_brand_replaces_suggestion_without_losing_array_protection(self):
        t, home = self.at_brand()
        t.send(b"EMC"+b" "*509+b"\n")
        before = t.expect(b"STOP  Array required for EMC")
        self.assertNotIn(b"Start or change", before)
        # STOP precedes diagnostic sealing. Wait for the real status before
        # checking files, with terminal cleanup ordered before home cleanup.
        t.wait_for_exit(4)
        archive, = (home / "state").rglob("*.debug.jsonl.*")
        events = entries(archive)
        self.assertEqual((events[-1]["event"], events[-1]["code"], events[-1]["dropped"]),
                         ("close", 4, 0))
        self.assertFalse(any(e["event"] in ("intent", "settlement") for e in events))

    def test_concise_header_names_diagnostics_and_session(self):
        t, home = self.guided(80, args=("--short-test", "--display", "concise", "--record", "concise"))
        t.send(b"y\n")
        t.expect(b"Approved  revision")
        log, = home.glob("*.log.txt")
        for item in ("Session", "Short SMART"):
            self.assertIn(item, log.read_text())

    def test_plain_terminal_fresh_line_can_cancel(self):
        t, _ = self.guided(60, "dumb")
        self.assertNotIn(b"\x1b", t.expect(b"Exit"))
        t.send(b"no\nexit\n")
        self.assertNotIn(b"Approved", t.expect(b"Rehearsal closed"))

    def test_declining_a_skipped_read_restores_the_verified_result_in_both_views(self):
        t, home = self.guided(120, args=("--record", "verbose", "--save-report"))
        t.send(b"change\n")
        t.expect(b"Cancel")
        t.send(b"read\napply\n")
        t.expect(b"Start or change")
        t.send(b"yes\n")
        t.expect(b"Baseline health")
        t.send(b"\x03")
        t.expect(b"Skip read")
        t.send(b"skip\n")
        self.assertIn(b"PASS   Sample + health only", t.expect(b"Review action"))
        t.send(b"retry read\n")
        t.expect(b"Approve remaining")
        t.send(b"no\n")
        retained = t.expect(b"Review action")
        t.send(b"exit\n")
        t.expect(b"Rehearsal closed")
        t.wait_for_exit(0)
        log, = home.glob("*.log.txt")
        for text in (retained, log.read_bytes()):
            last = text.split(b"Decline")[-1]
            self.assertIn(b"PASS   Sample + health only", last)
            self.assertIn(b"Long pass left", last)
            self.assertNotIn(b"Approved  revision 2", text)

    def test_cancel_is_visible_after_the_verbose_edit_panel_is_cleared(self):
        t, _ = self.guided(120, args=("--display", "verbose"))
        t.send(b"change\n")
        t.expect(b"Cancel")
        t.send(b"read\ncancel\n")
        result = t.expect(b"Start or change")
        before, after = result.split(b"Cancelled", 1)
        self.assertIn(b"\x1b[2K", before)
        self.assertNotIn(b"\x1b[2K", after.split(b"Current plan")[0])
        self.assertIn(b"Auto / Write", after)
        self.assertIn(b"Overwrites the entire drive", after)
        self.assertNotIn(b"Approved", after)
        t.send(b"exit\n")
        t.expect(b"Rehearsal closed")

    def test_named_log_setting_and_older_spelling_select_the_same_draft(self):
        t, home = self.guided(100)
        self.assertIn("Bytes to test", self.preview_text)
        self.assertIn("What can be overwritten", self.preview_text)
        self.assertIn("Save log  none", self.preview_text)
        for command, level in ((b"save log", b"verbose"), (b"recording", b"normal")):
            t.send(b"change\n")
            self.assertIn(b"Save log", t.expect(b"Cancel"))
            t.send(command+b" "+level+b"\napply\n")
            draft = t.expect(b"Start or change")
            self.assertIn(b"Save log  "+level, draft)
            self.assertIn(b"Approval required", draft)
            self.assertNotIn(b"Approved", draft)
        t.send(b"exit\n")
        t.expect(b"Rehearsal closed")
        self.assertFalse(list(home.glob("*.log.txt")))

    def test_settings_fall_back_when_the_panel_cannot_fit(self):
        for width, height in ((12, 48), (80, 6)):
            with self.subTest(size=(width, height)):
                t, home = self.guided()
                t.expect(b"[No]")
                t.resize(width, height)
                time.sleep(.1)
                t.send(b"change\n")
                t.expect(b"Cancel")
                t.send(b"\x1b[B\x1b[C\n")
                painted = t.expect(b"Cancel")
                self.assertNotIn(b"\x1b[1A", painted)
                self.assertNotIn(b"[", painted.replace(b"\x1b[", b""))
                t.send(b"cancel\n")
                t.expect(b"Exit")
                t.resize(80)
                time.sleep(.1)
                t.send(b"exit\n")
                self.assertNotIn(b"Approved", t.expect(b"Rehearsal closed"))
                self.assertFalse(list(home.glob("*.log.txt")))

    def test_verbose_file_retains_choice_history_without_multiplying_plans(self):
        t, home = self.guided(100, args=("--record", "verbose"))
        for choice in (b"read\ncancel\n", b"verify\napply\n"):
            t.send(b"c\n")
            t.expect(b"Apply")
            t.send(choice)
            t.expect(b"Start or change")
            t.expect(b"[No]")
        self.assertFalse(list(home.glob("*.log.txt")))
        t.send(b"yes\n")
        t.expect(b"Review action")
        t.send(b"exit\n")
        t.expect(b"Rehearsal closed")
        log, = home.glob("*.log.txt")
        body = log.read_text()
        self.assertIn("Cancelled", body)
        self.assertIn("Workload auto -> verify", body)
        self.assertEqual(body.count("Test plan"), 1)
        self.assertNotIn("\x1b", body)

    def test_review_keeps_identity_coverage_and_health_with_the_grade(self):
        t, _ = self.guided(120)
        t.send(b"yes\n")
        t.expect(b"Assessment")
        summary = t.expect(b"Review action")
        for value in (b"PASS", b"Target", b"Approved work", b"Confirmed bytes", b"Health change"):
            self.assertIn(value, summary)
        self.assertNotIn(b"No grade", summary)
        t.send(b"exit\n")
        t.expect(b"Rehearsal closed")

    def test_change_replaces_a_fitting_plan_and_cancel_restores_the_warning(self):
        for level in ("concise", "normal", "verbose"):
            with self.subTest(level=level):
                t, _ = self.guided(120, args=("--display", level))
                t.expect(b"[No]")
                t.send(b"change\n")
                panel = t.expect(b"Apply")
                t.send(b"cancel\n")
                restored = t.expect(b"Start or change")
                self.assertNotIn(b"Approved", restored)
                self.assertIn(b"Approval required", restored)
                self.assertEqual(b"\x1b[J" in panel, level != "verbose")
                t.send(b"exit\n")
                t.expect(b"Rehearsal closed")

    def test_missing_log_requires_explicit_correction_or_retry_before_start(self):
        for retry in (True, False):
            with self.subTest(retry=retry), TemporaryDirectory() as parent:
                folder = Path(parent, "missing")
                t, home = self.at_brand(100, args=("--fixture", "sas-direct", "--record", "normal", "--log-directory", str(folder)))
                t.send(b"\n")
                first = t.expect(b"Output unavailable")
                self.assertIn(b"Save log", first)
                self.assertNotIn(b"Start or change", first)
                t.expect(b"Exit")
                t.send(b"yes\n")
                self.assertNotIn(b"Approved", t.expect(b"Output unavailable"))
                t.expect(b"Exit")
                if retry:
                    folder.mkdir(mode=0o700)
                    t.send(b"retry\n")
                else:
                    t.send(b"change\n")
                    t.expect(b"Cancel")
                    t.send(b"save log none\napply\n")
                preview = t.expect(b"Start or change")
                self.assertIn(b"Save log  normal" if retry else b"Save log  none", preview)
                self.assertNotIn(b"Approved", preview)
                t.expect(b"Exit")
                t.send(b"yes\n")
                t.expect(b"PASS")
                t.expect(b"Review action")
                t.send(b"exit\n")
                t.expect(b"Rehearsal closed")
                self.assertEqual(len(list(folder.glob("*.log.txt"))), int(retry))

    def test_interrupt_only_discards_the_unapplied_order_edit(self):
        t, _ = self.guided(100)
        t.send(b"change\n")
        t.expect(b"Cancel")
        t.send(b"save log verbose\n")
        t.expect(b"Verbose")
        t.send(b"\x03")
        preview = t.expect(b"Start or change")
        self.assertIn(b"Save log  none", preview)
        self.assertIn(b"Overwrites the entire drive", preview)
        self.assertNotIn(b"Approved", preview)
        t.expect(b"Exit")
        t.send(b"exit\n")
        t.expect(b"Rehearsal closed")

    def test_owner_read_only_home_is_not_offered_as_a_writable_destination(self):
        from disktest.locations import open_output
        with TemporaryDirectory() as name, patch("disktest.locations.account_home",return_value=Path(name)):
            home = Path(name)
            try:
                for mode in (0o500,0o600,0o722):
                    home.chmod(mode)
                    with self.subTest(mode=oct(mode)), self.assertRaises(PermissionError):
                        fd = open_output(home)
                        os.close(fd)
                # A scripted report can still be delivered on stdout. Pin
                # its directory for identity checks and try the copy at exit.
                home.chmod(0o500)
                os.close(open_output(home,require_write=False))
                home.chmod(0o722)
                with self.assertRaises(PermissionError):
                    os.close(open_output(home,require_write=False))
                home.chmod(0o755)
                os.close(open_output(home))
                self.assertEqual(list(home.iterdir()),[])
            finally:
                home.chmod(0o700)
