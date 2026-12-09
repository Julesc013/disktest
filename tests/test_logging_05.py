"""Optional logging tests using disposable ordinary files only."""
import concurrent.futures
import contextlib
import errno
import io
import os
import stat
import tempfile
import threading
import unittest
from pathlib import Path
from unittest import mock

from journal_fixtures import events, messages, stream_bytes
from disktest_core import engine
from disktest_core import execution_flow
from disktest_core import journal as journal_store
from disktest_core import process_supervision
from disktest_core import runtime_errors



def allowed_directory(fd, status):
    if not stat.S_ISDIR(status.st_mode):
        raise AssertionError("Guard did not receive a held directory")


class LogFilenameTests(unittest.TestCase):
    def test_identity_filename_is_portable_and_has_expected_suffix(self):
        value = journal_store.suggested_log_name("Dell", "INTEL NVMe 2000GB", "MOCK-123")
        self.assertEqual(value, "Dell_INTEL_NVMe_2000GB_MOCK-123.log.txt")
        bad = journal_store.suggested_log_name("../HP/HPE\x1b[31m", "a/b\\c\n\0", "../..")
        self.assertNotIn("/", bad)
        self.assertNotIn("\\", bad)
        self.assertNotIn("\x1b", bad)
        self.assertNotIn("\n", bad)
        self.assertTrue(bad.endswith(".log.txt"))

    def test_bounded_long_identity_names_retain_distinguishing_hash(self):
        one = journal_store.suggested_log_name("B" * 100, "M" * 500, "S" * 500 + "1")
        two = journal_store.suggested_log_name("B" * 100, "M" * 500, "S" * 500 + "2")
        self.assertNotEqual(one, two)
        self.assertLessEqual(len(one.encode("utf-8")), 190)
        self.assertEqual(journal_store.suggested_log_name("", None, ""),
                         "UNKNOWN-BRAND_UNKNOWN-MODEL_UNKNOWN-SERIAL.log.txt")


class EvidenceLogTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.path = self.root / "MOCK_MODEL_SERIAL.log.txt"
        self.logs = []
        self.addCleanup(self.close_all)

    def close_all(self):
        for log in self.logs:
            try:
                log.close()
            except runtime_errors.CheckError:
                pass

    def logger(self, **kwargs):
        # These low-level contract tests inject syscall mocks in this process.
        # The same direct methods run inside the production worker; IPC and
        # cross-process fault semantics have dedicated test_logging_07 coverage.
        kwargs.setdefault("isolated", False)
        log = journal_store.EvidenceLog(**kwargs)
        self.logs.append(log)
        return log

    def test_pending_and_declined_logging_never_touch_files(self):
        log = self.logger()
        log.write("setup\n")
        log.write("raw machine evidence\n", "debug")
        self.assertEqual(list(self.root.iterdir()), [])
        self.assertEqual(log.buffered_records, 2)
        log.discard()
        log.write("later output\n")
        self.assertEqual(log.buffered_bytes, 0)
        self.assertEqual(log.buffered_records, 0)
        self.assertEqual(list(self.root.iterdir()), [])
        with self.assertRaises(runtime_errors.CheckError):
            log.open(self.path, allowed_directory)

    def test_debug_log_replays_all_initial_categories_in_order(self):
        log = self.logger()
        log.write("first display\n")
        log.write("second native\n", "native")
        log.write("third JSON\n", "debug")
        opened = log.open(self.path, allowed_directory)
        log.write("fourth runtime\n")
        log.close()
        text = self.path.read_text()
        self.assertEqual(opened, str(self.path))
        self.assertEqual(log.level, "debug")
        positions = [text.index(value) for value in ("first display", "second native", "third JSON", "fourth runtime")]
        self.assertEqual(positions, sorted(positions))
        self.assertEqual(events(self.path)[-1]["kind"], "journal.close")
        self.assertTrue(log.closed_cleanly)
        self.assertEqual(stat.S_IMODE(self.path.stat().st_mode), 0o600)

    def test_creation_synchronizes_file_then_new_directory_entry(self):
        log = self.logger()
        sync = os.fsync
        calls = []
        def record_sync(fd):
            calls.append((fd, stat.S_ISDIR(os.fstat(fd).st_mode)))
            return sync(fd)
        with mock.patch.object(os, "fsync", side_effect=record_sync):
            log.open(self.path, allowed_directory)
        self.assertEqual(calls, [(log.fd, False), (log.directory_fd, True)])
        self.assertFalse(log.failed)

    def test_directory_sync_failure_latches_and_prevents_workload(self):
        log = self.logger()
        private = self.logger(level="debug", role="internal-debug")
        sync = os.fsync
        selected_parent = self.root.stat()
        def fail_directory(fd):
            observed = os.fstat(fd)
            if (stat.S_ISDIR(observed.st_mode) and
                    (observed.st_dev, observed.st_ino) == (selected_parent.st_dev, selected_parent.st_ino)):
                raise OSError(errno.EIO, "synthetic directory synchronization failure")
            return sync(fd)
        def factory(*args, **kwargs):
            return private if kwargs.get("role") == "internal-debug" else log
        with mock.patch.object(journal_store, "EvidenceLog", side_effect=factory), \
                mock.patch.object(os, "fsync", side_effect=fail_directory), \
                mock.patch.object(execution_flow, "execute", side_effect=AssertionError("workload cannot start")) as execute, \
                contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            code = engine.main(["--simulate", "sata-ssd", "--yes", "--job-checked",
                            "--allow-destructive", "--log", str(self.path), "--color", "never"])
        self.assertEqual(code, 2)
        execute.assert_not_called()
        self.assertTrue(log.failed)
        self.assertTrue(log.closed)
        self.assertFalse(log.active)
        self.assertFalse(log.closed_cleanly)
        self.assertIn("directory entry", log.failure_reason)
        self.assertTrue(self.path.exists())
        self.assertTrue(private.closed_cleanly)

    def test_log_verbosity_filters_prelude_and_live_output_independently(self):
        for level, native, debug in (("concise", False, False), ("normal", False, False),
                                      ("verbose", True, False), ("debug", True, True)):
            with self.subTest(level=level):
                path = self.root / (level + ".txt")
                log = self.logger(level=level)
                for category in journal_store.LOG_CATEGORIES:
                    log.write("pre-%s\n" % category, category)
                log.open(path, allowed_directory)
                for category in journal_store.LOG_CATEGORIES:
                    log.write("post-%s\n" % category, category)
                log.close()
                text = path.read_text()
                for prefix in ("pre", "post"):
                    self.assertIn(prefix + "-display", text)
                    self.assertIn(prefix + "-progress", text)
                    self.assertEqual(prefix + "-native" in text, native)
                    self.assertEqual(prefix + "-debug" in text, debug)

    def test_controls_are_escaped_but_chunk_and_line_structure_preserved(self):
        log = self.logger()
        log.write("prefix ")
        log.write("suffix\n\t\x1b[31m\r\0\u202eΩ\n", "native")
        log.open(self.path, allowed_directory)
        log.close()
        data = self.path.read_bytes()
        self.assertIn("prefix suffix\n\t\\x1b[31m\\x0d\\x00\\u202eΩ\n".encode(), messages(self.path).encode())
        self.assertNotIn(b"\x1b", data)
        self.assertNotIn(b"\r", data)
        self.assertNotIn(b"\0", data)

    def test_buffer_bytes_and_record_count_are_bounded_and_overflow_is_not_hidden(self):
        for kwargs, chunks in (({"max_buffer_bytes": 12}, ["x" * 8, "y" * 8]),
                                ({"max_buffer_records": 2}, ["a", "b", "c"])):
            with self.subTest(kwargs=kwargs):
                log = self.logger(**kwargs)
                for chunk in chunks:
                    log.write(chunk)
                self.assertTrue(log.prelude_truncated)
                self.assertEqual(log.buffered_bytes, 0)
                self.assertEqual(log.buffered_records, 0)
                log.write("ignored after overflow" * 100)
                with self.assertRaisesRegex(runtime_errors.CheckError, "bounded pre-log buffer"):
                    log.open(self.path, allowed_directory)
                self.assertFalse(self.path.exists())

    def test_existing_files_symlinks_directories_and_fifo_are_never_overwritten(self):
        original = self.root / "original.txt"
        original.write_text("existing evidence")
        symlink = self.root / "link.txt"
        symlink.symlink_to(original)
        directory = self.root / "directory"
        directory.mkdir()
        fifo = self.root / "pipe"
        os.mkfifo(fifo)
        for path in (original, symlink, directory, fifo):
            with self.subTest(path=path):
                with self.assertRaises(runtime_errors.CheckError):
                    self.logger().open(path, allowed_directory)
        self.assertEqual(original.read_text(), "existing evidence")
        self.assertTrue(symlink.is_symlink())

    def test_symlinked_parent_is_rejected_before_creation(self):
        actual = self.root / "actual"
        actual.mkdir()
        link = self.root / "parent-link"
        link.symlink_to(actual, target_is_directory=True)
        with self.assertRaises(runtime_errors.CheckError):
            self.logger().open(link / "new.txt", allowed_directory)
        self.assertEqual(list(actual.iterdir()), [])

    def test_target_guard_runs_before_any_creation_and_can_reject(self):
        seen = []
        def reject(fd, status):
            seen.append((fd, status.st_dev))
            self.assertFalse(self.path.exists())
            return False
        log = self.logger()
        with self.assertRaisesRegex(runtime_errors.CheckError, "separate"):
            log.open(self.path, reject)
        self.assertTrue(seen)
        self.assertFalse(self.path.exists())
        self.assertFalse(log.failed)
        log.open(self.path, allowed_directory)
        self.assertTrue(log.active)

    def test_missing_guard_and_invalid_paths_never_create_files(self):
        for path in ("", "\n", str(self.path) + "\0", str(self.root) + "/", 123):
            with self.subTest(path=repr(path)):
                with self.assertRaises(runtime_errors.CheckError):
                    self.logger().open(path, allowed_directory)
        with self.assertRaises(runtime_errors.CheckError):
            self.logger().open(self.path, None)
        self.assertFalse(self.path.exists())

    def test_exclusive_creation_prevents_concurrent_runs_sharing_a_file(self):
        barrier = threading.Barrier(2)
        logs = [self.logger(), self.logger()]
        def create(log):
            barrier.wait(timeout=5)
            try:
                log.open(self.path, allowed_directory)
                return True
            except runtime_errors.CheckError:
                return False
        with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(create, logs))
        self.assertEqual(sorted(results), [False, True])
        self.assertEqual(sum(log.active for log in logs), 1)

    def test_partial_writes_are_completed_without_losing_bytes(self):
        log = self.logger()
        log.open(self.path, allowed_directory)
        original_write = os.write
        with mock.patch.object(os, "write", side_effect=lambda fd, data: original_write(fd, data[:3])):
            log.write("PARTIAL-WRITE-CONTENT\n")
        log.close()
        self.assertIn("PARTIAL-WRITE-CONTENT\n", messages(self.path))
        self.assertEqual(log.bytes_written, self.path.stat().st_size)

    def test_enospc_latches_failure_and_blocks_all_later_writes(self):
        log = self.logger()
        log.open(self.path, allowed_directory)
        with mock.patch.object(os, "write", side_effect=OSError(errno.ENOSPC, "mock disk full")):
            with self.assertRaisesRegex(runtime_errors.CheckError, "partial record"):
                log.write("will fail")
        self.assertTrue(log.failed)
        with self.assertRaisesRegex(runtime_errors.CheckError, "blocked"):
            log.write("must never continue")
        self.assertFalse(log.close())
        self.assertFalse(log.active)
        self.assertNotIn("must never continue", self.path.read_text())

    def test_zero_progress_write_and_checkpoint_failure_are_not_success(self):
        log = self.logger()
        log.open(self.path, allowed_directory)
        with mock.patch.object(os, "write", return_value=0):
            with self.assertRaises(runtime_errors.CheckError):
                log.write("x")
        other = self.logger()
        other.open(self.root / "other.txt", allowed_directory)
        with mock.patch.object(os, "fsync", side_effect=OSError(errno.EIO, "mock sync failure")):
            with self.assertRaises(runtime_errors.CheckError):
                other.checkpoint()
        self.assertTrue(other.failed)
        self.assertFalse(other.closed_cleanly)

    def test_destination_replacement_unlink_and_external_append_are_detected(self):
        for kind in ("replace", "unlink", "append"):
            with self.subTest(kind=kind):
                path = self.root / (kind + ".txt")
                log = self.logger()
                log.open(path, allowed_directory)
                if kind == "replace":
                    path.rename(self.root / (kind + "-moved.txt"))
                    path.write_text("replacement untouched")
                elif kind == "unlink":
                    path.unlink()
                else:
                    with path.open("a") as stream:
                        stream.write("external content")
                with self.assertRaises(runtime_errors.CheckError):
                    log.write("must not append")
                self.assertTrue(log.failed)
                if kind == "replace":
                    self.assertEqual(path.read_text(), "replacement untouched")

    def test_reselection_revalidates_location_and_stops_on_current_target_conflict(self):
        log = self.logger()
        log.open(self.path, allowed_directory)
        checks = []
        log.validate_location(lambda fd, st: checks.append((fd, st.st_dev)))
        self.assertTrue(checks)
        with self.assertRaises(runtime_errors.CheckError):
            log.validate_location(lambda fd, st: False)
        self.assertTrue(log.failed)
        with self.assertRaises(runtime_errors.CheckError):
            log.write("new target evidence must not write to that target")

    def test_explicit_owner_is_applied_to_new_fd_only(self):
        log = self.logger()
        owner = (os.geteuid(), os.getegid())
        with mock.patch.object(os, "fchown", wraps=os.fchown) as change:
            log.open(self.path, allowed_directory, owner=owner)
        change.assert_called_once_with(log.fd, *owner)
        self.assertEqual(stat.S_IMODE(self.path.stat().st_mode), 0o600)

    def test_renamed_parent_invalidates_the_displayed_log_path(self):
        original = self.root / "original-parent"
        original.mkdir()
        path = original / "evidence.log.txt"
        log = self.logger()
        log.open(path, allowed_directory)
        log.write("before parent rename\n")
        moved = self.root / "renamed-parent"
        original.rename(moved)
        before = (moved / path.name).read_bytes()
        with self.assertRaises(runtime_errors.CheckError):
            log.write("this must not be appended at an undisclosed path\n")
        self.assertTrue(log.failed)
        self.assertEqual((moved / path.name).read_bytes(), before)

    def test_chown_failure_closes_descriptor_and_preserves_non_overwrite_rule(self):
        log = self.logger()
        descriptors = []
        def fail(fd, uid, gid):
            descriptors.append(fd)
            raise PermissionError(errno.EPERM, "mock chown refusal")
        with mock.patch.object(os, "fchown", side_effect=fail):
            with self.assertRaisesRegex(runtime_errors.CheckError, "empty file may remain"):
                log.open(self.path, allowed_directory, owner=(os.geteuid(), os.getegid()))
        self.assertFalse(log.active)
        self.assertTrue(log.failed)
        self.assertTrue(self.path.exists())
        self.assertEqual(self.path.stat().st_size, 0)
        with self.assertRaises(OSError):
            os.fstat(descriptors[0])
        with self.assertRaises(runtime_errors.CheckError):
            log.open(self.path, allowed_directory)
        with self.assertRaises(runtime_errors.CheckError):
            log.open(self.root / "retry-must-not-create.txt", allowed_directory)
        self.assertFalse((self.root / "retry-must-not-create.txt").exists())

    def test_invalid_owner_is_rejected_before_creation(self):
        for owner in ((True, 1), (-1, 1), (1, -1), (2 ** 32 - 1, 1), [1, 1], (1,)):
            with self.subTest(owner=owner):
                with self.assertRaises(runtime_errors.CheckError):
                    self.logger().open(self.path, allowed_directory, owner=owner)
        self.assertFalse(self.path.exists())

    def test_cancellation_in_guard_preserves_cancellation_and_closes_directory(self):
        descriptors = []
        def cancel(fd, status):
            descriptors.append(fd)
            raise runtime_errors.Cancelled("cancel during location audit")
        with self.assertRaises(runtime_errors.Cancelled):
            self.logger().open(self.path, cancel)
        self.assertFalse(self.path.exists())
        with self.assertRaises(OSError):
            os.fstat(descriptors[0])

    def test_level_changes_are_validated_and_visible_in_active_log(self):
        log = self.logger(level="concise")
        log.open(self.path, allowed_directory)
        for choice in ("debug", "silent"):
            with self.assertRaises(runtime_errors.CheckError):
                log.level = choice
        self.assertEqual(log.level, "concise")
        log.write("summary retained")
        log.write("raw excluded", "debug")
        with self.assertRaises(runtime_errors.CheckError):
            log.discard()
        log.close()
        self.assertIn("summary retained", self.path.read_text())
        self.assertNotIn("raw excluded", self.path.read_text())

    def test_close_sync_failure_is_reported_and_descriptors_are_closed(self):
        log = self.logger()
        log.open(self.path, allowed_directory)
        descriptor, directory = log.fd, log.directory_fd
        with mock.patch.object(os, "fsync", side_effect=OSError(errno.EIO, "mock close sync failure")):
            with self.assertRaises(runtime_errors.CheckError):
                log.close()
        self.assertTrue(log.failed)
        self.assertTrue(log.closed)
        self.assertFalse(log.closed_cleanly)
        self.assertFalse(log.active)
        for fd in (descriptor, directory):
            with self.assertRaises(OSError):
                os.fstat(fd)


if __name__ == "__main__":
    unittest.main()
