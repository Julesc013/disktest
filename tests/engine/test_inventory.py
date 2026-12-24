"""W14 A04/A05. An unexecutable route must still yield useful information."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from .test_workshop_drives import CASES, FIELD_MODELS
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

    def test_older_model_observations_do_not_imply_a_live_route(self):
        # The transport and vendor attributes here are test inputs. One model
        # lacks a physical block size. Do not fill that in from the LBA.
        self.assertEqual(len({r["model"] for r in FIELD_MODELS}), 21)
        self.assertEqual([r["case"] for r in FIELD_MODELS if r["physical"] is None], [120])
        with TemporaryDirectory() as d:
            root = Path(d)
            for row in FIELD_MODELS:
                nvme = row["protocol"] == "nvme"
                node = simulate(root, row, transport="pcie" if nvme else "sas",
                                subsystem="nvme" if nvme else "scsi")
                if row["physical"] is None:
                    (node/"queue/physical_block_size").unlink()
            facts = {r.model:r for r in inventory(root)}
            for row in FIELD_MODELS:
                fact = facts[row["model"]]
                with self.subTest(case=row["case"]):
                    self.assertEqual((fact.protocol, fact.firmware, fact.size, fact.logical, fact.physical, fact.pi),
                                     tuple(row[k] for k in ("protocol","firmware","size","logical","physical","pi_type")))
                    self.assertEqual("geometry" in describe(fact), row["physical"] is None)
                    self.assertIn("Metadata only", describe(fact))

    def test_arbitrary_unusable_formats_preserve_every_metadata_row(self):
        # Exact independent expectations, including off-by-one and padded LBAs.
        usable = (512, 1024, 2048, 4096, 8192, 16384, 32768, 65536)
        unusual = (0, 1, 114, 256, 511, 513, 520, 524, 528, 532, 768, 1000,
                   1023, 2049, 4095, 4104, 4160, 4224, 8193, 65537, 131072)
        with TemporaryDirectory() as d:
            root = Path(d)
            values = usable + unusual + (None, "broken", "9"*21)
            for n, unit in enumerate(values):
                row = dict(CASES[0], case=n, logical=unit, physical=65536,
                           size=1 << 30, pi_type=0, model="Probe-%02d" % n)
                node = simulate(root, row, transport="sas")
                if unit is None:
                    (node/"queue/logical_block_size").unlink()
            with patch("os.open", side_effect=AssertionError("device open")), \
                    patch("subprocess.Popen", side_effect=AssertionError("subprocess")):
                facts = sorted(inventory(root), key=lambda f:f.model)
            self.assertEqual(len(facts), len(values))
            for index, (fact, unit) in enumerate(zip(facts, values)):
                with self.subTest(unit=unit):
                    self.assertEqual(fact.logical, unit if isinstance(unit,int) else None)
                    self.assertEqual((fact.model, fact.firmware, fact.size), ("Probe-%02d" % index, CASES[0]["firmware"], 1 << 30))
                    self.assertEqual("geometry" in describe(fact), unit not in usable)
                    self.assertNotIn("array", describe(fact).lower())
                    self.assertIn("Metadata only", describe(fact))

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

    def test_real_host_lineage_and_scsi_disk_class_without_invented_transport_file(self):
        from contextlib import redirect_stdout
        from io import StringIO
        from disktest import engine
        with TemporaryDirectory() as d:
            root = Path(d)
            for i, (kind, pi) in enumerate((("fc_host", 2), ("sas_host", 0), ("sas_host", 1))):
                host = "host%d" % i
                address = "%d:0:1:0" % i
                ancestor = root/"devices"/"pci"/host
                unit = ancestor/("target%d:0:1" % i)/address
                unit.mkdir(parents=True)
                (unit/"subsystem").symlink_to(root/"bus"/"scsi")
                (unit/"type").write_text("0")
                (unit/"model").write_text("Generic %d" % i)
                (unit/"vendor").write_text("HPE")
                (unit/"rev").write_text("Q3")
                (root/"class"/kind/host).mkdir(parents=True)
                entry = root/"class"/"scsi_device"/address
                entry.mkdir(parents=True)
                (entry/"device").symlink_to(unit)
                details = root/"class"/"scsi_disk"/address
                details.mkdir(parents=True)
                (details/"protection_type").write_text(str(pi))
                if i != 1:
                    (details/"protection_mode").write_text(("dif2", "", "dix0")[i]+"\n")
                if i == 2:
                    continue
                node = simulate(root,dict(CASES[0],case=i),transport="unused")
                (node/"device").rename(node/"old")
                (node/"device").symlink_to(unit)
            out = StringIO()
            with patch("disktest.inventory.inventory", side_effect=lambda:inventory(root)), redirect_stdout(out):
                self.assertEqual(engine.main(["--inventory","--json"]),0)
            data = json.loads(out.getvalue())
            self.assertEqual(data["mode"], "metadata-only")
            self.assertEqual([(row["model"],row["transport"],row["pi"]) for row in data["devices"]],
                             [("Generic 0","fc",2), ("Generic 1","sas",0), ("Generic 2","sas",1)])
            self.assertEqual([row["protection_mode"] for row in data["devices"]], ["dif2", None, "dix0"])
            self.assertIn("Linux dif2", describe(inventory(root)[0]))
            self.assertIn("Linux dix0", describe(inventory(root)[-1]))
            unbound = data["devices"][-1]
            self.assertIsNone(unbound["logical"])
            self.assertIsNone(unbound["size"])
            self.assertTrue(any("block device" in issue for issue in unbound["issues"]))
            self.assertIsNone(unbound["instance"])
            # A second host class contradicts the first. Do not choose by order.
            (root/"class"/"fc_host"/"host1").mkdir()
            self.assertIsNone(inventory(root)[1].transport)
            (unit/"type").write_text("5")
            self.assertEqual(len(inventory(root)), 2)
