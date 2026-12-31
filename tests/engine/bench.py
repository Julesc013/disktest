"""A guarded OS boundary. No device substitution in production."""
from contextlib import contextmanager, ExitStack, redirect_stdout, redirect_stderr
import io
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from disktest import cli, device, health
from disktest.model import Device, Use, OpenTarget, Health


CASES = json.loads((Path(__file__).parent / "fixtures/intake.json").read_text())
LENGTH = 2097664  # End in a sector beyond a power of two.


class Bench:
    def __init__(self, case=CASES["transport_cases"][0], *, system=False, conflict=False):
        self.case = case
        self.system = system
        self.conflict = conflict
        self.phases = []
        self.selections = []
        self.preparations = 0
        self.uid = 0

    def resolve(self, ref):
        self.selections.append(ref)
        if ref not in ("fictional", "/dev/fictional"):
            raise ValueError("No such device")
        _, adapter, protocol, medium = self.case
        return Device(self.image, (42, 1), 3, "test", "Example", "DEMO-42", LENGTH,
                      512, 4096, medium or "HDD", protocol, adapter)

    def use(self, disk):
        none = frozenset()
        ids = frozenset([disk.dev_id])
        return Use(1, ids, ids if self.system else none, none, none, (),
                   ("competing writer",) if self.conflict else (), ())

    def observe(self, disk, phase, *args, **kwargs):
        self.phases.append(phase)
        return Health(disk.dev_id, phase, len(self.phases), 0, {"passed": True}, 0, (), ())

    @contextmanager
    def prepare(self, plan, *args, **kwargs):
        self.preparations += 1
        if self.system or self.conflict or plan.device.path != self.image:
            raise AssertionError("Unexpected effect on a forbidden target")
        with self.image.open("r+b", buffering=0) as stream:
            yield OpenTarget(plan.device, stream.fileno(), -1, (0, LENGTH), plan.use.backing_ids)

    def verify(self, target):
        if target.device.path != self.image or self.image.stat().st_size != LENGTH:
            raise AssertionError("unexpected target")

    def run(self, args=(), answers="QA123456\nExample\ny\ny\n"):
        with TemporaryDirectory() as tmp, ExitStack() as stack:
            # Respect tests that supply their own synthetic process and mount tree.
            if device.PROC == Path("/proc"):
                stack.enter_context(patch.object(device, "PROC", Path(tmp) / "proc"))
            self.image = Path(tmp) / "fictional"
            self.before = b"X" * LENGTH
            self.image.write_bytes(self.before)
            for module, attr, fn in ((device, "resolve", self.resolve),
                                     (device, "inspect_use", self.use),
                                     (device, "prepare", self.prepare),
                                     (health, "observe", self.observe)):
                stack.enter_context(patch.object(module, attr, fn))
            stack.enter_context(patch.object(device, "recheck", self.verify))
            local_os = stack.enter_context(patch.object(cli, "os"))
            local_os.geteuid.return_value = self.uid
            output = io.StringIO()
            stack.enter_context(redirect_stdout(output))
            stack.enter_context(redirect_stderr(output))
            stack.enter_context(patch("sys.stdin", io.StringIO(answers)))
            try:
                self.code = cli.main(["--log-dir", tmp, *args])
            except SystemExit as exc:
                self.code = exc.code
            self.text = output.getvalue()
            self.after = self.image.read_bytes()
            self.logs = [f.read_text() for f in Path(tmp).rglob("*.log")]
            self.debug = [f.read_text() for f in Path(tmp).rglob("*.jsonl")]
        return self
