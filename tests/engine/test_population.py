"""B01–B03. Run direct input against a private Linux namespace model of a busy station."""
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from disktest import device
from tests.engine.bench import Bench, LENGTH


def populate(root, count, system):
    """The observed disk is 42:1. No host device or system table is consulted."""
    block = root / "sys/class/block"
    info = root / "sys/dev/block"
    proc = root / "proc"
    for directory in (block, info, proc / "self"):
        directory.mkdir(parents=True)
    live = "42:1" if system else "253:0"
    rows = [f"1 0 {live} / / rw - ext4 station rw",
            "2 1 0:88 / /run/rpc_pipefs rw - rpc_pipefs rpc_pipefs rw"]
    for i in range(1, count + 1):
        entry = block / ("fictional" if i == 1 else f"peer{i}")
        entry.mkdir()
        (info / f"42:{i}").symlink_to(entry)
        (entry / "dev").write_text(f"42:{i}\n")
        (entry / "ro").write_text("0\n")
        (entry / "wwid").write_text(f"naa.500000000000{i:04d}\n")
        if i > 1:
            rows.append(f"{i+1} 1 42:{i} / /media/disk{i} rw - ext4 neighbour rw")
    if count > 1:
        # The last listed neighbour has already lost its device number.
        (block / f"peer{count}/dev").unlink()
    (proc / "self/mountinfo").write_text("\n".join(rows) + "\n")
    (proc / "swaps").write_text("Filename Type Size Used Priority\n")
    return info, proc


class Population(unittest.TestCase):
    def test_missing_neighbour_cannot_hide_the_selected_disk(self):
        for count in (0, 1, 8, 11, 16, 24):
            for system in (False, True):
                with self.subTest(count=count, system=system), TemporaryDirectory() as tmp:
                    root = Path(tmp)
                    info, proc = populate(root, count, system)
                    # Exercise the application's real use inspection in the ordinary journey.
                    job = Bench(system=system)
                    job.use = device.inspect_use

                    def local_path(name):
                        path = Path(name)
                        if path.parts[1:2] in (("sys",), ("run",)):
                            return root / path.relative_to("/")
                        return path

                    with patch.object(device, "SYS", info), patch.object(device, "PROC", proc), \
                            patch.object(device, "Path", local_path), \
                            patch.object(device, "read_id", wraps=device.read_id) as seen:
                        job.run(["--device", "fictional"])
                    self.assertEqual(job.selections, ["fictional"])
                    self.assertEqual(seen.call_count, max(0, count - 1))
                    if not count or system:
                        self.assertEqual(job.before, job.after)
                        self.assertEqual(job.preparations, 0)
                        self.assertNotIn("Start [y/N]", job.text)
                        if count:
                            self.assertIn("active system storage", job.text)
                        else:
                            self.assertEqual(job.code, 2)
                    else:
                        self.assertEqual(job.code, 0, job.text)
                        self.assertEqual(job.phases, ["initial", "final"])
                        self.assertEqual(job.after, bytes(LENGTH))
                        self.assertIn("Order        Complete", job.text)

    def test_lost_device_number_does_not_clear_a_known_alias(self):
        from dataclasses import replace
        from disktest import picker
        for alias in (False, True):
            for fault in ("missing", "invalid", "graph"):
                with self.subTest(alias=alias, fault=fault), TemporaryDirectory() as tmp:
                    root = Path(tmp)
                    info, proc = populate(root, 3, False)
                    block = root / "sys/class/block"
                    peer = block / "peer2"
                    if alias:
                        (peer/"wwid").write_text("0x5000000000000001")
                    if fault == "missing":
                        (peer/"dev").unlink()
                    elif fault == "invalid":
                        (peer/"dev").write_text("bad")
                    else:
                        (peer/"holders").symlink_to("holders")
                    (proc/"self/mountinfo").write_text("1 0 42:2 / / rw - ext4 station rw\n")
                    job = Bench()
                    job.image = Path("/dev/fictional")
                    base = job.resolve("fictional")

                    def resolve(name):
                        return replace(base, path=job.image if name == "fictional" else Path("/dev", name),
                                       controller="/pci/ata1", dev_id=device.read_id(block/name),
                                       stable_id=(block/name/"wwid").read_text().strip())

                    def local_path(name):
                        path = Path(name)
                        if path.parts[1:2] in (("sys",), ("run",)):
                            return root / path.relative_to("/")
                        return path

                    job.resolve, job.use = resolve, device.inspect_use
                    with (patch.object(device, "SYS", info), patch.object(device, "PROC", proc),
                          patch.object(device, "Path", local_path), patch.object(device, "resolve", resolve)):
                        items = picker.snapshot(block)
                        choice, = (item for item in items if item.name == "fictional")
                        job.run(["--device", "fictional", "--mode", "zero"])
                    self.assertEqual(job.preparations, int(not alias))
                    self.assertEqual(job.after, job.before if alias else bytes(LENGTH))
                    self.assertEqual(choice.number, None if alias else 1)
                    self.assertEqual(choice.hidden, alias)
