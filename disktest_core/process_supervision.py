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


def audit_notice(message):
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



def close_unrelated_descriptors(keep):
    """Child owns exactly the explicitly retained descriptor set."""
    retained = sorted(set(keep))
    previous = 0
    for fd in retained:
        os.closerange(previous, fd)
        previous = fd + 1
    os.closerange(previous, max(previous, int(os.sysconf("SC_OPEN_MAX"))))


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
                  descriptor_count=0, notice=None, control=None, pause_allowed=None, observation=None):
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
    if observation is not None and not callable(observation):
        raise runtime_errors.CheckError('Invalid local-I/O observation receiver')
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
    notify = notice or audit_notice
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
    def describe(state):
        nonlocal failure
        if observation is not None:
            try:
                observation({"pid": pid, "state": state, "observed_monotonic": time.monotonic()})
            except BaseException as exc:
                # Observation/presentation failures cannot abandon a worker.
                if failure is None:
                    failure = runtime_errors.SupervisionError("Local-I/O actor observation failed",
                        {"exception_type": type(exc).__name__})
    def request_stop():
        nonlocal stop_at
        if stop_at is None:
            stop_at = time.monotonic()
            describe("stop requested; settlement pending")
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
        was_quiescent = quiescent
        quiescent = reaped and not owned_group_states(pid)
        if quiescent and not was_quiescent:
            describe("owned local worker exited; receipt settling")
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
                close_unrelated_descriptors(kept + (child.fileno(),))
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
        describe("owned local worker; result pending")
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
            elif kind == 'ReaderContention' and stop_kind == 'consumer-conflict':
                error = runtime_errors.ReaderContention(message, details)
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
                        audit_notice(text_formatting.safe_text(label) + ': waiting for blocked local worker to exit; ownership retained')
                        last = now
                    time.sleep(0.05)
            except OSError:
                # Failure to establish worker quiescence is never a safe release.
                while not poll_exit():
                    notify_control('settling')
                    audit_notice(text_formatting.safe_text(label) + ': cannot establish local worker exit; ownership retained')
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
