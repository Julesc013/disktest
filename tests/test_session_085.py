"""Whole-invocation interruption and recovery boundaries; no disk access."""
import contextlib
import io
import os
import signal
import unittest
from unittest import mock

import sys
from disktest_core import control_state
from disktest_core import engine



class SessionSignal085Tests(unittest.TestCase):
    def test_interactive_sigint_queues_pause_without_unwinding_python_state(self):
        events = []
        previous = signal.getsignal(signal.SIGINT)

        def between_commands(argv):
            events.append("before")
            os.kill(os.getpid(), signal.SIGINT)
            events.append("after")
            self.assertTrue(control_state.CONTROL_MAILBOX.pause_pending)
            return 0

        with mock.patch.object(sys.stdin, "isatty", return_value=True), \
                mock.patch.object(engine, "_main", side_effect=between_commands):
            self.assertEqual(engine.main([]), 0)
        self.assertEqual(events, ["before", "after"])
        self.assertFalse(control_state.CONTROL_MAILBOX.pause_pending)
        self.assertIs(signal.getsignal(signal.SIGINT), previous)

    def test_noninteractive_sigint_stops_with_reason_and_next_action(self):
        output, events = io.StringIO(), []

        def interrupted(argv):
            events.append("before")
            os.kill(os.getpid(), signal.SIGINT)
            events.append("after")

        with contextlib.redirect_stdout(output), \
                mock.patch.object(sys.stdin, "isatty", return_value=False), \
                mock.patch.object(engine, "_main", side_effect=interrupted):
            self.assertEqual(engine.main([]), 130)
        self.assertEqual(events, ["before"])
        text = output.getvalue()
        self.assertIn("Result", text)
        self.assertIn("Why", text)
        self.assertIn("Next", text)
        self.assertIn("without an interactive terminal", " ".join(text.split()))

    def test_termination_and_hangup_stop_orderly_and_restore_handlers(self):
        for stop_signal in (signal.SIGTERM, signal.SIGHUP):
            previous = {sig: signal.getsignal(sig) for sig in (signal.SIGINT, signal.SIGTERM, signal.SIGHUP)}
            output = io.StringIO()

            def terminate(argv):
                os.kill(os.getpid(), stop_signal)
                self.fail("Termination may not silently continue the invocation")

            with self.subTest(signal=signal.Signals(stop_signal).name), \
                    contextlib.redirect_stdout(output), \
                    mock.patch.object(sys.stdin, "isatty", return_value=True), \
                    mock.patch.object(engine, "_main", side_effect=terminate):
                self.assertEqual(engine.main([]), 130)
            self.assertIn(signal.Signals(stop_signal).name, output.getvalue())
            for sig, handler in previous.items():
                self.assertIs(signal.getsignal(sig), handler)
            self.assertFalse(control_state.CONTROL_MAILBOX.pause_pending)


if __name__ == "__main__":
    unittest.main()
