"""Shared remedies fixtures. Test cases own the expected outcomes."""
import unittest
from unittest import mock
import subprocess
from disktest import simulation


class RemedyFixture(unittest.TestCase):

    def setUp(self):
        patch = mock.patch.object(subprocess, "Popen",
                                  side_effect=AssertionError("Native I/O forbidden in remedy fixtures"))
        patch.start()
        self.addCleanup(patch.stop)

    @staticmethod
    def async_runner(transform):
        class Injected(simulation.SimRunner):
            def __init__(self, *args, **kwargs):
                super().__init__(*args, **kwargs)
                self.injected = []

            def command_finished(self, result, provenance):
                argv = result.argv
                if (argv[0] == "fio" and "--rw=read" in argv and
                        result.returncode and "io_setup" in result.stderr):
                    transform(result)
                    self.injected.append(result)
                return super().command_finished(result, provenance)
        return Injected

    @staticmethod
    def optional_runner(extra):
        class Injected(simulation.SimRunner):
            def __init__(self, *args, **kwargs):
                super().__init__(*args, **kwargs)
                self.injected = []
                self.failure_index = None

            def command_finished(self, result, provenance):
                argv = result.argv
                if argv[:2] == ["nvme", "id-ctrl"] and "-H" in argv and not self.injected:
                    result.returncode, result.stdout = 1, ""
                    result.stderr = "id-ctrl: unknown option -H\n" + extra
                    self.injected.append(result)
                    self.failure_index = len(self.history) - 1
                return super().command_finished(result, provenance)
        return Injected
