"""Shared question runner fixtures. Test cases own the expected outcomes."""
import io
from disktest import command_runner
from disktest import models
from disktest import terminal_ui


class FixtureRunner(command_runner.Runner):
    simulated = True
    def __init__(self, interactive=False):
        super().__init__(terminal_ui.UI("never", io.StringIO()))
        self.interactive = interactive
        self.history = []
        self.active = None

    def run(self, argv, **kwargs):
        self.history.append(list(argv))
        return self.capture_fixture(models.CommandResult(list(argv), 0))

    def capture_fixture(self, result):
        # Journal fixture below enters the live-only decision branch, while
        # its explicitly synthetic terminal provenance performs no native I/O.
        previous, self.simulated = self.simulated, True
        try:
            return self.command_finished(result, self.command_started(result.argv))
        finally:
            self.simulated = previous
