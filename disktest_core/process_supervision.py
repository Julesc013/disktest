"""Owned local workers and supervised audit-file delivery."""
import datetime
import errno
import fcntl
import hashlib
import json
import math
import os
import re
import selectors
import signal
import socket
import stat
import struct
import sys
import threading
import time
from pathlib import Path

from . import constants
from . import control_state
from . import events as events_module
from . import runtime_errors
from . import text_formatting
from . import value_parsing


# Optional evidence logging. This fragment uses the program's existing stdlib
# imports, CheckError, and safe_output; no third-party package is required.

LOG_CATEGORIES = ("display", "native", "debug", "progress")


def suggested_log_name(brand, model, serial):
    """Portable identity-derived filename; its components never become paths."""
    import unicodedata

    def component(value, fallback, limit):
        original = str(value or "")
        plain = unicodedata.normalize("NFKD", original).encode("ascii", "ignore").decode("ascii")
        clean = re.sub(r"[^A-Za-z0-9_-]+", "_", plain)
        clean = re.sub(r"_+", "_", clean).strip("_-") or fallback
        if len(clean) > limit:
            clean = clean[:limit - 9].rstrip("_-") + "_" + hashlib.sha256(original.encode("utf-8", "surrogatepass")).hexdigest()[:8]
        return clean

    return "_".join((component(brand, "UNKNOWN-BRAND", 32),
                     component(model, "UNKNOWN-MODEL", 80),
                     component(serial, "UNKNOWN-SERIAL", 64))) + ".log.txt"


class EvidenceLog:
    """Opt-in, exclusive, plain-text evidence with an independent detail level.

    Before open(), a bounded in-memory prelude retains all categories. It does
    not touch a filesystem. A declined log is discarded. If the prelude exceeds
    either bound, open() refuses to claim a complete beginning for this attempt.

    The caller must validate the held parent directory against the current disk
    using directory_guard(fd, stat), both at open and after target changes.
    Guards may raise CheckError or return False. A successful guard may return
    None. The log is not a tamper-proof or crash-proof audit system.
    """
    def __init__(self, level="debug", max_buffer_bytes=4 * 1024 * 1024,
                 max_buffer_records=4096, isolated=True):
        if type(max_buffer_bytes) is not int or max_buffer_bytes <= 0:
            raise runtime_errors.CheckError("Log prelude byte limit must be a positive integer")
        if type(max_buffer_records) is not int or max_buffer_records <= 0:
            raise runtime_errors.CheckError("Log prelude record limit must be a positive integer")
        self.fd = None
        self.directory_fd = None
        self.isolated = bool(isolated)
        self.io_timeout = 30.0
        self.io_heartbeat = 5.0
        self._worker_pid = None
        self._worker_socket = None
        self._worker_child = False
        self.path = ""
        self.filename = ""
        self.failed = False
        self.failure_reason = ""
        self.closed = False
        self.closed_cleanly = False
        self.discarded = False
        self.prelude_truncated = False
        self.max_buffer_bytes = max_buffer_bytes
        self.max_buffer_records = max_buffer_records
        self.buffered_bytes = 0
        self._prelude = []
        self.bytes_written = 0
        self._file_identity = None
        self._owner = None
        self.directory_observation = {}
        self._level = "debug"
        self.events = events_module.EventStream(self.accept_event)
        self.last_written_sequence = 0
        self.last_synchronized_sequence = 0
        self.level = level

    @staticmethod
    def _io_notice(message):
        """Best-effort nonblocking stderr; never recurse through the audit log."""
        data = ("\n[Audit I/O] " + text_formatting.safe_text(message) + "\n").encode("utf-8", "backslashreplace")
        flags = None
        try:
            flags = fcntl.fcntl(2, fcntl.F_GETFL)
            fcntl.fcntl(2, fcntl.F_SETFL, flags | os.O_NONBLOCK)
            os.write(2, data[:2048])
        except (OSError, ValueError):
            pass
        finally:
            if flags is not None:
                try:
                    fcntl.fcntl(2, fcntl.F_SETFL, flags)
                except OSError:
                    pass

    def _start_worker(self):
        """One private local writer; no shell, network, pickle or extra files."""
        if not self.isolated or self._worker_child or self._worker_pid is not None:
            return
        if threading.active_count() != 1:
            raise runtime_errors.CheckError('The audit writer requires the single-threaded control process')
        old_handlers = {sig: signal.getsignal(sig) for sig in (signal.SIGINT, signal.SIGTERM, signal.SIGHUP)}
        pending = [None]
        def requested(signum, _frame):
            if pending[0] not in (signal.SIGTERM, signal.SIGHUP):
                pending[0] = signum
        # Cover the fork-to-tracked-PID window too: a termination request may
        # never leave an unowned writer silently waiting on its command socket.
        signal.signal(signal.SIGINT, requested)
        try:
            for sig in (signal.SIGTERM, signal.SIGHUP):
                signal.signal(sig, requested)
            self._spawn_worker()
            if pending[0] is not None:
                if pending[0] == signal.SIGINT and sys.stdin.isatty():
                    control_state.CONTROL_MAILBOX.request_pause()
                else:
                    raise runtime_errors.SessionStopped(signal.Signals(pending[0]).name + ' requested an orderly stop while starting the audit writer')
        except BaseException:
            self.failed = True
            self.failure_reason = 'Evidence log initialization did not establish a ready writer'
            self._stop_worker()
            raise
        finally:
            for sig, handler in old_handlers.items():
                signal.signal(sig, handler)

    def _spawn_worker(self):
        parent, child = socket.socketpair()
        try:
            pid = os.fork()
        except BaseException:
            parent.close()
            child.close()
            raise
        if pid == 0:
            parent.close()
            self._worker_child = True
            try:
                os.setsid()
                for signum in (signal.SIGINT, signal.SIGTERM, signal.SIGHUP):
                    signal.signal(signum, signal.SIG_DFL)
                # The writer must not retain unrelated native output pipes or
                # test-device ownership. Its sole target is the verified log.
                keep = sorted(set((child.fileno(), self.fd, self.directory_fd)))
                previous = 0
                for fd in keep:
                    os.closerange(previous, fd)
                    previous = fd + 1
                os.closerange(previous, max(previous, int(os.sysconf("SC_OPEN_MAX"))))
                child.setblocking(True)
                def receive(count):
                    data = bytearray()
                    while len(data) < count:
                        chunk = child.recv(count - len(data))
                        if not chunk:
                            raise EOFError()
                        data.extend(chunk)
                    return bytes(data)
                while True:
                    length = struct.unpack("!I", receive(4))[0]
                    if not 0 < length <= 8 * constants.MIB:
                        break
                    request = json.loads(receive(length).decode("utf-8"))
                    operation = request.get("operation")
                    try:
                        if operation == "write":
                            self._write_bytes_direct(request["text"].encode("utf-8"))
                        elif operation == "verify":
                            self._verify_file_direct()
                        elif operation in ("sync", "directory-sync"):
                            self._verify_file_direct()
                            os.fsync(self.fd if operation == "sync" else self.directory_fd)
                        elif operation != "close":
                            raise runtime_errors.CheckError("Invalid local audit operation")
                        response = {"ok": True, "bytes_written": self.bytes_written}
                    except Exception as exc:
                        response = {"ok": False, "bytes_written": self.bytes_written,
                                    "error": text_formatting.safe_text(str(exc))[:4096]}
                    payload = json.dumps(response, ensure_ascii=True).encode("ascii")
                    child.sendall(struct.pack("!I", len(payload)) + payload)
                    if operation == "close":
                        break
            except BaseException:
                pass
            finally:
                os._exit(0)
        child.close()
        parent.setblocking(False)
        self._worker_pid, self._worker_socket = pid, parent
        # A forked PID is not proof of a ready writer. Wait for its first
        # verified acknowledgement after unrelated descriptors are closed.
        self._worker_request("verify")

    def _worker_exited(self):
        if self._worker_pid is None:
            return True
        try:
            pid, _status = os.waitpid(self._worker_pid, os.WNOHANG)
        except ChildProcessError:
            pid = self._worker_pid
        if pid:
            self._worker_pid = None
            return True
        return False

    def _stop_worker(self):
        if self._worker_socket is not None:
            self._worker_socket.close()
            self._worker_socket = None
        if self._worker_pid is None:
            return
        started = last_notice = time.monotonic()
        sent_kill = False
        try:
            os.kill(self._worker_pid, signal.SIGTERM)
        except OSError:
            pass
        while not self._worker_exited():
            now = time.monotonic()
            if not sent_kill and now - started >= 2.0:
                try:
                    os.kill(self._worker_pid, signal.SIGKILL)
                except OSError:
                    pass
                sent_kill = True
            if now - last_notice >= self.io_heartbeat:
                self._io_notice("Waiting for the audit writer to exit; a kernel-blocked write cannot be assumed cancelled. No later test step may start.")
                last_notice = now
            time.sleep(0.05)

    def _worker_request(self, operation, text=None):
        """Acknowledged bounded IPC; main thread observes time and interrupts."""
        if self._worker_socket is None:
            raise runtime_errors.CheckError("Audit worker is unavailable")
        request = {"operation": operation}
        if text is not None:
            request["text"] = text
        payload = json.dumps(request, ensure_ascii=True).encode("ascii")
        if len(payload) > 8 * constants.MIB:
            self._fail("one audit record exceeds the bounded writer message size")
        pending = [None]
        old_handlers = {sig: signal.getsignal(sig) for sig in (signal.SIGINT, signal.SIGTERM, signal.SIGHUP)}
        def requested(signum, _frame):
            if pending[0] not in (signal.SIGTERM, signal.SIGHUP):
                pending[0] = signum
        selector = selectors.DefaultSelector()
        started = last_notice = time.monotonic()
        outgoing = memoryview(struct.pack("!I", len(payload)) + payload)
        received = bytearray()
        wanted = None
        cancelled = False
        try:
            for sig in old_handlers:
                signal.signal(sig, requested)
            selector.register(self._worker_socket, selectors.EVENT_READ | selectors.EVENT_WRITE)
            while True:
                now = time.monotonic()
                if pending[0] is not None:
                    signum, pending[0] = pending[0], None
                    if signum == signal.SIGINT and sys.stdin.isatty():
                        control_state.CONTROL_MAILBOX.request_pause()
                        self._io_notice("Pause requested while saving evidence; waiting for this operation, then the pause menu.")
                    else:
                        cancelled = True
                        raise runtime_errors.CheckError(signal.Signals(signum).name + " requested an orderly stop while saving audit evidence")
                if now - started >= self.io_timeout:
                    raise runtime_errors.CheckError("audit %s exceeded %.1fs; durability/completion is unconfirmed" % (operation, self.io_timeout))
                if now - last_notice >= self.io_heartbeat:
                    self._io_notice("%s still active (%.1fs); waiting for the writer acknowledgement, no completion claimed" % (operation, now - started))
                    last_notice = now
                wait_for = min(0.2, max(0.01, self.io_heartbeat), max(0.01, self.io_timeout - (now - started)))
                for _key, ready in selector.select(wait_for):
                    if ready & selectors.EVENT_WRITE and outgoing:
                        try:
                            count = self._worker_socket.send(outgoing)
                            outgoing = outgoing[count:]
                        except BlockingIOError:
                            pass
                        if not outgoing:
                            selector.modify(self._worker_socket, selectors.EVENT_READ)
                    if ready & selectors.EVENT_READ:
                        try:
                            part = self._worker_socket.recv(65536)
                        except BlockingIOError:
                            continue
                        if not part:
                            raise runtime_errors.CheckError("audit writer exited without a completed acknowledgement")
                        received.extend(part)
                        if wanted is None and len(received) >= 4:
                            wanted = struct.unpack("!I", received[:4])[0]
                            del received[:4]
                            if not 0 < wanted <= 16384:
                                raise runtime_errors.CheckError("invalid audit acknowledgement length")
                        if wanted is not None and len(received) >= wanted:
                            if len(received) != wanted:
                                raise runtime_errors.CheckError("unexpected extra audit acknowledgement bytes")
                            response = json.loads(received.decode("ascii"))
                            count = response.get("bytes_written")
                            if type(count) is not int or count < self.bytes_written:
                                raise runtime_errors.CheckError("audit acknowledgement has invalid byte accounting")
                            self.bytes_written = count
                            if response.get("ok") is not True:
                                prefix = "cannot synchronize the new log directory entry: " if operation == "directory-sync" else ""
                                raise runtime_errors.CheckError(prefix + response.get("error", "audit worker operation failed"))
                            return
                if self._worker_exited():
                    raise runtime_errors.CheckError("audit writer stopped before its result was received")
        except BaseException as exc:
            self._stop_worker()
            if isinstance(exc, (KeyboardInterrupt, runtime_errors.Cancelled, SystemExit)):
                self.failed = True
                self.failure_reason = "Evidence log interrupted before confirmed completion"
                raise
            if cancelled:
                self.failed = True
                self.failure_reason = "Evidence log incomplete: " + str(exc)
                raise runtime_errors.SessionStopped(self.failure_reason) from exc
            self._fail(str(exc), exc)
        finally:
            selector.close()
            for sig, handler in old_handlers.items():
                signal.signal(sig, handler)

    def _verify_file(self):
        if self._worker_socket is not None and not self._worker_child:
            self._worker_request("verify")
        else:
            self._verify_file_direct()

    def _write_bytes(self, data):
        if self._worker_socket is not None and not self._worker_child:
            self._worker_request("write", data.decode("utf-8"))
        else:
            self._write_bytes_direct(data)

    @property
    def active(self):
        return self.fd is not None and not self.closed

    @property
    def buffered_records(self):
        return len(self._prelude)

    @property
    def level(self):
        return self._level

    @level.setter
    def level(self, value):
        if value not in events_module.LOG_LEVELS:
            raise runtime_errors.CheckError("Unknown log level; choose none, concise, normal, verbose or debug")
        if self.active and self._level != value:
            raise runtime_errors.CheckError("Changing a live log projection requires finalizing its segment at a settled boundary")
        self._level = value

    @staticmethod
    def _stamp():
        return datetime.datetime.now().astimezone().strftime("%Y-%m-%d %H:%M:%S %Z")

    def _accept(self, category):
        return self.level != 'none' and (category in ("display", "progress") or
            self.level in ("verbose", "debug") or category == 'native' and self.level == 'normal')

    def _fail(self, reason, cause=None):
        self.failed = True
        self.failure_reason = "Evidence log failed: " + str(reason)
        error = runtime_errors.CheckError(self.failure_reason + "; stop further workload. The existing file may contain only a partial record.")
        if cause is None:
            raise error
        raise error from cause

    def _verify_file_direct(self):
        """Detect lost/replaced/modified destinations before extending evidence."""
        if self.failed:
            raise runtime_errors.CheckError(self.failure_reason + "; logging remains blocked")
        if not self.active:
            raise runtime_errors.CheckError("Evidence log is not open")
        try:
            if os.readlink("/proc/self/fd/" + str(self.directory_fd)) != str(Path(self.path).parent):
                raise runtime_errors.CheckError("the log parent directory was moved or detached from its selected path")
            current = os.fstat(self.fd)
            entry = os.stat(self.filename, dir_fd=self.directory_fd, follow_symlinks=False)
            identity = (current.st_dev, current.st_ino)
            if not stat.S_ISREG(current.st_mode) or not stat.S_ISREG(entry.st_mode):
                raise runtime_errors.CheckError("the destination is no longer a regular file")
            if identity != self._file_identity or (entry.st_dev, entry.st_ino) != identity:
                raise runtime_errors.CheckError("the named log file was replaced or moved")
            if current.st_nlink != 1 or current.st_size != self.bytes_written:
                raise runtime_errors.CheckError("the log was unlinked, linked elsewhere or its size changed externally")
            if (current.st_uid, current.st_gid) != self._owner or stat.S_IMODE(current.st_mode) != 0o600:
                raise runtime_errors.CheckError("log ownership or private permissions changed")
        except (OSError, ValueError, runtime_errors.CheckError) as exc:
            self._fail(str(exc), exc)

    def _write_bytes_direct(self, data):
        self._verify_file()
        view = memoryview(data)
        offset = 0
        try:
            while offset < len(view):
                try:
                    count = os.write(self.fd, view[offset:])
                except InterruptedError:
                    continue
                if not isinstance(count, int) or count <= 0:
                    raise OSError(errno.EIO, "log write made no progress")
                self.bytes_written += count
                offset += count
        except (OSError, ValueError) as exc:
            self._fail(str(exc), exc)

    def write(self, text, category="display"):
        """Publish application text once, before any projection is selected."""
        if category not in LOG_CATEGORIES:
            raise runtime_errors.CheckError("Unknown evidence-log category: " + str(category))
        clean = text_formatting.safe_output(text)
        result = None
        for offset in range(0, len(clean), 65536):
            result = self.events.emit('message', {'text': clean[offset:offset + 65536]}, category)
        return result

    def accept_event(self, event):
        if self.discarded or self.level == 'none':
            return
        if self.failed:
            raise runtime_errors.CheckError(self.failure_reason + "; logging remains blocked")
        if self.closed:
            raise runtime_errors.CheckError("Evidence log was already closed; later evidence cannot be recorded")
        if self.active:
            data = events_module.render_event(event, self.level).encode('utf-8')
            if data:
                self._write_bytes(data)
                self.last_written_sequence = event.as_dict()['sequence']
            return
        data_size = len(event.json_line.encode('utf-8'))
        if self.prelude_truncated:
            return
        if self.buffered_bytes + data_size > self.max_buffer_bytes or len(self._prelude) >= self.max_buffer_records:
            self.prelude_truncated = True
            self._prelude.clear()
            self.buffered_bytes = 0
            return
        self._prelude.append(event)
        self.buffered_bytes += data_size

    def open(self, path, directory_guard, owner=None):
        """Create and initialize the requested log outside the control process.

        The same no-follow/identity/backing rules are used by the direct helper;
        only its location changes. No file descriptor or usable path is accepted
        before secure creation, initial evidence and initial fsync complete.
        """
        if not self.isolated or self._worker_child:
            return self._open_direct(path, directory_guard, owner)
        def create():
            self.isolated = False
            try:
                self.events._sinks = [self.accept_event]
                self._open_direct(path, directory_guard, owner)
                return {'path': self.path, 'filename': self.filename,
                        'file_identity': self._file_identity, 'owner': self._owner,
                        'bytes_written': self.bytes_written, 'event_sequence': self.events.sequence,
                        'last_written_sequence': self.last_written_sequence,
                        'last_synchronized_sequence': self.last_synchronized_sequence,
                        'directory_observation': self.directory_observation}, (self.fd, self.directory_fd)
            except BaseException as exc:
                exc.local_io_details = {'failed': self.failed, 'failure_reason': self.failure_reason}
                raise
        try:
            result, descriptors = supervised_io('Create evidence log', create,
                timeout=self.io_timeout, heartbeat=self.io_heartbeat, descriptor_count=2,
                notice=self._io_notice)
        except (runtime_errors.CheckError, OSError) as exc:
            details = getattr(exc, 'local_io_details', None)
            if not isinstance(details, dict) or details.get('failed'):
                self.failed = True
                self.failure_reason = ('Requested log initialization is incomplete: ' + str(exc) +
                                       '; a new partial file may remain and will not be overwritten')
            raise
        self.fd, self.directory_fd = descriptors
        self.path, self.filename = result['path'], result['filename']
        self._file_identity, self._owner = tuple(result['file_identity']), tuple(result['owner'])
        self.bytes_written = result['bytes_written']
        self.events.sequence = max(self.events.sequence, result['event_sequence'])
        self.last_written_sequence = result['last_written_sequence']
        self.last_synchronized_sequence = result['last_synchronized_sequence']
        self.directory_observation = result['directory_observation']
        self._prelude = []
        self.buffered_bytes = 0
        try:
            self._start_worker()
        except (OSError, ValueError) as exc:
            self._fail('cannot start the supervised audit writer: ' + str(exc), exc)
        return self.path

    def _open_direct(self, path, directory_guard, owner=None):
        """Create one new private file after validating its opened directory.

        Existing files, symlink components and final symlinks are never followed
        or overwritten. owner, if supplied, is a caller-verified (uid, gid) pair;
        this class does not trust SUDO_* or infer another user's identity.
        """
        if self.active or self.closed or self.discarded or self.failed:
            raise runtime_errors.CheckError("This evidence-log session cannot open another destination")
        if self.prelude_truncated:
            raise runtime_errors.CheckError("Initial evidence exceeded the bounded pre-log buffer. A complete log cannot be created for this attempt; no log file was created.")
        if not callable(directory_guard):
            raise runtime_errors.CheckError("A target-filesystem safety check is required before creating a log")
        if owner is not None and (not isinstance(owner, tuple) or len(owner) != 2 or
                                  any(type(n) is not int or not 0 <= n <= 2 ** 32 - 2 for n in owner)):
            raise runtime_errors.CheckError("Log owner must be an explicitly verified nonnegative (uid, gid) pair")
        try:
            value = os.fspath(path)
        except TypeError as exc:
            raise runtime_errors.CheckError("Log destination must be a filesystem path") from exc
        if not isinstance(value, str) or not value.strip() or any(not c.isprintable() for c in value):
            raise runtime_errors.CheckError("Log destination must be a nonempty path without control characters")
        if value.endswith(os.sep):
            raise runtime_errors.CheckError("Log destination must include a filename")
        absolute = os.path.abspath(value)
        parts = Path(absolute).parts
        if len(parts) < 2 or parts[-1] in (".", ".."):
            raise runtime_errors.CheckError("Log destination must include a filename")
        if not hasattr(os, "O_NOFOLLOW") or not hasattr(os, "O_DIRECTORY"):
            raise runtime_errors.CheckError("Safe log creation requires no-follow directory descriptors")
        directory = None
        descriptor = None
        created = False
        try:
            directory = os.open(os.sep, os.O_RDONLY | os.O_DIRECTORY | os.O_CLOEXEC)
            for component in parts[1:-1]:
                child = os.open(component, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC,
                                dir_fd=directory)
                os.close(directory)
                directory = child
            observation = directory_guard(directory, os.fstat(directory))
            if observation is False:
                raise runtime_errors.CheckError("Log directory is not confirmed separate from the tested disk")
            self.directory_observation = observation if isinstance(observation, dict) else {}
            descriptor = os.open(parts[-1], os.O_WRONLY | os.O_CREAT | os.O_EXCL |
                                 os.O_NOFOLLOW | os.O_CLOEXEC, 0o600, dir_fd=directory)
            created = True
            file_stat = os.fstat(descriptor)
            if not stat.S_ISREG(file_stat.st_mode) or file_stat.st_nlink != 1:
                raise runtime_errors.CheckError("New log destination is not a private regular file")
            os.fchmod(descriptor, 0o600)
            if owner is not None:
                os.fchown(descriptor, owner[0], owner[1])
            file_stat = os.fstat(descriptor)
            expected_owner = owner or (file_stat.st_uid, file_stat.st_gid)
            if (file_stat.st_uid, file_stat.st_gid) != expected_owner:
                raise runtime_errors.CheckError("New log ownership was not established")
        except BaseException as exc:
            if descriptor is not None:
                os.close(descriptor)
            if directory is not None:
                os.close(directory)
            if created:
                self.failed = True
                self.failure_reason = "Requested log creation failed after creating the new file: " + str(exc)
            if isinstance(exc, (KeyboardInterrupt, SystemExit, runtime_errors.Cancelled)):
                raise
            if not isinstance(exc, (OSError, ValueError, OverflowError, runtime_errors.CheckError)):
                raise
            suffix = " A new empty file may remain; it will never be overwritten automatically." if created else " No log file was created."
            raise runtime_errors.CheckError("Cannot create evidence log %s: %s.%s" % (text_formatting.safe_output(absolute), exc, suffix)) from exc
        self.fd, self.directory_fd = descriptor, directory
        self.path, self.filename = absolute, parts[-1]
        self._file_identity = (file_stat.st_dev, file_stat.st_ino)
        self._owner = expected_owner
        try:
            self._start_worker()
        except (OSError, ValueError) as exc:
            self._fail("cannot start the supervised audit writer: " + str(exc), exc)
        prelude = self._prelude
        self._prelude = []
        self.buffered_bytes = 0
        self._write_open_content(prelude)
        self.checkpoint()
        try:
            if self._worker_socket is not None:
                self._worker_request("directory-sync")
            else:
                os.fsync(self.directory_fd)  # Persist the directory entry too.
        except (OSError, ValueError) as exc:
            self._fail("cannot synchronize the new log directory entry: " + str(exc), exc)
        return self.path

    def _write_open_content(self, prelude):
        """Replay the bounded prelude before the opening event, preserving order."""
        for event in prelude:
            self.accept_event(event)
        self.events.emit('journal.open', {'path': self.path, 'level': self.level,
            'coverage': 'complete-application-events' if self.level in ('verbose', 'debug') else 'filtered-summary',
            'representation': 'jsonl' if self.level == 'debug' else 'human-readable',
            'native_bytes': 'base64 chunks in JSONL; reversible bytes literals in verbose',
            'persistence': 'volatile' if self.directory_observation.get('volatile') else 'local-filesystem',
            'prelude': 'bounded application observations; interpreter/pre-sink failures are outside coverage',
            'prior_target_writes': 'Journal setup writes precede target admission and are not undone by reselection'})

    def _write_close_content(self):
        self.events.emit('journal.close', {'path': self.path, 'level': self.level,
            'last_written_sequence': self.last_written_sequence,
            'last_synchronized_sequence': self.last_synchronized_sequence,
            'status': 'close requested; synchronization follows this event'})

    def validate_location(self, directory_guard, *, selecting=False):
        """Revalidate for the current target, especially after Back/reselection."""
        if not self.active:
            return
        self._verify_file()
        try:
            def validate():
                return callable(directory_guard) and directory_guard(self.directory_fd, os.fstat(self.directory_fd)) is not False
            allowed = supervised_io('Verify evidence destination', validate,
                timeout=self.io_timeout, heartbeat=self.io_heartbeat,
                pass_fds=(self.directory_fd,), notice=self._io_notice) if self.isolated else validate()
            if not allowed:
                raise runtime_errors.CheckError("Log directory is not confirmed separate from the current tested disk")
        except (OSError, ValueError, runtime_errors.CheckError) as exc:
            reason = 'Log and target independence could not be established: ' + str(exc)
            if not selecting:
                self._fail(reason, exc)
            raise runtime_errors.CheckError(reason) from exc

    def checkpoint(self):
        """Synchronize evidence at stage boundaries rather than each chunk."""
        if not self.active:
            return
        try:
            if self._worker_socket is not None:
                self._worker_request("sync")
            else:
                self._verify_file_direct()
                os.fsync(self.fd)
            self.last_synchronized_sequence = self.last_written_sequence
        except (OSError, ValueError) as exc:
            self._fail(str(exc), exc)

    def discard(self):
        if self.active:
            raise runtime_errors.CheckError("An active requested evidence log cannot be silently disabled")
        self._prelude.clear()
        self.buffered_bytes = 0
        self.discarded = True

    def close(self):
        if self.closed:
            return self.closed_cleanly
        try:
            if self.active and not self.failed:
                self._write_close_content()
                self.checkpoint()
                self.closed_cleanly = True
        finally:
            self._stop_worker()
            if self.fd is not None:
                os.close(self.fd)
                self.fd = None
            if self.directory_fd is not None:
                os.close(self.directory_fd)
                self.directory_fd = None
            self._prelude.clear()
            self.buffered_bytes = 0
            self.closed = True
        return self.closed_cleanly


def owned_group_states(pgid):
    """Inspect our session/process group; zombies have no open I/O or locks.

    A stop signal being sent is not proof of suspension. /proc state is an
    observation of userspace workers, never proof that queued hardware I/O has
    quiesced. If /proc cannot establish an empty group, killpg(0) is conservative.
    """
    states = []
    seen_group = False
    try:
        entries = list(Path('/proc').iterdir())
        for entry in entries:
            if not entry.name.isdecimal():
                continue
            try:
                value = (entry / 'stat').read_text()
                fields = value[value.rfind(')') + 2:].split()
                if len(fields) >= 4 and int(fields[2]) == pgid and int(fields[3]) == pgid:
                    seen_group = True
                    # Threaded fio has one process and multiple kernel tasks.
                    # A stopped/zombie leader alone does not establish that
                    # every submitting task is stopped/exited.
                    try:
                        tasks = list((entry / 'task').iterdir())
                        for task in tasks:
                            try:
                                raw = (task / 'stat').read_text()
                                state = raw[raw.rfind(')') + 2:].split()[0]
                                if state not in ('Z', 'X'):
                                    states.append(state)
                            except (FileNotFoundError, ProcessLookupError):
                                continue
                            except (OSError, ValueError, IndexError):
                                states.append('?')
                        if not tasks and fields[0] not in ('Z', 'X'):
                            states.append('?')
                    except (FileNotFoundError, ProcessLookupError):
                        continue
                    except OSError:
                        states.append('?')
            except (OSError, ValueError, IndexError):
                continue
    except OSError:
        pass
    if not states and not seen_group:
        try:
            os.killpg(pgid, 0)
            states.append('?')
        except ProcessLookupError:
            pass
        except OSError:
            states.append('?')
    return states


def supervised_io(label, callback, timeout=30.0, heartbeat=5.0, pass_fds=(),
                  descriptor_count=0, notice=None, control=None, pause_allowed=None):
    """Run one blocking local-I/O callback in a private, reaped worker.

    Values cross a bounded JSON channel; descriptors use SCM_RIGHTS. The callback
    must not call Runner/UI or depend on changing parent memory. For descriptor
    results return (JSON value, fd tuple), with the exact declared descriptor
    count. The main process never treats a deadline/signal as actual quiescence.
    This is an internal operation boundary, not an executable plugin interface.
    An active read-only observer may supply a parent-side control notification:
    pause/stop requests reach its native worker before this helper settles.
    """
    if not callable(callback) or type(descriptor_count) is not int or not 0 <= descriptor_count <= 8:
        raise runtime_errors.CheckError('Invalid supervised local-I/O contract')
    if control is not None and not callable(control):
        raise runtime_errors.CheckError('Invalid local-I/O control notification')
    if pause_allowed is not None and type(pause_allowed) is not bool:
        raise runtime_errors.CheckError('Invalid local-I/O pause capability')
    if (not isinstance(timeout, (int, float)) or isinstance(timeout, bool) or
            not math.isfinite(timeout) or timeout <= 0 or
            not isinstance(heartbeat, (int, float)) or isinstance(heartbeat, bool) or
            not math.isfinite(heartbeat) or heartbeat <= 0):
        raise runtime_errors.CheckError('Local-I/O deadline and heartbeat must be finite positive seconds')
    if threading.active_count() != 1:
        raise runtime_errors.CheckError('Supervised local I/O requires the single-threaded control process')
    if any(type(fd) is not int or fd < 0 for fd in pass_fds):
        raise runtime_errors.CheckError('Invalid inherited local-I/O descriptor')
    kept = tuple(sorted(set(pass_fds)))
    for fd in kept:
        os.fstat(fd)
    old_handlers = {sig: signal.getsignal(sig) for sig in (signal.SIGINT, signal.SIGTERM, signal.SIGHUP)}
    pending = [None]
    def requested(signum, _frame):
        if pending[0] not in (signal.SIGTERM, signal.SIGHUP):
            pending[0] = signum
    # Installing here also rejects a non-main-thread call before any fork.
    signal.signal(signal.SIGINT, requested)
    parent = child = selector = None
    pid = None
    reaped = False
    quiescent = False
    exit_status = None
    received_fds = []
    accepted = False
    response = bytearray()
    response_length = None
    eof = False
    failure = None
    control_errors = []
    started = last_notice = time.monotonic()
    stop_at = None
    max_message = 2 * constants.MIB
    notify = notice or EvidenceLog._io_notice
    def can_pause():
        return sys.stdin.isatty() if pause_allowed is None else pause_allowed
    def announce(message):
        notify(text_formatting.safe_text(label) + ': ' + message)
    def notify_control(event):
        nonlocal failure
        if control is None:
            return
        try:
            control(event)
        except BaseException as exc:
            # A notification defect cannot abandon the observation worker.
            # Preserve any earlier stop while proceeding with its settlement.
            item = {'event': event, 'exception_type': type(exc).__name__,
                    'message': text_formatting.safe_text(str(exc))[:1024]}
            if item not in control_errors and len(control_errors) < 8:
                control_errors.append(item)
            if failure is None:
                failure = runtime_errors.SupervisionError('Local observation control notification failed',
                                           {'observer_control_errors': list(control_errors)})
            else:
                failure.stop_details = dict(getattr(failure, 'stop_details', {}),
                                            observer_control_errors=list(control_errors))
    def request_stop():
        nonlocal stop_at
        if stop_at is None:
            stop_at = time.monotonic()
            notify_control('stop')
            try:
                os.kill(pid, signal.SIGTERM)
            except ProcessLookupError:
                pass
            try:
                os.killpg(pid, signal.SIGTERM)
                os.killpg(pid, signal.SIGCONT)
            except ProcessLookupError:
                pass
    def poll_exit():
        nonlocal reaped, quiescent, exit_status
        if not reaped:
            try:
                observed, status = os.waitpid(pid, os.WNOHANG)
                reaped = bool(observed)
                if observed:
                    exit_status = status
            except ChildProcessError:
                reaped = True
        quiescent = reaped and not owned_group_states(pid)
        return quiescent
    try:
        for sig in (signal.SIGTERM, signal.SIGHUP):
            signal.signal(sig, requested)
        if pending[0] is not None and (pending[0] != signal.SIGINT or not can_pause()):
            raise runtime_errors.SessionStopped(signal.Signals(pending[0]).name + ' requested an orderly stop before local-I/O launch')
        parent, child = socket.socketpair()
        pid = os.fork()
        if pid == 0:
            parent.close()
            try:
                os.setsid()
                for sig in old_handlers:
                    signal.signal(sig, signal.SIG_DFL)
                keep = sorted(set(kept + (child.fileno(),)))
                previous = 0
                for fd in keep:
                    os.closerange(previous, fd)
                    previous = fd + 1
                os.closerange(previous, max(previous, int(os.sysconf('SC_OPEN_MAX'))))
                fds = ()
                try:
                    value = callback()
                    if descriptor_count:
                        value, fds = value
                        if not isinstance(fds, (tuple, list)) or len(fds) != descriptor_count:
                            raise runtime_errors.CheckError('Wrong local-I/O descriptor count')
                        if any(type(fd) is not int or fd < 0 for fd in fds):
                            raise runtime_errors.CheckError('Invalid local-I/O result descriptor')
                        for fd in fds:
                            os.fstat(fd)
                    result = {'ok': True, 'value': value}
                    payload = json.dumps(result, ensure_ascii=True, allow_nan=False).encode('ascii')
                    if len(payload) > max_message:
                        raise runtime_errors.CheckError('Local-I/O result exceeded bounded message size')
                except BaseException as exc:
                    fds = ()
                    result = {'ok': False, 'error': text_formatting.safe_text(str(exc))[:4096],
                              'kind': type(exc).__name__, 'errno': getattr(exc, 'errno', None),
                              'details': getattr(exc, 'local_io_details', None),
                              'category': 'guard' if isinstance(exc, runtime_errors.CheckError) else
                                          'os-error' if isinstance(exc, OSError) else 'internal',
                              'stop_kind': getattr(exc, 'stop_kind', ''),
                              'stop_details': getattr(exc, 'stop_details', {})}
                    payload = json.dumps(result, ensure_ascii=True, allow_nan=False).encode('ascii')
                packet = struct.pack('!I', len(payload)) + payload
                ancillary = [(socket.SOL_SOCKET, socket.SCM_RIGHTS,
                              struct.pack('%di' % len(fds), *fds))] if fds else []
                count = child.sendmsg([packet], ancillary)
                if count < len(packet):
                    child.sendall(packet[count:])
            except BaseException:
                pass
            finally:
                os._exit(0)
        child.close()
        child = None
        parent.setblocking(False)
        selector = selectors.DefaultSelector()
        selector.register(parent, selectors.EVENT_READ)
        while True:
            now = time.monotonic()
            if pending[0] is not None:
                signum, pending[0] = pending[0], None
                if signum == signal.SIGINT and can_pause() and failure is None:
                    control_state.CONTROL_MAILBOX.request_pause()
                    notify_control('pause')
                    announce('pause requested; this local operation must reach its boundary first')
                else:
                    if not isinstance(failure, runtime_errors.SessionStopped):
                        previous_failure = '; earlier condition: ' + str(failure) if failure is not None else ''
                        failure = runtime_errors.SessionStopped(signal.Signals(signum).name +
                            ' requested an orderly stop during ' + text_formatting.safe_text(label) + previous_failure)
                    request_stop()
            if failure is None and now - started >= timeout:
                failure = runtime_errors.CheckError('%s exceeded %.1fs; no result/completion is credited' % (text_formatting.safe_text(label), timeout))
                request_stop()
            if failure is not None and stop_at is None:
                request_stop()
            if stop_at is not None:
                notify_control('settling')
            if stop_at is not None and now - stop_at >= 2:
                try:
                    os.killpg(pid, signal.SIGKILL)
                except ProcessLookupError:
                    pass
            if now - last_notice >= heartbeat:
                announce(('stop pending; ownership retained until actual worker exit' if failure else
                          'still active; result and completion remain unconfirmed') + ' (%.1fs)' % (now - started))
                last_notice = now
            for _key, _event in selector.select(min(0.1, heartbeat)):
                try:
                    data, ancillary, flags, _address = parent.recvmsg(65536, socket.CMSG_SPACE(8 * struct.calcsize('i')),
                                                                    getattr(socket, 'MSG_CMSG_CLOEXEC', 0))
                except BlockingIOError:
                    continue
                for level, kind, value in ancillary:
                    if level != socket.SOL_SOCKET or kind != socket.SCM_RIGHTS or len(value) % struct.calcsize('i'):
                        failure = failure or runtime_errors.CheckError('Invalid local-I/O descriptor message')
                        continue
                    for offset in range(0, len(value), struct.calcsize('i')):
                        fd = struct.unpack('i', value[offset:offset + struct.calcsize('i')])[0]
                        os.set_inheritable(fd, False)
                        received_fds.append(fd)
                if flags & (getattr(socket, 'MSG_CTRUNC', 0) | getattr(socket, 'MSG_TRUNC', 0)):
                    failure = failure or runtime_errors.CheckError('Truncated local-I/O message')
                if len(received_fds) > descriptor_count:
                    failure = failure or runtime_errors.CheckError('Unexpected local-I/O descriptors')
                if not data:
                    eof = True
                    selector.unregister(parent)
                else:
                    response.extend(data)
                    if response_length is None and len(response) >= 4:
                        response_length = struct.unpack('!I', response[:4])[0]
                        del response[:4]
                        if not 0 < response_length <= max_message:
                            failure = failure or runtime_errors.CheckError('Invalid local-I/O response length')
                    if len(response) > max_message or (response_length is not None and len(response) > response_length):
                        failure = failure or runtime_errors.CheckError('Excess local-I/O response bytes')
                    if len(response) > max_message:
                        del response[max_message:]
                if failure is not None:
                    request_stop()
            if poll_exit() and eof:
                break
        if failure is not None:
            raise failure
        if exit_status != 0:
            raise runtime_errors.CheckError('Local-I/O worker did not exit successfully')
        if response_length is None or len(response) != response_length:
            raise runtime_errors.CheckError('Local-I/O worker exited without a complete result')
        try:
            result = value_parsing.strict_json_loads(response.decode('ascii'))
        except (ValueError, UnicodeError, RecursionError) as exc:
            raise runtime_errors.CheckError('Malformed local-I/O result') from exc
        if not isinstance(result, dict) or type(result.get('ok')) is not bool:
            raise runtime_errors.CheckError('Malformed local-I/O acknowledgement')
        if result['ok'] is not True:
            number = result.get('errno')
            message = result.get('error', 'Local-I/O failed')
            kind, stop_kind = result.get('kind'), result.get('stop_kind', '')
            details = result.get('stop_details', {})
            if (not isinstance(message, str) or not isinstance(details, dict) or
                    not isinstance(kind, str) or not isinstance(stop_kind, str)):
                raise runtime_errors.SupervisionError('Malformed local-I/O error evidence')
            known_errors = {'SessionStopped': runtime_errors.SessionStopped, 'Cancelled': runtime_errors.Cancelled,
                            'OperatorQuit': runtime_errors.OperatorQuit, 'SkipStep': runtime_errors.SkipStep,
                            'IdentityConflict': runtime_errors.IdentityConflict, 'ReviewRequired': runtime_errors.ReviewRequired}
            if kind in known_errors:
                error = known_errors[kind](message)
                error.stop_details = details
            elif stop_kind in runtime_errors.TARGET_STOP_KINDS:
                error = runtime_errors.TargetStateStop(stop_kind, message, details)
            elif result.get('category') == 'guard' and stop_kind != 'supervisor-error':
                error = runtime_errors.CheckError(message)
            elif result.get('category') == 'os-error' and type(number) is int:
                error = OSError(number, message)
            else:
                error = runtime_errors.SupervisionError(message, dict(details, exception_type=kind))
            error.local_io_details = result.get('details')
            raise error
        if len(received_fds) != descriptor_count:
            raise runtime_errors.CheckError('Local-I/O response lacks required descriptors')
        accepted = True
        return (result.get('value'), tuple(received_fds)) if descriptor_count else result.get('value')
    finally:
        if pid and not quiescent:
            # No asynchronous orphan release: even audit/UI failures retain
            # ownership until the local worker can no longer perform I/O.
            try:
                request_stop()
                waited = last = time.monotonic()
                while not poll_exit():
                    now = time.monotonic()
                    notify_control('settling')
                    if now - waited >= 2:
                        try:
                            os.killpg(pid, signal.SIGKILL)
                        except ProcessLookupError:
                            pass
                    if now - last >= heartbeat:
                        EvidenceLog._io_notice(text_formatting.safe_text(label) + ': waiting for blocked local worker to exit; ownership retained')
                        last = now
                    time.sleep(0.05)
            except OSError:
                # Failure to establish worker quiescence is never a safe release.
                while not poll_exit():
                    notify_control('settling')
                    EvidenceLog._io_notice(text_formatting.safe_text(label) + ': cannot establish local worker exit; ownership retained')
                    time.sleep(min(heartbeat, 1.0))
        if selector is not None:
            selector.close()
        for endpoint in (parent, child):
            if endpoint is not None:
                endpoint.close()
        if not accepted:
            for fd in received_fds:
                try:
                    os.close(fd)
                except OSError:
                    pass
        for sig, handler in old_handlers.items():
            signal.signal(sig, handler)
