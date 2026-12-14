"""Protected, independently projected invocation journal and writer lifecycle."""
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
from . import log_backing
from . import runtime_errors
from . import status_board
from . import text_formatting
from . import transcript
from . import value_parsing


from . import process_supervision

LOG_CATEGORIES = events_module.EVENT_CATEGORIES


# Private writer socket only. The outer four-byte length and acknowledgement
# remain unchanged. The operation byte avoids nesting already serialized
# UTF-8 evidence in another JSON string (and then decoding/re-encoding it).
_WRITER_LIMIT = 8 * constants.MIB
_WRITER_CODES = {"write": b"W", "write-sync": b"P", "verify": b"V",
                 "verify-simulated": b"M", "sync": b"S", "directory-sync": b"D", "close": b"C"}
_WRITER_OPERATIONS = {code: operation for operation, code in _WRITER_CODES.items()}

# An acknowledged success has exactly one status byte and an unsigned
# cumulative byte count. Error text is bounded separately; there is no JSON
# roundtrip on the ordinary reply path. This is private same-process-family IPC.
_ACK_LIMIT = 16384
_ACK_HEADER = struct.Struct("!BQ")


def _writer_ack(ok, count, error=""):
    if ok:
        return _ACK_HEADER.pack(1, count)
    text = text_formatting.safe_text(error)[:4096].encode("utf-8")
    # Bound bytes and retain only complete UTF-8 characters at the tail.
    text = text[:_ACK_LIMIT - _ACK_HEADER.size].decode("utf-8", "ignore").encode("utf-8")
    return _ACK_HEADER.pack(0, count) + text


def _writer_ack_decode(data):
    if not _ACK_HEADER.size <= len(data) <= _ACK_LIMIT:
        raise runtime_errors.CheckError("invalid audit acknowledgement length")
    flag, count = _ACK_HEADER.unpack_from(data)
    if flag not in (0, 1) or flag and len(data) != _ACK_HEADER.size:
        raise runtime_errors.CheckError("invalid audit acknowledgement status")
    try:
        error = bytes(data[_ACK_HEADER.size:]).decode("utf-8") if not flag else ""
    except UnicodeError as exc:
        raise runtime_errors.CheckError("invalid audit acknowledgement error encoding") from exc
    return bool(flag), count, error


def _writer_payload(operation, data=None):
    if operation not in _WRITER_CODES:
        raise ValueError("Invalid local audit operation")
    if operation in ("write", "write-sync"):
        if not isinstance(data, bytes):
            raise ValueError("Audit writer requires byte-exact UTF-8 evidence")
        if len(data) >= _WRITER_LIMIT:
            raise ValueError("one audit record exceeds the bounded writer message size")
        data.decode("utf-8")  # Preserve the existing encoding validation.
    elif data is not None:
        raise ValueError("Unexpected data for local audit control operation")
    else:
        data = b""
    return _WRITER_CODES[operation] + data


def _writer_decode(payload):
    if not isinstance(payload, bytes) or not 0 < len(payload) <= _WRITER_LIMIT:
        raise ValueError("Invalid audit writer message length")
    operation = _WRITER_OPERATIONS.get(payload[:1])
    data = payload[1:]
    if operation is None or operation not in ("write", "write-sync") and data:
        raise ValueError("Invalid local audit operation")
    if operation in ("write", "write-sync"):
        data.decode("utf-8")
    return operation, data


def suggested_log_name(brand, model, serial, level=None, *, order_ref=None):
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

    parts = [component(brand, "UNKNOWN-BRAND", 32), component(model, "UNKNOWN-MODEL", 80),
             component(serial, "UNKNOWN-SERIAL", 64)]
    if order_ref is not None:
        order = str(order_ref).strip()
        if re.fullmatch(r'qo[0-9]{6}', order, re.I):
            order = order.upper()
        parts.insert(0, component(order, "NO-ORDER", 32))
    return "_".join(parts) + (".jsonl" if level == "debug" else ".log.txt")


class _WriterSignals:
    """Hold parent signals across writer startup or a single socket exchange.

    The writer may reply in the same poll that delivered an interrupt. Restore
    the outer handlers before draining the last request so there is no gap
    between the two owners. A stop cannot be cleared by a later pause.
    """
    def __init__(self, operation):
        self.operation = operation
        self.pause = False
        self.stop = None
        self.previous = {}

    def _request(self, signum, _frame):
        if signum == signal.SIGINT:
            self.pause = True
        elif self.stop is None:
            self.stop = signum

    def __enter__(self):
        try:
            for sig in (signal.SIGINT, signal.SIGTERM, signal.SIGHUP):
                self.previous[sig] = signal.getsignal(sig)
                signal.signal(sig, self._request)
        except BaseException:
            self._restore()
            raise
        return self

    def _restore(self):
        for sig, handler in self.previous.items():
            signal.signal(sig, handler)

    def deliver(self):
        mailbox = control_state.CONTROL_MAILBOX
        if self.stop is None and self.pause:
            self.pause = False
            if sys.stdin.isatty() and mailbox.pause_allowed is not False:
                mailbox.request_pause()
                return True
            self.stop = signal.SIGINT
        if self.stop is not None:
            reason = signal.Signals(self.stop).name + " requested an orderly stop while " + self.operation
            mailbox.request_stop(reason, self.stop)
            raise runtime_errors.SessionStopped(reason)
        return False

    def __exit__(self, kind, error, traceback):
        self._restore()
        if self.pause or self.stop is not None:
            try:
                self.deliver()
            except runtime_errors.SessionStopped:
                # Preserve an existing evidence failure. The stop remains in
                # the invocation mailbox even when another error takes priority.
                if error is None:
                    raise


class EvidenceLog:
    """Exclusive invocation evidence with independent summary and complete levels.

    Before open(), a bounded in-memory prelude retains all categories. It does
    not touch a filesystem. A declined log is discarded. If the prelude exceeds
    either bound, open() refuses to claim a complete beginning for this attempt.

    The caller must validate the held parent directory against the current disk
    using directory_guard(fd, stat), both at open and after target changes.
    Guards may raise CheckError or return False. A successful guard may return
    None. The log is not a tamper-proof or crash-proof audit system.
    """
    def __init__(self, level="debug", max_buffer_bytes=4 * 1024 * 1024,
                 max_buffer_records=4096, isolated=True, *, history='append', role='operator'):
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
        self.content_digest = hashlib.sha256()
        self._file_identity = None
        self._owner = None
        self.directory_observation = {}
        if role not in ('operator', 'internal-debug'):
            raise runtime_errors.CheckError('Unknown journal role')
        self.role = role
        self._history = 'append'
        self._progress_retention = transcript.ProgressRetention()
        self._level = "debug"
        self.events = events_module.EventStream(self.accept_event)
        self.last_written_sequence = 0
        self.last_synchronized_sequence = 0
        self.first_written_sequence = None
        self.segment_start_sequence = None
        self.pending_io = None
        self.status_observer = None
        self.level = level
        self.history = history

    def _io_notice(self, message):
        # The writer is itself an event sink. Reporting its wait through that
        # sink would recurse or block on the same outstanding acknowledgement.
        process_supervision.audit_notice(message)
        if callable(self.status_observer):
            try:
                for label, value in status_board.additional_lines(self.status_observer()):
                    process_supervision.audit_notice(label + ': ' + value)
            except Exception:
                process_supervision.audit_notice('Additional actor status unavailable; writer settlement is still required')

    def _start_worker(self):
        """One private local writer; no shell, network, pickle or extra files."""
        if not self.isolated or self._worker_child or self._worker_pid is not None:
            return
        if threading.active_count() != 1:
            raise runtime_errors.CheckError('The audit writer requires the single-threaded control process')
        try:
            # Include the fork-to-tracked-PID window in the same handoff.
            with _WriterSignals("starting the audit writer"):
                self._spawn_worker()
        except BaseException:
            self.failed = True
            self.failure_reason = 'Evidence log initialization did not establish a ready writer'
            self._stop_worker()
            raise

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
                process_supervision.close_unrelated_descriptors((child.fileno(), self.fd, self.directory_fd))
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
                    if not 0 < length <= _WRITER_LIMIT:
                        break
                    operation, data = _writer_decode(receive(length))
                    try:
                        if operation in ("write", "write-sync"):
                            self._write_bytes_direct(data)
                            if operation == "write-sync":
                                # Both actual operations and their checks are
                                # required before one acknowledged durability
                                # result. A failed sync retains only the byte
                                # count; the controller may not credit it.
                                self._verify_file_direct()
                                os.fsync(self.fd)
                        elif operation == "verify":
                            self._verify_file_direct()
                        elif operation == "verify-simulated":
                            self._verify_simulated_location_direct()
                        elif operation in ("sync", "directory-sync"):
                            self._verify_file_direct()
                            os.fsync(self.fd if operation == "sync" else self.directory_fd)
                        elif operation != "close":
                            raise runtime_errors.CheckError("Invalid local audit operation")
                        payload = _writer_ack(True, self.bytes_written)
                    except Exception as exc:
                        payload = _writer_ack(False, self.bytes_written, str(exc))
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
        # A normal writer often exits within one scheduler turn. Start with
        # a short bounded poll rather than imposing 50ms on every clean close;
        # back off to the same old interval for a genuinely blocked process.
        # Only waitpid establishes settlement, never a timeout or signal.
        delay = 0.002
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
            time.sleep(delay)
            delay = min(0.05, delay * 2)

    def _worker_request(self, operation, data=None):
        """Acknowledged bounded IPC; main thread observes time and interrupts."""
        if self._worker_socket is None:
            raise runtime_errors.CheckError("Audit worker is unavailable")
        try:
            payload = _writer_payload(operation, data)
        except (ValueError, TypeError) as exc:
            self._fail(str(exc), exc)
        before = self.bytes_written
        expected = before + (len(data) if operation in ("write", "write-sync") else 0)
        started = time.monotonic()
        self.pending_io = {'operation': operation, 'state': 'awaiting writer acknowledgement',
                           'started_monotonic': started}
        try:
            with _WriterSignals("saving audit evidence") as controls:
                self._exchange_writer(operation, payload, before, expected, started, controls)
        except BaseException as exc:
            self.pending_io['state'] = 'stop requested; writer settlement pending'
            self._stop_worker()
            if isinstance(exc, runtime_errors.SessionStopped):
                self.failed = True
                self.failure_reason = "Evidence log incomplete: " + str(exc)
                raise
            if isinstance(exc, (KeyboardInterrupt, runtime_errors.Cancelled, SystemExit)):
                self.failed = True
                self.failure_reason = "Evidence log interrupted before confirmed completion"
                raise
            self._fail(str(exc), exc)
        finally:
            self.pending_io = None

    def _exchange_writer(self, operation, payload, before, expected, started, controls):
        last_notice = started
        outgoing = memoryview(struct.pack("!I", len(payload)) + payload)
        received = bytearray()
        wanted = None
        first_send = True
        selector = None
        try:
            # Only a single private connected socket participates. poll
            # preserves readiness/error semantics without allocating an
            # epoll file descriptor and registration syscalls per frame.
            selector = selectors.PollSelector()
            while True:
                now = time.monotonic()
                if (controls.pause or controls.stop is not None) and controls.deliver():
                    self._io_notice("Pause requested while saving evidence; waiting for this operation, then the pause menu.")
                if now - started >= self.io_timeout:
                    raise runtime_errors.CheckError("audit %s exceeded %.1fs; durability/completion is unconfirmed" % (operation, self.io_timeout))
                if now - last_notice >= self.io_heartbeat:
                    self._io_notice("%s still active (%.1fs); waiting for the writer acknowledgement, no completion claimed" % (operation, now - started))
                    last_notice = now
                if first_send:
                    first_send = False
                    # The private socket is nonblocking and an earlier request
                    # cannot still be outstanding. Try the already bounded
                    # frame once after the usual control/deadline checks. If
                    # all bytes fit, wait only for the actual verified reply;
                    # otherwise retain ordinary readiness-driven partial sends.
                    # This removes an unnecessary poll/interest change, not a
                    # verification, durability operation or acknowledgement.
                    try:
                        count = self._worker_socket.send(outgoing)
                        outgoing = outgoing[count:]
                    except BlockingIOError:
                        pass
                    selector.register(self._worker_socket,
                                      selectors.EVENT_READ | (selectors.EVENT_WRITE if outgoing else 0))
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
                            if not _ACK_HEADER.size <= wanted <= _ACK_LIMIT:
                                raise runtime_errors.CheckError("invalid audit acknowledgement length")
                        if wanted is not None and len(received) >= wanted:
                            if len(received) != wanted:
                                raise runtime_errors.CheckError("unexpected extra audit acknowledgement bytes")
                            ok, count, error = _writer_ack_decode(received)
                            # Success must account for exactly this operation.
                            # An error may report a partial attempted append,
                            # never a decreasing or out-of-request byte count.
                            if not before <= count <= expected or ok and count != expected:
                                raise runtime_errors.CheckError("audit acknowledgement has invalid byte accounting")
                            self.bytes_written = count
                            if not ok:
                                prefix = "cannot synchronize the new log directory entry: " if operation == "directory-sync" else ""
                                raise runtime_errors.CheckError(prefix + (error or "audit worker operation failed"))
                            return
                if self._worker_exited():
                    raise runtime_errors.CheckError("audit writer stopped before its result was received")
        finally:
            if selector is not None:
                selector.close()

    def _verify_file(self):
        if self._worker_socket is not None and not self._worker_child:
            self._worker_request("verify")
        else:
            self._verify_file_direct()

    def _write_bytes(self, data):
        if self._worker_socket is not None and not self._worker_child:
            self._worker_request("write", data)
        else:
            self._write_bytes_direct(data)
        self.content_digest.update(data)

    def _write_bytes_and_sync(self, data):
        """One acknowledged append and durability boundary, on the held file.

        The isolated writer verifies, writes, verifies again and performs the
        same fsync as checkpoint. A failed write/sync or interrupted
        acknowledgement leaves completion unconfirmed and blocks further I/O.
        Direct fixtures retain precisely the same verified operation sequence.
        """
        try:
            if self._worker_socket is not None and not self._worker_child:
                self._worker_request("write-sync", data)
            else:
                self._write_bytes_direct(data)
                self._verify_file_direct()
                os.fsync(self.fd)
            self.content_digest.update(data)
            self.last_synchronized_sequence = self.last_written_sequence
        except (OSError, ValueError) as exc:
            self._fail(str(exc), exc)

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
        if self.role == 'internal-debug' and value != 'debug':
            raise runtime_errors.CheckError('The internal Debug journal cannot be downgraded')
        if self.active and self._level != value:
            raise runtime_errors.CheckError("Changing a live log projection requires finalizing its segment at a settled boundary")
        self._level = value

    @property
    def history(self):
        return self._history

    @history.setter
    def history(self, value):
        if value not in events_module.LOG_HISTORY_MODES or self.role == 'internal-debug' and value != 'append':
            raise runtime_errors.CheckError('Invalid journal history mode')
        if self.active and self._history != value:
            raise runtime_errors.CheckError('Changing live journal history requires a new settled segment')
        self._history = value

    @staticmethod
    def _stamp():
        return datetime.datetime.now().astimezone().strftime("%Y-%m-%d %H:%M:%S %Z")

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
            if not fcntl.fcntl(self.fd, fcntl.F_GETFL) & os.O_APPEND:
                raise runtime_errors.CheckError("the journal descriptor is no longer append-only")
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
            records = events_module.retained_records(event, self.level, self._progress_retention, self.history)
            if records:
                for body, _style in records:
                    if body:
                        self._write_bytes(body.encode('utf-8'))
                self.last_written_sequence = event.sequence
                if self.first_written_sequence is None:
                    self.first_written_sequence = self.last_written_sequence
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

        The isolated helper creates and verifies the private file and returns
        held descriptors. Only the application parent sequences events, replays
        the prelude to the file, and confirms initial evidence and directory sync.
        No successful return is possible before these stages complete.
        """
        if not self.isolated or self._worker_child:
            return self._open_direct(path, directory_guard, owner)
        def create():
            self.isolated = False
            try:
                self._open_direct(path, directory_guard, owner, initialize=False)
                return {'path': self.path, 'filename': self.filename,
                        'file_identity': self._file_identity, 'owner': self._owner,
                        'bytes_written': self.bytes_written,
                        'directory_observation': self.directory_observation}, (self.fd, self.directory_fd)
            except BaseException as exc:
                exc.local_io_details = {'failed': self.failed, 'failure_reason': self.failure_reason}
                raise
        try:
            result, descriptors = process_supervision.supervised_io('Create evidence log', create,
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
        self.directory_observation = result['directory_observation']
        try:
            self._start_worker()
            self._initialize_open_content()
        except BaseException as exc:
            # A file already exists. Do not advertise a successful open or
            # allow work following an incomplete parent-side delivery.
            if not self.failed:
                self.failed = True
                self.failure_reason = 'Evidence log initialization is incomplete: ' + str(exc)
            self.close()  # Failed initialization: settle writer and release both held descriptors.
            raise
        return self.path

    def _open_direct(self, path, directory_guard, owner=None, *, initialize=True):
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
            # Exclusive creation is still required. O_APPEND additionally
            # makes every write append even if an owned descriptor's offset
            # changes; a live file is never used as a terminal canvas.
            descriptor = os.open(parts[-1], os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_APPEND |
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
        if initialize:
            try:
                self._start_worker()
                self._initialize_open_content()
            except BaseException as exc:
                if not self.failed:
                    self.failed = True
                    self.failure_reason = 'Evidence log initialization is incomplete: ' + str(exc)
                self.close()
                raise
        return self.path

    def _initialize_open_content(self):
        """Deliver parent-owned records and persist the newly created entry."""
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

    def _write_open_content(self, prelude):
        """Replay the bounded prelude before the opening event, preserving order."""
        self.segment_start_sequence = prelude[0].sequence if prelude else self.events.sequence + 1
        for event in prelude:
            self.accept_event(event)
        self.events.emit('journal.open', {'path': self.path, 'level': self.level, 'role': self.role, 'history': self.history,
            'coverage': ('complete-application-events' if self.level == 'debug' else 'human-native-activity' if self.level == 'verbose' else 'filtered-summary'),
            'representation': 'jsonl' if self.level == 'debug' else 'human-readable',
            'segment_start_sequence': self.segment_start_sequence,
            'first_retained_sequence': self.first_written_sequence or self.events.sequence + 1,
            'scope': 'this recorded segment only; earlier omitted events are unavailable',
            'native_bytes': 'byte-exact base64 chunks in Debug; human-readable native results in Verbose/Normal',
            'persistence': 'volatile' if self.directory_observation.get('volatile') else 'local-filesystem',
            'prelude': 'bounded application observations; interpreter/pre-sink failures are outside coverage',
            'prior_target_writes': 'Journal setup writes precede target admission and are not undone by reselection'})

    def _write_close_content(self):
        self.events.emit('journal.close', {'path': self.path, 'level': self.level, 'role': self.role, 'history': self.history,
            'segment_start_sequence': self.segment_start_sequence,
            'first_retained_sequence': self.first_written_sequence,
            'last_written_sequence': self.last_written_sequence,
            'last_synchronized_sequence': self.last_synchronized_sequence,
            'status': 'close requested; synchronization follows this event'})

    def _verify_simulated_location_direct(self):
        self._verify_file_direct()
        fd = self.directory_fd
        if log_backing.log_directory_guard(fd, os.fstat(fd), None, simulated=True) is False:
            raise runtime_errors.CheckError("Simulation evidence directory could not be verified")

    def verify_simulated_location(self):
        """Recheck both held descriptors in the supervised writer.

        A simulated drive has no live topology to pass to a new process.
        The verification still precedes a separate acknowledged checkpoint.
        """
        if not self.isolated:
            self.validate_location(lambda fd, info: log_backing.log_directory_guard(fd, info, None, simulated=True))
            return
        if self._worker_socket is None:
            self._fail("Missing isolated journal writer")
        self._worker_request("verify-simulated")

    def validate_location(self, directory_guard, *, selecting=False):
        """Revalidate the held file and directory for the current target."""
        if not self.active:
            return
        self._verify_file()
        self._validate_directory_guard(directory_guard, selecting=selecting)

    def _validate_directory_guard(self, directory_guard, *, selecting=False):
        """Check current directory backing independently of the file check.

        Ordinary callers use validate_location. A job's immediately following
        durable append has its own fresh file verification before write and
        before fsync; it calls this checked directory half first instead.
        """
        if not self.active:
            raise runtime_errors.CheckError("Evidence log is not open")
        try:
            def validate():
                return callable(directory_guard) and directory_guard(self.directory_fd, os.fstat(self.directory_fd)) is not False
            allowed = process_supervision.supervised_io('Verify evidence destination', validate,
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
        if self.role == 'internal-debug':
            raise runtime_errors.CheckError('The internal Debug journal cannot be discarded')
        if self.active:
            raise runtime_errors.CheckError("An active requested evidence log cannot be silently disabled")
        self._prelude.clear()
        self.buffered_bytes = 0
        self.discarded = True

    def close(self):
        if self.closed:
            return self.closed_cleanly
        failure = None
        try:
            if self.active and not self.failed:
                try:
                    self._write_close_content()
                except BaseException as exc:
                    failure = exc
                # An unrelated sink may have rejected the close event after
                # this journal accepted it. Still settle our own writer and
                # synchronize the retained prefix; propagate the global error.
                if not self.failed:
                    try:
                        self.checkpoint()
                        self.closed_cleanly = True
                    except BaseException as exc:
                        if failure is None:
                            failure = exc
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
        if failure is not None:
            raise failure
        return self.closed_cleanly
