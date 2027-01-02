"""The only external-command boundary. All helpers own a separate process group."""
from concurrent.futures import ThreadPoolExecutor, wait
from contextlib import contextmanager
import os
import re
import selectors
import shlex
import shutil
import signal
import subprocess
import sys
import time

from .model import Completion, Unsafe

POLL_SECONDS = 0.1
MAX_REPLY = 4 * 1024 * 1024
SYSTEM_PATH = "/usr/sbin:/usr/bin:/sbin:/bin"


def transfer_hint(buffer):
    """The C-locale dd estimate can span several pipe reads. Never infer an offset."""
    lines = re.split(rb"[\r\n]", buffer[-1024:])
    for line in reversed(lines):
        if re.fullmatch(rb"\s*[0-9]+ bytes? [^\r\n]*copied, .*B/s *", line):
            return line.decode("ascii", errors="replace").strip()


def ready(commands, check, *args, cleanup=False):
    """A choice during a slow preflight invalidates that check. Resume repeats it."""
    while True:
        if commands.stop_requested() and (commands.skip or not cleanup):
            return False
        check(*args)
        if not commands.interrupted and not commands.waiting:
            return True


class Commands:
    def __init__(self, log):
        self.log = log
        self.interrupted = False
        self.end = False
        self.skip = False
        self.step = ""
        self.status = ""
        self.skip_text = ""
        self.waiting = False
        self.progress = ""

    def interrupt(self, number, frame):
        if not self.waiting:
            self.interrupted = True

    @contextmanager
    def controls(self):
        old = signal.signal(signal.SIGINT, self.interrupt)
        try:
            yield
        finally:
            signal.signal(signal.SIGINT, old)

    def begin(self, step, status, skip_text=""):
        if self.step and (self.waiting or self.interrupted):
            self.poll(settled=True)
        self.step, self.status, self.skip_text = step, status, skip_text
        self.skip = False
        self.progress = ""
        self.log.operation += 1
        self.log.record("step", step=step)
        self.log.heading(step)

    def poll(self, settled=False):
        if self.interrupted:
            self.interrupted = False
            self.log.heading("Order status")
            self.log.say(f"  {self.step}   {self.status}")
            if self.progress:
                self.log.say("  Last progress (unconfirmed)   " + self.progress)
            if self.end or self.skip:
                self.log.say("  Waiting for the current operation to settle.", "warn")
                return
            choices = "Resume [R or Enter]"
            if self.skip_text and not settled:
                choices += "   " + self.skip_text + " [S]"
            self.log.say(choices + "   End testing and assess [E]")
            self.waiting = True
        while self.waiting:
            import select
            if not settled and not select.select([sys.stdin], [], [], 0)[0]:
                return
            try:
                # The choices already prompt for input. The terminal may have echoed it.
                choice = self.log.ask("").lower()
            except EOFError:
                choice = "end"
            self.waiting = False
            if choice in ("e", "end"):
                self.end = True
            elif choice in ("s", "skip"):
                if self.skip_text and not settled:
                    self.skip = True
                else:
                    self.log.say("No step skipped. This action is complete or required.", "warn")
            elif choice not in ("", "r", "resume"):
                self.log.say("Choose R to resume or E to end" +
                             (", or S to skip" if self.skip_text and not settled else ""), "warn")
                self.waiting = True
                continue
            declined = choice in ("s", "skip") and not self.skip
            action = "end" if self.end else "skip" if self.skip else "resume"
            self.log.record("control", step=self.step, settled=settled,
                            action="skip rejected" if declined else action)
            if self.end or self.skip:
                self.log.say("Stopping — waiting for the current operation to settle.", "warn")

    def stop_requested(self):
        """Resolve a pending choice before starting another effect in this step."""
        self.poll()
        while self.waiting:
            time.sleep(POLL_SECONDS)
            self.poll()
        return self.skip or self.end

    def preparing(self):
        if self.stop_requested():
            raise Unsafe("Preparation ended. Check any mounts already released. No test started.")

    def blocking(self, label, fn, *args, writes=False, effect=None):
        """Wait for a real return, including when the kernel is slow to finish."""
        self.log.say("  " + label, "action")
        self.log.record("work", label=label, effect=effect)
        if writes:
            self.log.require_debug()
        started = time.monotonic()
        with ThreadPoolExecutor(max_workers=1) as pool:
            task = pool.submit(fn, *args)
            while not task.done():
                wait([task], timeout=POLL_SECONDS)
                self.poll()
            try:
                result = task.result()
            except Exception as exc:
                self.log.record("work-error", label=label, effect=effect, error=repr(exc))
                raise
        self.log.record("work-return", label=label, effect=effect, elapsed=time.monotonic()-started)
        self.log.say("    OK   " + label, "ok")
        return result

    def run(self, argv, *, stdin=None, stdout=None, descriptors=(), timeout=None,
            progress=False, interruptible=False, description="", writes=False):
        argv = tuple(map(str, argv))
        self.log.say("  $ " + shlex.join(argv) + description, "action")
        tool = os.path.basename(argv[0])
        executable = shutil.which(argv[0], path=SYSTEM_PATH)
        self.log.record("launch", argv=argv, tool=tool, executable=executable)
        if writes or tool in ("dd", "mkfs.ext4", "mount"):
            self.log.require_debug()
        started = time.monotonic()
        try:
            child = subprocess.Popen(
                argv, executable=executable, stdin=subprocess.DEVNULL if stdin is None else stdin,
                stdout=subprocess.PIPE if stdout is None else stdout, stderr=subprocess.PIPE,
                env={"LC_ALL": "C", "PATH": SYSTEM_PATH}, start_new_session=True,
                pass_fds=tuple(descriptors))
        except OSError as exc:
            self.log.say(f"    Cannot start {argv[0]} — {exc}", "warn")
            self.log.record("launch-error", argv=argv, errno=exc.errno, error=str(exc))
            return Completion(argv, 127, "", str(exc), helper_error=True)
        out, err = bytearray(), bytearray()
        deadline = started + timeout if timeout else None
        expired, overflow = False, False
        stop_at = None
        requested_signals = set()
        try:
            with selectors.DefaultSelector() as ready:
                if child.stdout:
                    ready.register(child.stdout, selectors.EVENT_READ, out)
                ready.register(child.stderr, selectors.EVENT_READ, err)
                while ready.get_map() or child.poll() is None:
                    # Linux epoll also waits with no registered pipes. One bounded
                    # wait keeps a live helper with closed output responsive.
                    for key, _ in ready.select(POLL_SECONDS):
                        block = os.read(key.fd, 65536)
                        if not block:
                            ready.unregister(key.fileobj)
                            continue
                        buffer = key.data
                        if progress and buffer is err:
                            hint = transfer_hint(buffer[-512:] + block)
                            if hint:
                                self.progress = hint
                                if not self.waiting:
                                    self.log.progress(hint, progress)
                            # Retire superseded dd updates, never the early diagnostics.
                            if len(buffer) > 4096:
                                buffer[:] = re.sub(rb"\r[ \t]*[0-9]+ bytes? [^\r\n]*(?=\r)", b"", buffer)
                        if len(buffer) + len(block) > MAX_REPLY:
                            overflow = True
                        else:
                            buffer.extend(block)
                    if self.step:
                        self.poll()
                    expired = expired or bool(deadline and time.monotonic() >= deadline)
                    cancel = interruptible and (self.skip or self.end or self.log.debug_failed)
                    if expired or cancel or overflow:
                        sig = None
                        if stop_at is None:
                            stop_at = time.monotonic()
                            sig = signal.SIGTERM
                            self.log.say("    Waiting for helper group to finish", "warn")
                        elif time.monotonic() > stop_at + 2:
                            sig = signal.SIGKILL
                        if sig:
                            try:
                                os.killpg(child.pid, sig)
                                if cancel and not (expired or overflow or self.log.debug_failed):
                                    requested_signals.add(sig)
                            except ProcessLookupError:
                                pass
                code = child.wait()
        finally:
            if child.poll() is None:
                child.terminate()
                child.wait()
            if child.stdout:
                child.stdout.close()
            child.stderr.close()
        if overflow:
            err.extend(b"\nHelper exceeded reply limit")
        stdout_text, stderr_text = (b.decode(errors="replace") for b in (out, err))
        cancelled = code < 0 and -code in requested_signals
        reason = ("timeout" if expired else "overflow" if overflow else "debug failure" if self.log.debug_failed
                  else "end" if self.end else "skip" if self.skip else None)
        self.log.record("return", argv=argv, status=code, cancelled=cancelled,
                        stop_request=reason if stop_at is not None else None,
                        elapsed=time.monotonic() - started,
                        timed_out=expired, overflow=overflow, stdout=stdout_text, stderr=stderr_text)
        label = f"exit {code}" if code >= 0 else f"signal {-code}"
        if expired:
            label += " (timeout)"
        if overflow:
            label += " (output truncated)"
        self.log.say("    " + label, "warn" if code or expired or overflow else "")
        lines = stderr_text.strip().splitlines()
        if len(lines) > 1:
            detail = [line for line in lines[:-1]
                      if line and not (progress and re.match(r"^\s*\d+ bytes? ", line))]
            if len(detail) > 20:
                detail = detail[:10] + ["Other diagnostics retained in debug log"] + detail[-10:]
            for line in detail:
                self.log.say("    " + line)
        if lines:
            self.log.say("    " + lines[-1])
        return Completion(argv, 125 if overflow else code, stdout_text, stderr_text,
                          expired, overflow, cancelled)
