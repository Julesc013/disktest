"""Synthetic-only process entry for RC5 journal edge PTY captures.

These injected seams belong to development qualification, not the production
CLI. All file effects use a unique private capture fixture; application output
is emitted by the real engine, not supplied as a prerecorded transcript.
"""
import argparse
import contextlib
import errno
import os
from pathlib import Path
import sys
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "source"))
from disktest import (command_runner, engine, execution_flow, journal,
                           journal_setup, log_backing, runtime_errors)


FAULTS = ("parent-race", "target-backing", "owner-mismatch", "volatile-backing",
          "segment-close-sync", "final-close-sync", "report-race")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, add_help=False)
    parser.add_argument("--journal-fixture", choices=FAULTS, required=True)
    parser.add_argument("--journal-fixture-dir", type=Path, required=True)
    fixture, args = parser.parse_known_args(argv)
    directory = fixture.journal_fixture_dir
    if (args.count("--simulate") != 1 or args[args.index("--simulate") + 1:args.index("--simulate") + 2] != ["sata-ssd"]
            or "--interactive" not in args or not directory.is_absolute()
            or directory.resolve() != directory or not directory.is_dir()
            or not directory.parent.name.startswith("disktest-captures-")
            or directory.parent.stat().st_uid != os.geteuid()
            or directory.parent.stat().st_mode & 0o077):
        parser.error("This development entry only accepts the explicit private synthetic capture fixture")
    fault = fixture.journal_fixture
    with contextlib.ExitStack() as seams:
        if fault == "parent-race":
            actual = command_runner.Runner.local_io
            def race(runner, label, callback, *params, **kwargs):
                result = actual(runner, label, callback, *params, **kwargs)
                parent = directory / "race-parent"
                if (label == "Checking the selected log directory" and not (directory / "old-parent").exists()
                        and isinstance(result, dict) and result.get("inode") == parent.stat().st_ino
                        and result.get("device") == parent.stat().st_dev):
                    parent.rename(directory / "old-parent")
                    parent.mkdir()
                return result
            seams.enter_context(mock.patch.object(command_runner.Runner, "local_io", race))
        if fault in ("target-backing", "volatile-backing", "report-race"):
            actual_guard = log_backing.log_directory_guard
            def guard(fd, parent, device, simulated=False, **kwargs):
                if not simulated:
                    raise AssertionError("Synthetic fixture attempted a native backing route")
                held = Path(os.readlink("/proc/self/fd/" + str(fd)))
                if fault == "volatile-backing" and held == directory:
                    # A labelled synthetic mount observation, NOT a claim
                    # about this capture host's real storage topology.
                    return {"fstype": "tmpfs", "volatile": True, "backing": (),
                            "fixture_observation": "synthetic volatile mount"}
                if held == directory / "target-backed":
                    raise runtime_errors.CheckError(
                        "Log destination shares physical backing with the selected test disk; choose another disk")
                return actual_guard(fd, parent, device, simulated=simulated, **kwargs)
            seams.enter_context(mock.patch.object(log_backing, "log_directory_guard", guard))
        if fault == "owner-mismatch":
            actual_identity = journal_setup.log_operator_identity
            def different_owner():
                own = actual_identity()
                # A deliberately different, unprivileged test identity; the
                # actual directory owner check must refuse before creation.
                return dict(own, uid=(own["uid"] + 1) % (2 ** 31), route="synthetic mismatched owner")
            actual_internal = journal_setup.configure_internal_logging
            def establish_required(*params, **kwargs):
                # This fixture tests the independently optional operator
                # destination. The required journal uses the actual account.
                with mock.patch.object(journal_setup, "log_operator_identity", actual_identity):
                    return actual_internal(*params, **kwargs)
            seams.enter_context(mock.patch.object(journal_setup, "log_operator_identity", different_owner))
            seams.enter_context(mock.patch.object(journal_setup, "configure_internal_logging", establish_required))
        if fault in ("segment-close-sync", "final-close-sync"):
            trigger = directory / "injected-sync-failure"
            actual_sync, actual_close_content = os.fsync, journal.EvidenceLog._write_close_content
            def controlled_sync(fd):
                if trigger.exists():
                    raise OSError(errno.EIO, "injected closing checkpoint failure")
                return actual_sync(fd)
            def close_content(log):
                actual_close_content(log)
                if log.path == str(directory / "active.jsonl"):
                    trigger.touch()
            seams.enter_context(mock.patch.object(os, "fsync", controlled_sync))
            seams.enter_context(mock.patch.object(journal.EvidenceLog, "_write_close_content", close_content))
        if fault == "report-race":
            actual_execute = execution_flow.execute
            def execute_then_race(*params, **kwargs):
                outcome = actual_execute(*params, **kwargs)
                parent = directory / "report-parent"
                parent.rename(directory / "old-report-parent")
                parent.mkdir()
                return outcome
            seams.enter_context(mock.patch.object(execution_flow, "execute", execute_then_race))
        # Declare the seam on the real PTY before entering production UI. No
        # verdict, body text or virtual report is manufactured here.
        print("DEVELOPMENT FIXTURE: %s; synthetic target and injected boundary only." % fault, flush=True)
        return engine.main(args)


if __name__ == "__main__":
    sys.exit(main())
