"""W14-01/02/04 A02/A07/A12/A18/A19. No telemetry acquired from a physical device."""
from contextlib import contextmanager
import ctypes
import json
from io import BytesIO, StringIO
from unittest import TestCase
from unittest.mock import patch

from disktest import linux_station, sas_order, sas_wire, workshop
from disktest.controls import Command
from disktest.execution import control
from disktest.report import export_prefix, verify_saved_report
from .test_direct_order import prepare, run
from .test_sas_link import HBA
from .test_station_picker import private_station

SUPPORTED = bytes.fromhex("00000005008083b1df")
VPD = bytes.fromhex("00df003c 1011")+bytes(42)+bytes.fromhex("b54a4062c5e835b34e4713942a83efc0")
HEADER = bytes.fromhex("e3f9f6791cd116b62e423334c0f2daf5")


def field(code, value):
    return code.to_bytes(2,"little")+bytes.fromhex("010012000200")+value.to_bytes(8,"little")


def status(stamp=24, available=91, *, extra=b""):
    # SPC header, OCP header, then a Dword-indexed statistic area in Data Set A.
    body = bytearray(65*512)
    body[4:8] = bytes.fromhex("00001234")
    body[8:14] = bytes.fromhex("004000410041")
    body[382] = 1
    body[512:516] = bytes.fromhex("01000100")
    body[520:526] = stamp.to_bytes(6,"little")
    body[526:528] = b"\x19\x00"
    body[528:544] = HEADER
    body[546:554] = b"    E007"
    area = field(0x2005,100-available)+field(0x2006,available)+extra
    body[622:630] = (128).to_bytes(8,"little")
    body[630:638] = (len(area)//4).to_bytes(8,"little")
    body[1024:1024+len(area)] = area
    return bytes(body)


@contextmanager
def station(*, vpd=VPD, advance=True, available=91):
    with private_station() as (_,root,image,opened):
        node = root/"devices/sda"
        (node/"queue/rotational").write_text("0\n")
        (node/"device/vpd_pg0").write_bytes(SUPPORTED)
        workshop.LEASES.mkdir(mode=0o700,exist_ok=True)
        policy = workshop.LEASES/"initiators"
        policy.write_text("naa."+HBA+"\n")
        policy.chmod(0o600)
        host = workshop.Workshop(root/"records",dedicated=True)
        calls = []
        initial = sas_wire._submit
        def submit(fd,h):
            cmd = ctypes.string_at(h.cmdp,h.cmd_len)
            calls.append(cmd.hex())
            if cmd.hex()=="12010000ff00":
                data = SUPPORTED
            elif cmd.hex()=="1201df004000":
                data = vpd
            elif cmd.hex()=="3c1c1000000000820000":
                data = status(100+len(calls) if advance else 30,available)
            elif cmd.hex()=="1201b100ff00":
                data = bytes.fromhex("00b1003c0001")+bytes(58)
            elif cmd[:3].hex()=="4d0040":
                data = bytes.fromhex("000000080002030506101118")
            elif cmd[:3].hex()=="4d0051":
                data = bytes.fromhex("110000080001030400000032")
            else:
                return initial(fd,h)
            assert h.dxfer_direction==-3 and len(data)<=h.dxfer_len
            ctypes.memmove(h.dxferp,data,len(data))
            h.resid = h.dxfer_len-len(data)
            return 0
        with patch.object(linux_station,"_protect_devices"),patch.object(sas_wire,"_submit",submit):
            yield host,root,image,calls


class Spare(TestCase):
    def test_real_picker_and_held_reader_keep_spare_distinct_from_endurance(self):
        with station() as (host,root,image,calls):
            view = host.refresh()
            self.assertEqual(len(view.rows),1,view.excluded)
            self.assertFalse(calls)
            row,resolved = host.select(view,1)
            with sas_order.acquire_native(row,root/"leases",host.records,station=resolved) as order:
                self.assertEqual(set(order.workloads),{"auto","read"})
                s = run(order,prepare(order,"auto"))
                self.assertEqual((s.plan.surface,s.decision().grade),("read","PASS"))
                self.assertEqual((s.baseline.life_used,s.baseline.spare),(50,91))
                self.assertTrue(control(s,Command.EXIT))
                text = StringIO()
                export_prefix(order.recorder.directory,s.journal_witness,text,native=order.recorder)
                verify_saved_report(order.recorder.directory,BytesIO(text.getvalue().encode()))
                batches = [json.loads(line) for line in (order.recorder.directory/"sas.jsonl").read_text().splitlines()]
                readings = [b["spare"] for b in batches if "spare" in b]
                self.assertGreaterEqual(len(readings),3)
                self.assertEqual(len(readings),len(set(item["evidence"] for item in readings)))
                self.assertEqual(image.read_bytes(),b"\xa5"*512+bytes(31*512))

    def test_outer_header_reason_clock_and_hint_are_part_of_the_reading(self):
        from disktest.sas_spare import decode

        def read(stamp, *edits):
            data = bytearray(status(stamp))
            for index,value in edits:
                data[index:index+len(value)] = value
            return decode(bytes(data),"E007")

        old = read(20)
        self.assertTrue(read(21,(14,bytes.fromhex("00000043"))).follows(old))
        self.assertEqual(read(21,(526,b"\x1a")).percentage,91)
        self.assertFalse(read(21,(526,b"\x1a")).follows(old))
        self.assertFalse(read(21,(7,b"\x35")).follows(old))
        reason = ((458,b"\x04"),(384,b"prior error"))
        self.assertTrue(read(21,*reason).follows(read(20,*reason)))
        self.assertFalse(read(21,*reason).follows(old))
        for offset,value in ((0,bytes(512)),(0,b"\xff"*512),(0,b"\x01"),(4,bytes(4)),(4,b"\x01"),
                             (8,b"\x00\x3f"),(10,b"\x00\x40"),(13,b"\x40"),(17,b"\x40"),
                             (19,b"\x01"),(382,b"\x00"),(382,b"\x02"),(383,b"\x01"),(383,b"\xff"),
                             (458,b"\x10"),(477,b"\x01"),
                             (526,b"\x18"),(526,b"\x1b"),(1028,b"\x02"),(1044,b"\x02")):
            with self.subTest(offset=offset,size=len(value)),self.assertRaises(ValueError):
                read(21,(offset,value))

    def test_retained_gauge_must_match_both_intake_and_review(self):
        from dataclasses import replace
        from disktest.evidence import replay
        from disktest.records import Preview, Review
        from disktest.sas_record import verify_record

        with station() as (host,root,image,calls):
            row,resolved = host.select(host.refresh(),1)
            with sas_order.acquire_native(row,root/"leases",host.records,station=resolved) as order:
                s=run(order,prepare(order,"read"))
                self.assertEqual(s.decision().grade,"PASS")
                self.assertTrue(control(s,Command.EXIT))
                directory = order.recorder.directory
                rows = replay(directory,s.journal_witness).synced
                for changed in rows:
                    if type(changed) not in (Preview,Review) or changed.health is None:
                        continue
                    with self.subTest(step=getattr(changed,"method","intake")),self.assertRaisesRegex(ValueError,"spare"),verify_record(directory) as stream:
                        for item in rows:
                            if item is changed:
                                item = replace(item,health=replace(item.health,spare=9))
                            stream[0](item)

    def test_mapped_health_cannot_hide_a_depleted_live_pool(self):
        from disktest.sas_capture import Reading
        original = status
        seen = []
        def depleted(stamp,available):
            seen.append(stamp)
            return original(stamp,91 if len(seen)==1 else 9)
        with patch(__name__+".status",depleted),station() as (host,root,image,calls):
            row,resolved = host.select(host.refresh(),1)
            with sas_order.acquire_native(row,root/"leases",host.records,station=resolved) as order, \
                    patch.object(Reading,"spare_value",return_value=91):
                s = run(order,prepare(order,"auto"))
                self.assertGreaterEqual(len(seen),2)
                self.assertIsNone(s.decision().grade)
                self.assertFalse(any(image.read_bytes()))

    def test_foreign_df_page_does_not_issue_read_buffer_or_touch_the_image(self):
        with station(vpd=VPD[:-1]+b"X") as (host,root,image,calls):
            row,resolved = host.select(host.refresh(),1)
            with self.assertRaises((ValueError,PermissionError)), \
                    sas_order.acquire_native(row,root/"leases",host.records,station=resolved):
                self.fail("unknown telemetry reached intake")
            self.assertNotIn("3c1c1000000000820000",calls)
            self.assertFalse(any(image.read_bytes()))

    def test_stale_status_or_depleted_spares_cannot_clear_admission(self):
        for options in (dict(advance=False),dict(available=9)):
            with self.subTest(options=options), station(**options) as (host,root,image,calls):
                row,resolved = host.select(host.refresh(),1)
                with sas_order.acquire_native(row,root/"leases",host.records,station=resolved) as order:
                    s = run(order,prepare(order,"auto"))
                    self.assertIsNone(s.decision().grade)
                    if options.get("advance") is False:
                        self.assertTrue(s.lost)
                    else:
                        self.assertIn("early-wear",s.concerns)
                    self.assertFalse(any(image.read_bytes()))

    def test_replay_binds_raw_counts_to_the_gauge_and_firmware(self):
        from hashlib import sha256
        from disktest.sas_spare import replay
        raw = VPD+status()
        digest = sha256(raw).hexdigest()
        self.assertEqual(replay(raw.hex(),digest,91,"E007").percentage,91)
        for args in ((raw.hex(),digest,9,"E007"), (raw.hex(),digest,91,"E008"),
                     ((VPD+status(250)).hex(),digest,91,"E007")):
            with self.assertRaises(ValueError):
                replay(*args)

    def test_truncated_range_duplicate_statistic_and_wrong_data_type_are_not_spare(self):
        from disktest.sas_spare import decode
        self.assertEqual(decode(status(),"E007").percentage,91)
        for location in (514,526,533,553,622,628,630,1026,1027,1028,1030):
            bad = bytearray(status())
            bad[location] = 255
            with self.subTest(location=location),self.assertRaises(ValueError):
                decode(bytes(bad),"E007")
        for bad in (status()[:-1],status(extra=field(0x2005,7)),status(extra=bytes(4))):
            with self.assertRaises(ValueError):
                decode(bad,"E007")
