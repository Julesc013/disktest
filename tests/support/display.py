"""Shared display fixtures. Test cases own the expected outcomes."""
import fcntl
import os
import struct
import termios
import tty
from disktest import events


class MemoryLog:
    def __init__(self):
        self.rows = []
        self.failed = False
        self.events = events.EventStream(self.accept_event)

    def accept_event(self, event):
        record = event.as_dict()
        if record["kind"] == "message":
            self.write(record["payload"]["text"], record["category"])

    def write(self, text, category="display"):
        self.rows.append((category, text))

class Terminal:
    """A real PTY, with exact byte capture and controllable window dimensions."""
    def __init__(self, columns=80, lines=24, encoding="utf-8"):
        self.master, self.slave = os.openpty()
        tty.setraw(self.slave)
        os.set_blocking(self.master, False)
        self.stream = os.fdopen(os.dup(self.slave), "w", encoding=encoding, buffering=1)
        self.resize(columns, lines)

    def resize(self, columns, lines=24):
        fcntl.ioctl(self.slave, termios.TIOCSWINSZ, struct.pack("HHHH", lines, columns, 0, 0))

    def read(self):
        output = bytearray()
        while True:
            try:
                chunk = os.read(self.master, 65536)
            except BlockingIOError:
                break
            if not chunk:
                break
            output.extend(chunk)
        return output.decode("utf-8", "strict")

    def close(self):
        self.stream.close()
        os.close(self.master)
        os.close(self.slave)
