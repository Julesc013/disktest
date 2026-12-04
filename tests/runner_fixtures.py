"""Explicit same-session contracts for controlled subprocess test fixtures.

These constructors are deliberately test-only. Each caller owns the synthetic
worker and qualifies its process behaviour; production admits only its finite
native backend inventory. Native names still use the production model and
argument validator, including fio's mandatory thread setting.
"""
from pathlib import Path


def fixture_runner(runtime, *args, **kwargs):
    runner = runtime.Runner(*args, **kwargs)
    native_model = runner.process_model

    def fixture_model(argv):
        if Path(argv[0]).name in runtime.NATIVE_PROCESS_MODELS:
            return native_model(argv)
        return "same-session"

    runner.process_model = fixture_model
    return runner
