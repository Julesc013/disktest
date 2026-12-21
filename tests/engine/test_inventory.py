"""W14 A04/A05. An unexecutable route must still yield useful information."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from .test_workshop_drives import CASES
from .bench import ORDER, HDD, RULES
from disktest.inventory import inventory, describe


def simulate(root, row, *, transport, subsystem="scsi"):
    name = "disk-%d" % row["case"]
    node = root/"class"/"block"/name
    device = node/"device"
    (node/"queue").mkdir(parents=True)
    device.mkdir()
    (device/"subsystem").symlink_to(root/"bus"/subsystem)
    for key, value in (("model", row["model"]), ("rev", row["firmware"]),
                       ("vendor","ATA" if row["protocol"]=="ata" else "HPE"),
                       ("transport", transport)):
        (device/key).write_text(str(value)+"\n")
    if row["pi_type"] is not None:
        (device/"protection_type").write_text(str(row["pi_type"])+"\n")
    for key, value in (("size",row["size"]//512),("diskseq",42),("ro",0),
                       ("queue/logical_block_size",row["logical"]),
                       ("queue/physical_block_size",row["physical"]),
                       ("queue/rotational",int(row["media"]=="hdd")), ("queue/zoned","none")):
        (node/key).write_text(str(value)+"\n")
    return node


class Inventory(TestCase):
    def test_all_eight_are_visible_without_a_station_or_device_open(self):
        with TemporaryDirectory() as d:
            root = Path(d)
            for row in CASES:
                simulate(root,row,transport="sata" if row["protocol"]=="ata" else "sas")
            with patch("os.open", side_effect=AssertionError("unexpected device open")), \
                    patch("subprocess.Popen", side_effect=AssertionError("unexpected subprocess")):
                rows = inventory(root)
            self.assertEqual(len(rows), 8)
            for fact, expected in zip(rows, CASES):
                self.assertEqual((fact.model, fact.firmware, fact.logical, fact.physical, fact.size),
                    tuple(expected[k] for k in ("model","firmware","logical","physical","size")))
                self.assertEqual(fact.protocol, expected["protocol"])
                self.assertEqual(fact.pi, expected["pi_type"])
                self.assertIn("metadata", describe(fact).lower())
                self.assertIn("protection", describe(fact).lower())
                self.assertFalse(hasattr(fact, "approved"))

    def test_transport_is_separate_from_command_protocol_and_queue(self):
        transports = ("usb", "fc", "pata", "sata", "pcie", "sas", "other")
        with TemporaryDirectory() as d:
            root = Path(d)
            for i, name in enumerate(transports):
                row = dict(CASES[4],case=i,logical=2**(9+i),physical=2**(9+i))
                if name == "pcie":
                    row["protocol"] = "nvme"
                simulate(root,row,transport=name,subsystem="nvme" if name=="pcie" else "scsi")
            rows = inventory(root)
            self.assertEqual([r.transport for r in rows], list(transports))
            self.assertEqual([r.protocol for r in rows], ["ata"]*4+["nvme","ata","ata"])
            self.assertEqual([r.logical for r in rows], [512,1024,2048,4096,8192,16384,32768])

    def test_unsupported_protected_and_partial_peers_do_not_hide_a_sibling(self):
        with TemporaryDirectory() as d:
            root = Path(d)
            nodes = [simulate(root, row, transport="sas") for row in CASES]
            (nodes[0]/"queue/logical_block_size").write_text("520\n")
            (nodes[1]/"device/vendor").write_text("3PAR\n")
            (nodes[2]/"device/model").write_text("DACstore\n")
            (nodes[3]/"device/vendor").write_text("Dell EMC\n")
            (nodes[4]/"queue/logical_block_size").unlink()
            (nodes[5]/"ro").write_text("1\n")
            (nodes[6]/"partition").write_text("1\n")
            (nodes[7]/"queue/zoned").write_text("host-managed\n")
            facts = inventory(root)
            self.assertEqual(len(facts),7)
            self.assertEqual(facts[0].logical,520)
            for i, word in enumerate(("geometry","array","array","protection","geometry","read-only","zoned")):
                self.assertIn(word,describe(facts[i]).lower())
            self.assertNotIn("array", describe(facts[3]).lower())

    def test_exclusions_have_one_floor_for_discovery_and_policy(self):
        from dataclasses import replace
        from disktest.policy import plan
        from disktest.inventory import array_reason
        rules = json.dumps(dict(json.loads(RULES),transfer=[]))
        for mark in ("3PAR", "SUN", "EMC", "DACstore"):
            self.assertTrue(array_reason(mark, None))
            self.assertTrue(plan(replace(HDD, model=mark), ORDER, rules).transfer)
        self.assertFalse(array_reason("Dell EMC","Generic disk"))
