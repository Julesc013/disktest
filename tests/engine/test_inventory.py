"""W14 A04/A05. An unexecutable route must still yield useful information."""
import json
import os
from pathlib import Path
import subprocess
import sys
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


def disk_class(root,unit):
    info = unit/"scsi_disk"/unit.name
    info.mkdir(parents=True)
    link = root/"class/scsi_disk"/unit.name
    link.parent.mkdir(parents=True,exist_ok=True)
    link.symlink_to(info)
    return link


class InventoryOutput(TestCase):
    """The metadata result is the requested output. Its delivery can fail independently."""
    def invoke(self, root, json_mode, *, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
               missing=False, encoding="ascii", absent=False, occupied=False):
        from .test_diagnostics import entries
        # Use the real entry, trace and OS pipes with the fixture's sysfs tree only.
        simulate(root, dict(CASES[0], model="Test-\u03a9-240"), transport="sas")
        simulate(root, dict(CASES[1], model="Sibling-512"), transport="sas")
        if occupied:
            (root/"debug").write_bytes(b"unrelated")
        command = """
import sys
sys.path.insert(0, sys.argv[1])
from disktest import engine, inventory, preferences
read = inventory.inventory
inventory.inventory = lambda **kwargs: read(sys.argv[2], **kwargs)
preferences.current = lambda: preferences.Preferences(debug_directory=sys.argv[3])
if sys.stdout is not None:
    sys.stdout.reconfigure(encoding=sys.argv[4], errors="strict")
sys.exit(engine.main(sys.argv[5:]))
"""
        args = [sys.executable, "-IBS", "-c", command,
                str(Path(__file__).resolve().parents[2]/"source"), str(root/"absent" if absent else root),
                str(root/"debug"), encoding, "--inventory"]
        if json_mode:
            args.append("--json")
        if missing:
            args = ["/bin/sh","-c",'exec "$@" 1>&-', "inventory"]+args
        if stderr is None:
            args = ["/bin/sh","-c",'exec "$@" 2>&-', "inventory"]+args
        result = subprocess.run(args, stdout=stdout, stderr=stderr, timeout=6)
        if occupied:
            self.assertEqual((root/"debug").read_bytes(), b"unrelated")
            return result
        path, = (root/"debug").glob("*.debug.jsonl.*")
        rows = entries(path)
        self.assertEqual([r["model"] for r in rows if r["event"]=="metadata"],
                         [] if absent else ["Test-\u03a9-240","Sibling-512"])
        self.assertEqual(rows[-1]["event"], "close")
        self.assertEqual(rows[-1]["dropped"], 0)
        self.assertEqual(rows[-1]["code"], result.returncode, result.stderr)
        return result

    def test_unicode_display_and_unavailable_scan_have_distinct_results(self):
        with TemporaryDirectory() as d:
            result = self.invoke(Path(d), False, encoding="utf-8")
            self.assertEqual((result.returncode, result.stderr), (0, b""))
            self.assertIn("Test-\u03a9-240", result.stdout.decode())
        with TemporaryDirectory() as d:
            result = self.invoke(Path(d), True, absent=True)
            self.assertEqual((result.returncode, result.stdout), (2, b""))
            self.assertIn(b"Metadata unavailable", result.stderr)

    def test_ascii_console_and_json_preserve_independent_devices(self):
        for as_json in (False, True):
            with self.subTest(json=as_json), TemporaryDirectory() as d:
                result = self.invoke(Path(d), as_json)
                self.assertEqual((result.returncode, result.stderr), (0, b""))
                if as_json:
                    self.assertEqual([r["model"] for r in json.loads(result.stdout)["devices"]],
                                     ["Test-\u03a9-240","Sibling-512"])
                else:
                    self.assertIn(rb"Test-\u03a9-240", result.stdout)
                    self.assertIn(b"Sibling-512", result.stdout)

    def fill(self, write):
        os.set_blocking(write, False)
        with self.assertRaises(BlockingIOError):
            while True:
                os.write(write, bytes(4096))
        os.set_blocking(write, True)

    def test_unavailable_debug_folder_cannot_contaminate_or_block_json(self):
        read, write = os.pipe()
        self.addCleanup(os.close, read)
        self.addCleanup(os.close, write)
        self.fill(write)
        for error in (subprocess.PIPE, None, write):
            with self.subTest(stderr=error), TemporaryDirectory() as d:
                result = self.invoke(Path(d), True, stderr=error, occupied=True)
                self.assertTrue(os.get_blocking(write))
                self.assertEqual(result.returncode, 0, result.stderr)
                if error == subprocess.PIPE:
                    self.assertIn(b"Diagnostic warning", result.stderr)
                self.assertNotIn(b"Diagnostic warning", result.stdout)
                self.assertEqual([r["model"] for r in json.loads(result.stdout)["devices"]],
                                 ["Test-\u03a9-240","Sibling-512"])

    def test_launcher_can_pass_a_writer_without_permission_to_reopen_its_pipe(self):
        # Only the test pipe changes. Its existing writer can still deliver
        # output even when an independent open would require another owner.
        for state in ("draining", "warning", "full", "closed"):
            with self.subTest(state=state), TemporaryDirectory() as d:
                read, write = os.pipe()
                try:
                    os.fchmod(write, 0o400)
                    os.set_blocking(read, False)
                    if state == "full":
                        self.fill(write)
                    if state == "closed":
                        os.close(read)
                    if state == "warning":
                        result = self.invoke(Path(d), True, stderr=write, occupied=True)
                        self.assertIn(b"Diagnostic warning", os.read(read,4096))
                        data = result.stdout
                    else:
                        result = self.invoke(Path(d), True, stdout=write)
                    self.assertTrue(os.get_blocking(write))
                    if state in ("full","closed"):
                        self.assertEqual(result.returncode, 3, result.stderr)
                        self.assertIn(b"Inventory incomplete", result.stderr)
                        continue
                    self.assertEqual(result.returncode, 0, result.stderr)
                    if state == "draining":
                        data = os.read(read,4096)
                    self.assertEqual([r["model"] for r in json.loads(data)["devices"]],
                                     ["Test-\u03a9-240","Sibling-512"])
                finally:
                    if state != "closed":
                        os.close(read)
                    os.close(write)

    def test_missing_closed_and_stalled_output_preserve_the_record_and_report_loss(self):
        for channel in ("missing", "closed", "stalled"):
            for as_json in (False, True):
                with self.subTest(channel=channel, json=as_json), TemporaryDirectory() as d:
                    read, write = os.pipe()
                    try:
                        if channel == "closed":
                            os.close(read)
                        if channel == "stalled":
                            self.fill(write)
                            # A blocked warning must not obscure the original status either.
                            with TemporaryDirectory() as e:
                                failed = self.invoke(Path(e), as_json, stdout=write, stderr=write,
                                                     absent=as_json)
                                self.assertEqual(failed.returncode, 2 if as_json else 3)
                        result = self.invoke(Path(d), as_json, stdout=write, missing=channel=="missing")
                        self.assertTrue(os.get_blocking(write))
                        self.assertEqual(result.returncode, 3, result.stderr)
                        self.assertIn(b"Inventory incomplete", result.stderr)
                        self.assertNotIn(b"Traceback", result.stderr)
                    finally:
                        if channel != "closed":
                            os.close(read)
                        os.close(write)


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
                details = disk_class(root,unit)
                (details/"protection_type").write_text(str(pi))
                if i != 1:
                    (details/"protection_mode").write_text(("dif2", "", "dix0")[i]+"\n")
                if i == 2:
                    continue
                node = simulate(root,dict(CASES[0],case=i),transport="unused")
                (node/"device").rename(node/"old")
                (node/"device").symlink_to(unit)
            out = StringIO()
            with patch("disktest.inventory.inventory", side_effect=lambda **kw:inventory(root,**kw)), redirect_stdout(out):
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

    def test_missing_block_class_keeps_independent_scsi_metadata(self):
        with TemporaryDirectory() as d:
            root = Path(d)
            source = root/"class/scsi_device/7:0:2:0/device"
            source.mkdir(parents=True)
            (source/"model").write_text("Visible even without sd\n")
            (source/"type").write_text("0\n")
            (source/"subsystem").symlink_to(root/"bus/scsi")
            with patch("os.open", side_effect=AssertionError("device open")), \
                    patch("subprocess.Popen", side_effect=AssertionError("subprocess")):
                row, = inventory(root)
            self.assertEqual((row.name,row.model,row.size),("scsi/7:0:2:0","Visible even without sd",None))
            self.assertIn("block inventory unavailable",describe(row))
            self.assertNotIn("no Linux block device",describe(row))
            # A successful independent lookup can actually establish absence.
            (root/"class/block").mkdir()
            row, = inventory(root)
            self.assertIn("no Linux block device",describe(row))
            (source/"type").write_text("5\n")
            self.assertFalse(inventory(root))
            with self.assertRaises(OSError):
                inventory(root/"empty")

    def test_bad_or_contradictory_protection_is_not_missing_or_unprotected(self):
        from disktest.inventory import protection_type
        with TemporaryDirectory() as d:
            root = Path(d)
            disk = simulate(root,dict(CASES[0],case=1,pi_type=0),transport="sas")
            device = disk/"device"
            detail = disk_class(root,device)
            for direct,reported,expected,reason in (
                ("0","0",0,None), ("2","2",2,None), (None,"1",1,None), ("0",None,0,None),
                ("2","0",None,"conflicting"), ("0","2",None,"conflicting"),
                ("0","error",None,"invalid"), ("?","0",None,"invalid"),
                ("0","",None,"invalid"), (None,None,None,"unconfirmed"),
            ):
                with self.subTest(direct=direct,reported=reported):
                    for parent,value in ((device,direct),(detail,reported)):
                        path = parent/"protection_type"
                        path.unlink(missing_ok=True)
                        if value is not None:
                            path.write_text(value+"\n")
                    row, = inventory(root)
                    self.assertEqual(protection_type(device,root,device),expected)
                    self.assertEqual(row.pi,expected)
                    raw = lambda v:int(v) if v and v.isdecimal() else None
                    self.assertEqual((row.device_pi,row.class_pi),(raw(direct),raw(reported)))
                    if reason:
                        self.assertIn(reason+" protection",describe(row))
                    self.assertNotIn("PASS",describe(row))
                    self.assertNotIn("FAIL",describe(row))

    def test_replacement_during_metadata_read_cannot_merge_units_or_hide_scsi_peer(self):
        import disktest.inventory as inv
        with TemporaryDirectory() as d:
            root = Path(d)
            node = simulate(root,dict(CASES[0],case=1,model="Old",pi_type=0),transport="sas")
            peer = simulate(root,dict(CASES[0],case=2,model="Unaffected",pi_type=0),transport="sas")
            old,new = root/"before",root/"after"
            (node/"device").rename(old)
            (node/"device").symlink_to(old)
            old_entry = root/"class/scsi_device/7:0:2:0"
            old_entry.mkdir(parents=True)
            (old/"type").write_text("0\n")
            (old_entry/"device").symlink_to(old)
            new.mkdir()
            (new/"model").write_text("New\n")
            (new/"rev").write_text("different\n")
            read = inv._attr
            def swap(path):
                value = read(path)
                if path==node/"device/model" and value=="Old":
                    (node/"device").unlink()
                    (node/"device").symlink_to(new)
                    (node/"diskseq").write_text("43\n")
                return value
            with patch.object(inv,"_attr",side_effect=swap):
                rows = inventory(root)
            self.assertEqual([r.name for r in rows],[node.name,peer.name,"scsi/7:0:2:0"])
            changed,normal,recovered = rows
            self.assertIn("attachment changed",describe(changed))
            self.assertIsNone(changed.firmware)
            self.assertIsNone(changed.model)
            self.assertIsNone(changed.instance)
            self.assertEqual((normal.model,recovered.model),("Unaffected","Old"))
            new_row,_,_ = inventory(root)
            self.assertEqual((new_row.model,new_row.firmware,new_row.instance),("New","different",43))

    def test_partial_class_scan_warns_in_json_and_plain_text_without_losing_supported_peer(self):
        from contextlib import redirect_stdout
        from datetime import datetime
        from io import StringIO
        from disktest import engine
        from disktest import inventory as inv

        with TemporaryDirectory() as d:
            root = Path(d)
            disk = simulate(root,dict(CASES[0],case=1,pi_type=0),transport="sas")
            (root/"class/scsi_device").mkdir()
            entries = Path.iterdir
            def inspect(path):
                if path==root/"class/scsi_device":
                    raise PermissionError("no independent SCSI scan")
                return entries(path)
            with patch.object(inv,"inventory",side_effect=lambda *args,**kw:inventory(root,**kw)), \
                    patch.object(Path,"iterdir",inspect):
                out = StringIO()
                with redirect_stdout(out):
                    self.assertEqual(engine.main(["--inventory","--json"]),0)
                data = json.loads(out.getvalue())
                row, = data["devices"]
                self.assertEqual(row["name"],disk.name)
                self.assertEqual(row["sectors_512"]*512,row["size"])
                self.assertEqual(row["source"],"class/block/"+disk.name)
                self.assertIn("scsi_device",data["warnings"][0])
                self.assertIsNotNone(datetime.fromisoformat(data["observed_at"]).utcoffset())
                out = StringIO()
                with redirect_stdout(out):
                    self.assertEqual(engine.main(["--inventory"]),0)
                self.assertIn("scsi_device",out.getvalue())
                self.assertIn(disk.name,out.getvalue())

    def test_scsi_class_must_belong_to_the_same_unit_through_both_protection_reads(self):
        from disktest import inventory as inv
        for attached in (False,True):
            for change in ("none","before","between","recreated","mode-link","type-link","missing-link"):
                with self.subTest(attached=attached,change=change), TemporaryDirectory() as d:
                    root = Path(d)
                    links = []
                    for index in (1,2):
                        node = simulate(root,dict(CASES[0],case=index,model="Drive"+str(index),pi_type=None),
                                        transport="sas")
                        unit = root/("0:0:%d:0"%index)
                        (node/"device").rename(unit)
                        (unit/"type").write_text("0\n")
                        entry = root/"class/scsi_device"/unit.name
                        entry.mkdir(parents=True)
                        (entry/"device").symlink_to(unit)
                        if attached or index==2:
                            (node/"device").symlink_to(unit)
                        else:
                            node.rename(root/"offline")
                        link = disk_class(root,unit)
                        (link/"protection_type").write_text("2\n" if index==1 else "0\n")
                        (link/"protection_mode").write_text("dif2\n" if index==1 else "dix0\n")
                        links.append(link)
                    first,second = links
                    moved = []
                    def switch():
                        first.unlink()
                        first.symlink_to(second.resolve())
                        moved.append(True)
                    if change=="before":
                        switch()
                    if change=="missing-link":
                        first.unlink()
                    if change in ("mode-link","type-link"):
                        key = "protection_"+change.split("-")[0]
                        (first/key).unlink()
                        (first/key).symlink_to(second/key)
                    original = inv._attr
                    def read(path):
                        answer = original(path)
                        if not moved and path.name=="protection_type" and answer=="2":
                            if change=="between":
                                switch()
                            elif change=="recreated":
                                local = first.resolve()
                                local.rename(root/"departed")
                                local.mkdir()
                                (local/"protection_type").write_text("0\n")
                                (local/"protection_mode").write_text("dix0\n")
                                moved.append(True)
                        return answer
                    with patch.object(inv,"_attr",side_effect=read):
                        rows = {row.model:row for row in inventory(root)}
                    self.assertEqual(bool(moved),change in ("before","between","recreated"))
                    self.assertEqual(set(rows),{"Drive1","Drive2"})
                    a,b = rows["Drive1"],rows["Drive2"]
                    self.assertEqual((b.pi,b.class_pi,b.protection_mode),(0,0,"dix0"))
                    if change=="none":
                        self.assertEqual((a.pi,a.class_pi,a.protection_mode),(2,2,"dif2"))
                    else:
                        self.assertEqual((a.pi,a.class_pi,a.protection_mode),(None,None,None))
                        self.assertIn("protection",describe(a))

    def test_opened_protection_file_must_match_even_when_the_original_link_returns(self):
        import os
        for attached in (True,False):
            for field in ("protection_type","protection_mode"):
                for transient in (True,False):
                    with self.subTest(attached=attached,field=field,swap=transient), TemporaryDirectory() as d:
                        root = Path(d)
                        unit = root/"1:0:1:0"
                        node = simulate(root,dict(CASES[0],case=1,model="Original",pi_type=None),transport="sas")
                        (node/"device").rename(unit)
                        (unit/"type").write_text("0\n")
                        entry = root/"class/scsi_device"/unit.name
                        entry.mkdir(parents=True)
                        (entry/"device").symlink_to(unit)
                        if attached:
                            (node/"device").symlink_to(unit)
                        else:
                            node.rename(root/"offline")
                        here = disk_class(root,unit)
                        other = disk_class(root,root/"2:0:1:0")
                        for directory,kind,mode in ((here,2,"dif2"),(other,0,"dix0")):
                            (directory/"protection_type").write_text("%d\n"%kind)
                            (directory/"protection_mode").write_text(mode+"\n")
                        original = Path.open
                        saved = root/"previous"
                        local = here.resolve()
                        before = here.lstat()
                        observed = []
                        def substitute(path,*args,**kwargs):
                            if path!=here/field:
                                return original(path,*args,**kwargs)
                            if transient:
                                here.rename(saved)
                                here.symlink_to(other.resolve())
                            try:
                                stream = original(path,*args,**kwargs)
                                observed.append(os.fstat(stream.fileno()).st_ino)
                                return stream
                            finally:
                                if transient:
                                    saved.replace(here)
                        with patch.object(Path,"open",substitute):
                            row, = inventory(root)
                        self.assertEqual(here.lstat().st_ino,before.st_ino)
                        self.assertEqual(observed,[((other if transient else local)/field).stat().st_ino])
                        self.assertEqual(row.model,"Original")
                        self.assertEqual((row.pi,row.protection_mode),(None,None) if transient else (2,"dif2"))

    def test_namespace_ids_belong_to_the_exported_parent_not_the_device_name(self):
        with TemporaryDirectory() as d:
            root = Path(d)
            parent = root/"devices/nvme0"
            parent.mkdir(parents=True)
            (parent/"subsystem").symlink_to(root/"class/nvme")
            (parent/"transport").write_text("pcie\n")
            (parent/"model").write_text("Sample controller\n")
            (parent/"firmware_rev").write_text("F1\n")
            values = ("7","19",None,"0","4294967295","4294967296","-1","7x","4294967294")
            for index,value in enumerate(values,1):
                row = dict(CASES[0],case=index,logical=4096 if index==2 else 512,physical=4096)
                node = simulate(root,row,transport="ignored").rename(root/"class/block"/("nvme0n%d"%index))
                (node/"device").rename(node/"previous")
                (node/"device").symlink_to(parent)
                if value is not None:
                    (node/"nsid").write_text(value+"\n")
            peer = simulate(root,dict(CASES[0],case=20),transport="sas")
            (peer/"nsid").write_text("7\n")
            with patch("os.open",side_effect=AssertionError("device open")), \
                    patch("subprocess.Popen",side_effect=AssertionError("subprocess")):
                scsi,*rows = inventory(root)
            self.assertIsNone(scsi.namespace_id)
            self.assertEqual([r.namespace_id for r in rows],[7,19,None,None,None,None,None,None,4294967294])
            self.assertEqual((rows[0].logical,rows[1].logical),(512,4096))
            for r in rows:
                self.assertEqual((r.protocol,r.namespace_parent,r.model,r.firmware),
                                 ("nvme","nvme0","Sample controller","F1"))
                if r.namespace_id is None:
                    self.assertIn("namespace ID unavailable",describe(r))
                else:
                    self.assertIn("NSID %d"%r.namespace_id,describe(r))

    def test_same_nsid_on_two_parents_and_a_changed_subsystem_namespace(self):
        from disktest import inventory as inv
        with TemporaryDirectory() as d:
            root = Path(d)
            for index,parent in enumerate(("nvme1","nvme-subsys2")):
                group = root/"devices"/parent
                group.mkdir(parents=True)
                kind = "nvme" if index==0 else "nvme-subsystem"
                (group/"subsystem").symlink_to(root/"class"/kind)
                node = simulate(root,dict(CASES[0],case=index),transport="ignored")
                (node/"device").rename(node/"previous")
                (node/"device").symlink_to(group)
                (node/"nsid").write_text("17\n")
            original = inv._attr
            def change(path):
                value = original(path)
                if path==node/"nsid" and value=="17":
                    path.write_text("23\n")
                return value
            first,second = inventory(root)
            self.assertEqual([(r.namespace_parent,r.namespace_id) for r in (first,second)],
                             [("nvme1",17),("nvme-subsys2",17)])
            with patch.object(inv,"_attr",side_effect=change):
                stable,changed = inventory(root)
            self.assertEqual(stable,first)
            self.assertIsNone(changed.namespace_id)
            self.assertIsNone(changed.size)
            self.assertIn("attachment changed",describe(changed))
            self.assertEqual(inventory(root)[1].namespace_id,23)
