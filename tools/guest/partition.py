"""W14-03/04/05 · A04/A11/A14/A16/A28. A delayed partition view of a private file.

Only the existing file worker can change bytes. The guest supplies a separate
read-only kernel view. Identity, health and the evidence device are fictional.
"""
from contextlib import contextmanager
from dataclasses import replace
import fcntl
from hashlib import sha256
from io import BytesIO, StringIO
import os
from pathlib import Path
import stat
import struct
import sys
from tempfile import TemporaryDirectory


# linux/loop.h and linux/fs.h, guest x86_64 UAPI.
CONFIGURE = 0x4C0A
STATUS = 0x4C05
RESCAN = 0x125F
FLAGS = 1 | 4 | 8  # READ_ONLY, AUTOCLEAR, PARTSCAN
PARENT = Path("/sys/class/block/loop0")
CHILD_BYTES = 12 << 20
FILESYSTEM = {512: (24643, (34, 24610)), 4096: (3083, (6, 3078))}


def require_guest():
    modes = [p for p in Path("/proc/cmdline").read_text().split() if p.startswith("disktest_guest=")]
    if (not __debug__ or os.getppid() != 1 or os.geteuid() != 0
            or modes not in (["disktest_guest=scratch"], ["disktest_guest=scratchfs"])
            or Path("/sys/class/dmi/id/product_uuid").read_text().strip() != "00000000-0000-4000-8000-000000000014"
            or Path("/init").read_bytes() != Path("/bench/tools/guest/init.sh").read_bytes()):
        raise SystemExit("Requires the isolated scratch guest")
    return modes == ["disktest_guest=scratchfs"]


class Reader:
    def __init__(self, fd, image, unit):
        self.fd, self.image, self.unit = fd, image, unit
        self.first = None

    def check(self):
        raw = fcntl.ioctl(self.fd, STATUS, bytes(232))
        backing = os.fstat(self.image._file_fd)
        dev, inode, _, offset, limit, number, _, _, flags = struct.unpack_from("=5Q4I", raw)
        assert (dev, inode) == (backing.st_dev, backing.st_ino)
        assert (offset, limit, number, flags) == (0, 0, 0, FLAGS)

    def child(self):
        self.check()
        rows = list(PARENT.glob("*/partition"))
        if not rows:
            assert not Path("/dev/loop0p1").exists()
            return None
        row, = rows
        slot = row.parent
        assert slot.name == "loop0p1" and int(row.read_text()) == 1
        assert (slot/"dev").read_text().strip() == "7:1"
        opened = Path("/dev/loop0p1").stat()
        assert stat.S_ISBLK(opened.st_mode) and opened.st_rdev == os.makedev(7, 1)
        key = slot.stat().st_ino, opened.st_ino, opened.st_rdev
        if self.first is None:
            self.first = key
        assert key == self.first
        start, size = (int((slot/field).read_text())*512 for field in ("start", "size"))
        assert not (start % self.unit or size % self.unit)
        return start//self.unit, (start+size)//self.unit

    def refresh(self):
        self.check()
        fcntl.ioctl(self.fd, RESCAN)
        assert self.contents() == self.image.read(0, self.image.capacity)

    def contents(self):
        self.check()
        return os.pread(self.fd, self.image.capacity, 0)

    def read_child(self):
        assert self.child() == FILESYSTEM[self.unit][1]
        child = os.open("/dev/loop0p1", os.O_RDONLY | os.O_CLOEXEC | os.O_NOFOLLOW)
        try:
            info = os.fstat(child)
            assert stat.S_ISBLK(info.st_mode) and (info.st_ino, info.st_rdev) == self.first[1:]
            contents = os.pread(child, CHILD_BYTES+1, 0)
            assert len(contents) == CHILD_BYTES
        finally:
            os.close(child)
        assert self.child() == FILESYSTEM[self.unit][1]
        return contents


@contextmanager
def expose(image, unit):
    filesystem = require_guest()
    from disktest.disposable import _DisposableFile
    assert type(image) is _DisposableFile and unit in (512, 4096)
    assert image.capacity == (FILESYSTEM[unit][0] if filesystem else 128)*unit
    assert stat.S_ISREG(os.fstat(image._file_fd).st_mode)
    assert int((PARENT/"size").read_text()) == 0 and not (PARENT/"loop").exists()
    fd = os.open("/dev/loop0", os.O_RDONLY | os.O_CLOEXEC | os.O_NOFOLLOW)
    try:
        opened = os.fstat(fd)
        assert stat.S_ISBLK(opened.st_mode) and opened.st_rdev == os.makedev(7, 0)
        # Pass the original file description, never a pathname. Closing
        # the sole loop reader automatically removes this association.
        config = bytearray(304)
        struct.pack_into("=II", config, 0, image._file_fd, unit)
        struct.pack_into("=I", config, 60, FLAGS)
        fcntl.ioctl(fd, CONFIGURE, config)
        assert int((PARENT/"ro").read_text()) == 1
        assert int((PARENT/"queue/logical_block_size").read_text()) == unit
        reader = Reader(fd, image, unit)
        assert reader.child() is None and reader.contents() == bytes(image.capacity)
        yield reader
        assert reader.first is not None and reader.child() is None
    finally:
        os.close(fd)
    assert int((PARENT/"size").read_text()) == 0 and not (PARENT/"loop").exists()


def trial(unit, stop, expose, *, filesystem=False):
    from disktest.binding import OpenView, guard
    from disktest.controls import Command, Effect, EffectReceipt
    from disktest.disposable import disposable_file
    from disktest.evidence import new_journal, replay
    from disktest.execution import control
    from disktest.file_provider import FileWorker
    from disktest.intake import Intake
    from disktest.model import Health, LayoutObservation, LayoutState, Report
    from disktest.records import Resolution
    from disktest.report import export_prefix, verify_saved_report
    from disktest.scratch import Reservation, ScratchFile
    from disktest.simulation.defaults import HDD, ORDER, RULES
    from disktest.topology import Block, Edge, Topology

    # Independent expected GPT locations and two changes of both tables.
    span, cost = {512: ((34, 95), 68608), 4096: ((6, 123), 90112)}[unit]
    blocks = 128
    if filesystem:
        blocks, span = FILESYSTEM[unit]
    target = replace(HDD, media="ssd", blocks=blocks, logical=unit)
    health = Health(10, 0, 90, 93)
    parent = Block((7, 0), target.instance, target.identity, True)
    child = Block((7, 1), 11, "guest-slot-one", False)
    evidence = Block((8, 32), 7, "fixture-evidence", True)
    reserved = Reservation(child, span, ext4=filesystem)
    edge = Edge(child.device, parent.device, "partition")
    with disposable_file(blocks*unit) as image, TemporaryDirectory() as root, new_journal(root) as journal, \
            expose(image, unit) as reader:
        bare = Topology((parent, evidence), (), (), True)
        table = Topology(bare.blocks + (child,), (edge,), (), True)

        def view():
            current = reader.child()
            assert current is None or current == span, current
            return OpenView(target, parent.device, "guest", image, table if current else bare,
                            (evidence.device,), mapping=reserved if current else None)

        with guard(root, view, reserve=reserved) as lease:
            ui = Intake(RULES, allow_writes=True, scratch=True, session_id=os.urandom(16).hex(),
                        binding=lease, journal=journal)
            ui.answer(target)
            ui.answer(health, layout=LayoutObservation(target, LayoutState.BLANK))
            for response in (ORDER.number, ORDER.brand, "none", "approve"):
                ui.answer(response)
            s, changes = ui.session, []
            worker = FileWorker(s, image)
            layout = ScratchFile(s, image, changes.append)
            actions = []
            for _ in range(16):
                action = s.choose(0)
                name = action.method
                if name == "review":
                    break
                actions.append(name)
                ticket = s.launch(action, target, 0)
                if name in ("label", "clear") and filesystem:
                    # This worker is still present. The existing observation
                    # port must finish its own ticket with no second creator.
                    poll = layout.submit(ticket, 0)
                    assert callable(poll)
                    if name == stop:
                        assert control(s, Command.END)
                    poll(0)
                    assert s.active is ticket and name not in s.proofs
                    reader.refresh()
                    assert reader.child() == (span if name == "label" else None)
                    poll(0)
                    assert s.active is None and s.proofs[name] == ticket.sequence
                    if name == "label":
                        data = reader.read_child()
                        receipt = journal.history.created_child
                        assert data[1080:1082] == b"\x53\xef" and data[1128:1144].hex() == receipt.uuid
                        assert sha256(data).hexdigest() == receipt.digest
                    else:
                        assert reader.contents() == bytes(image.capacity)
                elif name in ("label", "clear"):
                    result = layout.execute(ticket)
                    assert result.result == "unknown"
                    s.settle(ticket, result, 0)
                    assert s.effect_ticket is ticket and name not in s.proofs
                    assert s.decision().grade is None and s.choose(0).method == "reconcile"
                    receipt = EffectReceipt(ticket, target, True, Effect.COMPLETE, "both-tables-and-slot")
                    try:
                        s.resolve_effect(receipt)
                    except PermissionError:
                        assert s.effect_ticket is ticket and not s.effect_conflict
                    else:
                        raise AssertionError("credited a stale partition view")
                    if stop == name:
                        assert control(s, Command.END)
                    reader.refresh()
                    assert reader.child() == (span if name == "label" else None)
                    assert s.resolve_effect(receipt) and s.proofs[name] == ticket.sequence
                    if name == "clear":
                        # Check the whole image before a later sample can hide a stale header.
                        assert reader.contents() == bytes(image.capacity)
                elif name in ("activity", "baseline", "health", "wear", "post"):
                    s.settle(ticket, Report(target, "ok", None if name == "activity" else health), 0)
                else:
                    s.settle(ticket, worker.execute(ticket), 0)
            assert s.choose(0).method == "review" and changes == [True, False], actions
            assert actions.count("label") == actions.count("clear") == 1
            assert actions.count("read") == int(stop != "label") and actions[-2:] == ["verify", "post"]
            assert control(s, Command.EXIT) and s.closed and not s.lost
            state = replay(root, s.journal_witness)
            assert state.verified and not state.history.unresolved
            assert sum(type(row) is Resolution for row in state.synced) == (0 if filesystem else 2)
            assert state.history.metadata_bytes == cost
            assert state.history.child_bytes == (2*CHILD_BYTES if filesystem else 0)
            sample = 0 if stop else unit
            assert state.history.sample_bytes == sample and state.history.principal_bytes == 0
            assert state.history.review.decision == s.decision()
            assert s.decision().grade == (None if stop else "PASS")
            report = StringIO()
            export_prefix(root, s.journal_witness, report)
            verify_saved_report(root, BytesIO(report.getvalue().encode()))
            reader.refresh()
            assert reader.child() is None
            assert reader.contents() == b"\xa5"*sample + bytes(image.capacity-sample)
            print("Partition verified", unit, stop or "complete", cost, sample, state.history.child_bytes, flush=True)


if __name__ == "__main__":
    filesystem = require_guest()
    sys.path.insert(0, "/bench/source")
    for logical in (512, 4096):
        for command in (None, "label", "clear"):
            trial(logical, command, expose, filesystem=filesystem)
