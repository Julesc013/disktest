"""Operator-owned settings, diagnostics and text files for a held order.

Start before acquisition. Only the ordinary child interprets filesystem paths.
The owner receives presentation choices, bounded JSON acknowledgements and
read-only directory references for off-target checks. No file writes, commands,
device selections or approvals are accepted from the child.
"""
from array import array
from contextlib import ExitStack, contextmanager
from dataclasses import asdict, fields, replace
import fcntl
import json
import os
from pathlib import Path
import select
import signal
import socket
import stat
import time

from . import diagnostics, preferences
from .evidence import observer
from .locations import open_output
from .policy import _unique
from .operator_io import activity_file

_ROLES = ("log","report")
_REPLY = 128 << 10  # Control messages only. Events and output use a streaming pipe.
_INT = array("i").itemsize
_TIMEOUT = 5.0  # Total seconds allowed for a request and its acknowledgement.


class OutputUnavailable(OSError):
    """An acknowledged file error. Other operator streams remain usable."""


def _remaining(deadline):
    left = deadline - time.monotonic()
    if left <= 0:
        raise TimeoutError("operator response deadline exceeded")
    return left


def _reap(pid):
    # This child was forked before acquisition. It owns no device or
    # settlement descriptors. Close both channels before waiting for it.
    for attempt in range(2):
        deadline = time.monotonic()+min(_TIMEOUT,1.0)
        while True:
            try:
                if os.waitpid(pid,os.WNOHANG)[0]:
                    return
            except ChildProcessError:
                return
            if time.monotonic() >= deadline:
                break
            time.sleep(0.01)
        if not attempt:
            try:
                os.kill(pid,signal.SIGKILL)
            except ProcessLookupError:
                return
    diagnostics._warning("operator file process has not exited")



def _json(value):
    return json.dumps(value,ensure_ascii=True,separators=(",",":"),allow_nan=False).encode("ascii")


def _reply(channel, value, fd=None):
    rights = [] if fd is None else [(socket.SOL_SOCKET,socket.SCM_RIGHTS,array("i",[fd]))]
    body = _json(value)
    if channel.sendmsg([body],rights) != len(body):
        raise OSError("partial operator acknowledgement")


def _receive(channel, *, folder=False):
    try:
        data,ancillary,flags,_ = channel.recvmsg(_REPLY,socket.CMSG_SPACE(_INT),socket.MSG_CMSG_CLOEXEC)
    except socket.timeout as exc:
        raise TimeoutError("operator acknowledgement timed out") from exc
    with ExitStack() as close:
        pins = []
        for level,kind,raw in ancillary:
            if level == socket.SOL_SOCKET and kind == socket.SCM_RIGHTS:
                for fd in array("i",raw):
                    close.callback(os.close,fd)
                    pins.append(fd)
        if not data or flags & (socket.MSG_TRUNC|socket.MSG_CTRUNC):
            raise OSError("operator channel unavailable")
        message = json.loads(data,object_pairs_hook=_unique)
        if message is False:
            raise OutputUnavailable("operator file unavailable or changed")
        if len(pins) != int(folder) or len(ancillary) != len(pins):
            raise PermissionError("unexpected operator descriptor")
        if folder:
            fd, = pins
            flags = fcntl.fcntl(fd,fcntl.F_GETFL)
            if (not stat.S_ISDIR(os.fstat(fd).st_mode) or os.get_inheritable(fd)
                    or flags & (os.O_PATH|os.O_ACCMODE) != os.O_RDONLY):
                raise PermissionError("invalid operator directory")
            close.pop_all()
            return message,fd
        return message


def _serve(requests, channel, identity):
    """The only process on this route allowed to read saved preferences."""
    from .bootstrap import _restore_operator
    # The foreground owner handles terminal loss and settles the order.
    # A terminated owner closes the request pipe even after SIGKILL.
    for sig in (signal.SIGINT, signal.SIGHUP, signal.SIGTERM):
        signal.signal(sig,signal.SIG_IGN)
    _restore_operator()
    if (os.geteuid() == 0 or os.getresuid() != (os.geteuid(),)*3
            or os.getresgid() != (os.getegid(),)*3):
        raise PermissionError("need the ordinary invoking account")
    prefs = preferences.current()
    prefs = replace(prefs,state_directory=None,**{
        role+"_directory":str(prefs.directory(role)) for role in (*_ROLES,"debug")})
    trace = diagnostics.Trace()
    trace.identity = identity
    with diagnostics.recording(prefs,"workshop",_trace=trace) as trace, ExitStack() as stack:
        if trace.failed or trace.directory_fd is None:
            raise OSError("cannot confirm private diagnostic directory")
        _reply(channel,asdict(prefs),trace.directory_fd)
        pins,files = {},{}
        for row in requests:
            action,*args = json.loads(row)
            if action == "finish":
                trace.code,lost = args
                trace.lost = max(trace.lost,lost)
                break
            if action == "event":
                key,values = args
                trace.event(key,**values)
                _reply(channel,False if trace.failed else trace.number)
                continue
            role,*args = args
            if role not in _ROLES:
                raise ValueError("unknown operator stream")
            folder = prefs.directory(role)
            try:
                if action == "pin":
                    fd = open_output(folder,create=True)
                    stack.callback(os.close,fd)
                    if role in pins and not os.path.samestat(os.fstat(fd),os.fstat(pins[role])):
                        raise PermissionError("changed operator directory")
                    pins[role] = fd
                    _reply(channel,None,fd)
                elif action == "create":
                    if role in files:
                        raise ValueError("duplicate operator stream")
                    scope = stack.enter_context(ExitStack())
                    path,stream = scope.enter_context(activity_file(folder,*args,report=role=="report",
                                                                      directory_fd=pins[role]))
                    files[role] = scope,stream
                    _reply(channel,str(path))
                elif action == "write":
                    text, = args
                    _,stream = files[role]
                    count = stream.write(text)
                    stream.flush()
                    _reply(channel,count)
                elif action == "confirm":
                    scope,_ = files.pop(role)
                    scope.close()
                    _reply(channel,True)
                else:
                    raise ValueError("unknown file operation")
            except (OSError,ValueError):
                _reply(channel,False)
        else:
            trace.event("owner-disconnected")
            return
    _reply(channel,False if trace.failed or trace.path is None else str(trace.path))


class _Stream:
    def __init__(self, files, role):
        self.files, self.role = files, role

    def write(self, value):
        count = self.files.request("write",self.role,value)
        if type(count) is not int or count != len(value):
            raise OSError("incomplete operator write")
        return count

    def flush(self):
        pass  # The child flushes before each acknowledgement.


class _Files:
    def __init__(self, pid, requests, channel):
        self.pid, self.requests, self.channel = pid,requests,channel

    def request(self, *message, folder=False):
        if self.requests.closed:
            raise OSError("operator stream retired")
        # An encoding failure before the first byte leaves the channel usable.
        pending = memoryview(_json(message)+b"\n")
        deadline = time.monotonic()+_TIMEOUT
        try:
            while pending:
                left = _remaining(deadline)
                sent = self.requests.write(pending)
                if sent is None:
                    ready = select.poll()
                    ready.register(self.requests,select.POLLOUT)
                    ready.poll(max(1,int(1000*left)))
                    continue
                if not sent:
                    raise OSError("short operator request")
                pending = pending[sent:]
            self.channel.settimeout(_remaining(deadline))
            return _receive(self.channel,folder=folder)
        except OutputUnavailable:
            raise
        except BaseException:
            # A partial request or late reply loses framing permanently.
            self.requests.close()
            self.channel.close()
            raise

    def pin(self, role):
        if role not in _ROLES:
            raise ValueError("unknown output")
        return self.request("pin",role,folder=True)[1]

    @contextmanager
    def open(self, role, *parts):
        if role not in _ROLES:
            raise ValueError("unknown output")
        path = self.request("create",role,*parts)
        try:
            yield Path(path),_Stream(self,role)
        except BaseException:
            try:
                self.request("confirm",role)
            except (OSError,ValueError):
                pass
            raise
        if self.request("confirm",role) is not True:
            raise OSError("operator file closeout unavailable")


class _Events(diagnostics.Trace):
    """Use the same activity folding and Echo counters as in-process output."""
    def _append(self, event, **values):
        if not self.failed:
            try:
                number = self.files.request("event",event,values)
                if type(number) is not int or number != self.number+1:
                    raise ValueError("operator event sequence changed")
                self.number = number
                if time.monotonic()-self.last_sync >= diagnostics.SYNC_SECONDS:
                    self.last_sync = time.monotonic()
                return
            except (OSError,ValueError,TypeError,OverflowError,RecursionError):
                self.failed = True
                diagnostics._warning("operator diagnostic stream interrupted")
        self.lost += 1


def _child(reader, channel, identity):
    try:
        keep = {reader,channel.fileno(),2}
        for name in os.listdir("/proc/self/fd"):
            fd = int(name)
            if fd not in keep:
                try:
                    os.close(fd)
                except OSError:
                    pass
        with os.fdopen(reader,"rb") as requests:
            _serve(requests,channel,identity)
    except BaseException:
        os._exit(1)
    os._exit(0)


@contextmanager
def operator():
    """Fork once, before any device descriptors, helpers or threads exist."""
    if len(os.listdir("/proc/self/task")) != 1:
        raise PermissionError("start the operator process before worker threads")
    trace = _Events()
    with ExitStack() as stack:
        reader,writer = os.pipe()
        requests = stack.enter_context(os.fdopen(writer,"wb",buffering=0))
        try:
            channel,peer = socket.socketpair(type=socket.SOCK_SEQPACKET)
            stack.enter_context(channel)
            stack.enter_context(peer)
            pid = os.fork()
            if not pid:
                _child(reader,peer,trace.identity)
        finally:
            os.close(reader)
        peer.close()
        stack.callback(_reap,pid)
        stack.callback(channel.close)
        stack.callback(requests.close)
        os.set_blocking(writer,False)
        channel.settimeout(_TIMEOUT)
        prefs,fd = _receive(channel,folder=True)
        stack.callback(os.close,fd)
        if type(prefs) is not dict or set(prefs) != {field.name for field in fields(preferences.Preferences)}:
            raise PermissionError("incomplete operator settings")
        defaults = preferences.Preferences(**prefs)
        if any(getattr(defaults,role+"_directory") is None for role in (*_ROLES,"debug")):
            raise PermissionError("unresolved operator directory")
        if defaults.state_directory is not None:
            raise PermissionError("operator cannot supply the host evidence directory")
        files = _Files(pid,requests,channel)
        trace.files,trace.directory_fd,trace.number = files,fd,1
        token = observer.set(trace)
        try:
            yield defaults,trace,files
        except BaseException as exc:
            trace.event("exception",kind=type(exc).__name__,reason=str(exc))
            raise
        finally:
            observer.reset(token)
            trace._flush_activity()
            trace.directory_fd = None
            try:
                trace.path = Path(files.request("finish",trace.code,trace.lost))
            except (OSError,ValueError,TypeError):
                trace.failed = True
                diagnostics._warning("operator log closeout unavailable")
