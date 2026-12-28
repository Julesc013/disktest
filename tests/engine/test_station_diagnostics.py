"""W14-01/03/04 A09/A12/A13/A19. Real intake with disposable device responses."""
from contextlib import contextmanager
from io import StringIO, BytesIO
from unittest import TestCase
from unittest.mock import patch
import ctypes
import errno

from disktest import linux_station, sas_order, sas_wire, workshop
from disktest.report import export_prefix, verify_saved_report
from disktest.controls import Command
from disktest.execution import control
from disktest.procedure import EXTENDED_SELF_TEST, SHORT_SELF_TEST
from disktest.simulation.direct_fixture import page, entry
from .test_station_picker import private_station
from .test_sas_link import HBA
from .test_direct_order import prepare, run


CONTROL = bytes.fromhex("0012000000000000 8a0a0000000000000000 3840")
SUPPORT = bytes.fromhex("00030006 1df700ffff07")


@contextmanager
def order(*, control=CONTROL, support=SUPPORT, changed=False, medium=False, signals=(), second=None):
    with private_station() as (_,root,image,_):
        opened = []
        signals = list(signals)
        calls = []
        initial = sas_wire._submit

        def submit(fd,header):
            command = ctypes.string_at(header.cmdp,header.cmd_len)
            calls.append(command.hex())
            if command[0]==0x1d:
                assert command in (bytes.fromhex("1d4000000000"), bytes.fromhex("1d2000000000"))
                assert not opened and header.dxfer_direction == -1 and not header.dxfer_len
                opened.append(command[1] >> 5)
                return 0
            if command[0]==3 and opened and signals:
                data = signals.pop(0)
            elif command[0]==0xa3:
                data = support
            elif command[:3]==bytes.fromhex("5a080a"):
                data = control
                if changed and calls.count(command.hex()) > 1:
                    data = data[:-2] + bytes(2)
            elif command[:3]==bytes.fromhex("4d0050") and opened:
                code = opened[0]
                ordinal = calls[calls.index(("1d%02x00000000" % (code<<5)))+1:].count(command.hex())
                if ordinal == 1:
                    data = page(entry(15,code=code,hours=0))
                elif ordinal == 2 and second is not None:
                    data = second
                elif medium:
                    data = page(entry(7,code=code,address=2,sense=(3,17,0)))
                else:
                    data = page(entry(0,code=code))
            else:
                return initial(fd,header)
            assert len(data)<=header.dxfer_len
            ctypes.memmove(header.dxferp,data,len(data))
            header.resid = header.dxfer_len-len(data)
            return 0

        class FileGuard:
            def check(self):
                pass

        with patch.object(linux_station,"_protect_devices",return_value=FileGuard()), \
                patch.object(sas_wire,"_submit",submit):
            workshop.LEASES.mkdir(mode=0o700,exist_ok=True)
            policy = workshop.LEASES/"initiators"
            policy.write_text("naa."+HBA+"\n")
            policy.chmod(0o600)
            host = workshop.Workshop(root/"records",dedicated=True)
            row,station = host.select(host.refresh(),1)
            with sas_order.acquire_native(row,root/"leases",host.records,station=station) as provider:
                yield provider,image,opened,calls


class StationDiagnostics(TestCase):
    def test_live_offer_and_one_completed_extended_test_instead_of_surface(self):
        with order() as (provider,image,opened,calls):
            self.assertIn("smart",provider.workloads)
            self.assertTrue(provider.drive.target.short_self_test_supported)
            self.assertEqual(opened,[])
            s = run(provider,prepare(provider,"smart"))
            self.assertEqual((s.decision().grade,opened),("PASS",[2]))
            self.assertLess(s.proofs[EXTENDED_SELF_TEST],s.proofs["post"])
            self.assertNotIn(SHORT_SELF_TEST,s.proofs)
            self.assertGreaterEqual(calls.count("a30c011d00000000000a0000"),2)
            self.assertEqual(image.read_bytes(),b"\xa5"*512+bytes(31*512))

    def test_complete_first_parameter_of_an_incomplete_smart_history_is_not_erased(self):
        failed = page(entry(7,code=2,address=2,sense=(3,17,0)))
        progress = page(entry(15,code=2,hours=0,address=2,sense=(3,17,0)))
        foreign = page(entry(15,code=1,hours=0))
        clean = page(entry(0,code=2))
        for second,medium,expected in (
                (failed[:24],False,None),(failed[:-1],False,None),(failed[:-1]+b"X",False,None),
                (progress[:-1],False,None),(foreign[:-1],False,None),
                (clean[:-1],False,"PASS"),(clean[:4],False,"PASS"),
                (failed[:24],True,"FAIL"),(progress[:-1],True,"FAIL")):
            with self.subTest(head=second[:24],size=len(second),medium=medium), order(
                    second=second,medium=medium) as (provider,_,opened,_):
                from .test_health_gaps import finish
                ui = prepare(provider,"smart")
                s = provider.start(ui,ui.preview)
                attempts,report = finish(self,provider,s,limit=16)
                self.assertEqual(opened,[2])
                if not s.lost:
                    self.assertIsNotNone(report,(attempts,s.decision()))
                self.assertEqual(s.decision().grade,expected)
                self.assertIsNone(s.active)
                if expected:
                    self.assertIn("post",s.proofs)

    def test_failure_survives_final_health_and_independent_report(self):
        with order(medium=True) as (provider,image,opened,_):
            s = run(provider,prepare(provider,"smart"))
            self.assertEqual((s.decision().grade,opened),("FAIL",[2]))
            self.assertIn("post",s.proofs)
            self.assertTrue(control(s,Command.EXIT))
            output = StringIO()
            export_prefix(provider.recorder.directory,s.journal_witness,output,native=provider.recorder)
            self.assertIn("Result  FAIL",output.getvalue())
            verify_saved_report(provider.recorder.directory,BytesIO(output.getvalue().encode()))

    def test_only_positive_self_test_activity_can_precede_a_clean_terminal_observation(self):
        from .test_sas_sense import fixed, descriptor
        active = fixed(0x70,2,4,9,info=0,progress=1700)
        for response in (active,descriptor(key=2,asc=4,ascq=9),fixed(),fixed(key=4,asc=68),b""):
            with self.subTest(sense=response),order(signals=(response,)) as (provider,image,opened,_):
                s = run(provider,prepare(provider,"smart"))
                self.assertEqual(opened,[2])
                if response in (active,descriptor(key=2,asc=4,ascq=9)):
                    self.assertEqual(s.decision().grade,"PASS")
                else:
                    self.assertTrue(s.lost)
                    self.assertIsNone(s.decision().grade)
                    self.assertNotIn(EXTENDED_SELF_TEST,s.proofs)
                    # The reviewed sample precedes the extended step.
                    self.assertEqual(image.read_bytes(),b"\xa5"*512+bytes(31*512))
                    output = StringIO()
                    export_prefix(provider.recorder.directory,s.journal_witness,output,native=provider.recorder)
                    verify_saved_report(provider.recorder.directory,BytesIO(output.getvalue().encode()),incomplete=True)

    def test_explicit_short_test_preserves_the_selected_read(self):
        with order() as (provider,image,opened,_):
            ui = prepare(provider,"read")
            ui.edit(short_self_test=True)
            s = run(provider,ui)
            self.assertEqual((s.decision().grade,opened),("PASS",[1]))
            self.assertIn(SHORT_SELF_TEST,s.proofs)
            self.assertNotIn(EXTENDED_SELF_TEST,s.proofs)
            self.assertIn("read",s.proofs)
            self.assertIn("post",s.proofs)

    def test_changed_capability_cannot_start_the_selected_test(self):
        with order(changed=True) as (provider,_,opened,calls):
            self.assertIn("smart",provider.workloads)
            s=run(provider,prepare(provider,"smart"))
            self.assertNotEqual(s.decision().grade,"PASS")
            self.assertTrue(s.lost)
            self.assertEqual(calls.count("5a080a00000000001400"),2)
            self.assertEqual(opened,[])

    def test_positive_non_support_of_optional_probe_keeps_read_but_never_makes_an_offer(self):
        observe = sas_wire._observe
        for error in (errno.EOPNOTSUPP,errno.ENOTTY,errno.ETIMEDOUT,errno.EIO):
            def probe(owner,name,*args,**kw):
                if name=="diagnostic-support":
                    raise OSError(error,"optional probe")
                return observe(owner,name,*args,**kw)
            with self.subTest(error=error),patch.object(sas_wire,"_observe",probe):
                if error in (errno.ETIMEDOUT,errno.EIO):
                    with self.assertRaises(OSError), order():
                        self.fail("uncertain transport reached approval")
                    continue
                with order() as (provider,image,opened,calls):
                    self.assertNotIn("smart",provider.workloads)
                    self.assertIn("write",provider.workloads)
                    self.assertEqual(run(provider,prepare(provider,"read")).decision().grade,"PASS")
                    self.assertFalse(opened)

    def test_invalid_control_or_nonstandard_support_leaves_host_work_available(self):
        for control,support in ((CONTROL[:-1],SUPPORT),(CONTROL[:-2]+bytes(2),SUPPORT),
                                (CONTROL,SUPPORT[:1]+b"\x05"+SUPPORT[2:]),
                                (CONTROL,SUPPORT[:5]+b"\x04"+SUPPORT[6:]),
                                (CONTROL,SUPPORT[:-1]),(CONTROL,b"")):
            with self.subTest(control=control,support=support), order(control=control,support=support) as test:
                provider,_,opened,_ = test
                self.assertNotIn("smart",provider.workloads)
                self.assertFalse(provider.drive.target.short_self_test_supported)
                self.assertIn("write",provider.workloads)
                self.assertEqual(run(provider,prepare(provider,"read")).decision().grade,"PASS")
                self.assertFalse(opened)
