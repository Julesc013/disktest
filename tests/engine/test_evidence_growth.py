"""W14-03/05 · A14/A21/A28. Reserve actual storage, independent of drive capacity."""
import errno
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import patch

from disktest import evidence
from .test_segments import dispatch
from .test_station_picker import bench


class LargeOrders(TestCase):
    def test_one_hundred_tb_has_no_descriptor_per_mib_or_assumed_free_space(self):
        with bench() as (host,root,disk,image,phy):
            (disk/"size").write_text(str(100_000_000_000_000//512)+"\n")
            row, station = host.select(host.refresh(),1)
            # Retain the original worst-case projection as a separate check.
            # Read admission no longer buys space for two Verify passes.
            from .test_capacity import preview
            p = preview(row,station,"verify")
            needed = evidence.reservation_bytes(p.procedure.evidence_records(
                p.target.blocks,p.surface,station.checkpoint//p.target.logical))
            self.assertLess(station.evidence_bytes,needed)
            original = evidence.reservation_bytes(p.procedure.evidence_records(
                p.target.blocks,p.surface,(1<<30)//p.target.logical))
            self.assertGreater(original,256<<20)
            self.assertLess(original,512<<20)
            self.assertEqual(station.checkpoint,32<<30)
            self.assertEqual(needed,12_184_384)
            self.assertLess(needed,original//30)
            with TemporaryDirectory() as where:
                space = SimpleNamespace(f_frsize=4096,f_bavail=(needed+4095)//4096)
                with patch("os.fstatvfs", return_value=space):
                    evidence.check_storage(where,needed,0)
                    with self.assertRaises(PermissionError):
                        evidence.check_storage(where,needed,1)
                self.assertFalse(list(Path(where).iterdir()))

    def test_growth_only_for_an_explicitly_reserved_single_file(self):
        with TemporaryDirectory() as where:
            for reserve, segments in ((False,1),(True,2)):
                with self.assertRaises(ValueError), evidence.new_journal(
                        where,limit=8192,segments=segments,reserve=reserve,grow=True):
                    self.fail("unreserved or ambiguous growing journal")
            with evidence.new_journal(where,limit=8192,reserve=True,grow=True) as store:
                for i in range(1,2601):
                    final = dispatch(store,i)
                store.require_reservation(where)
                self.assertGreater(final.end,1<<20)
                self.assertFalse(store._future)
                self.assertEqual(len(list(Path(where).iterdir())),1)
            state = evidence.replay(where,final,collect=False)
            self.assertTrue(state.verified,state.problem)
            self.assertEqual(state.history.last.ticket,2600)

    def test_failed_extension_and_same_length_change_never_acknowledge_another_intent(self):
        for attack in ("full","changed"):
            with self.subTest(attack=attack), TemporaryDirectory() as where, evidence.new_journal(
                    where,limit=4096,reserve=True,grow=True) as store:
                first = dispatch(store,1)
                allocate = evidence._allocate
                def extend(fd, size):
                    if attack=="full":
                        raise OSError(errno.ENOSPC,"simulated full storage")
                    allocate(fd, size)
                    with open(Path(where)/evidence.EVIDENCE_NAME,"r+b") as stream:
                        stream.write(b"!")

                with patch.object(evidence,"_allocate",side_effect=extend) as expansion:
                    with self.assertRaises(evidence.JournalUncertain):
                        for i in range(2,20):
                            dispatch(store,i)
                    expansion.assert_called_once()
                self.assertFalse(store.history.outstanding)
                self.assertEqual(evidence.replay(where,first,collect=False).verified, attack=="full")
                with self.assertRaises(evidence.JournalUncertain):
                    dispatch(store,21)


class NativeGrowth(TestCase):
    def test_an_initial_projection_is_no_poll_or_total_history_limit(self):
        from disktest import sas_record
        from .test_direct_order import trial, prepare, run
        self.assertGreater(sas_record.native_reservation(2*65537),sas_record.native_reservation(2*65536))
        with patch.object(sas_record,"_LIMIT",4096), trial() as (order, image, root, *_):
            recorder = order.recorder
            session = run(order,prepare(order,"verify",tail=True))
            self.assertTrue(session.decision().complete)
            self.assertGreater(recorder.size,4096)
            self.assertGreaterEqual(recorder.limit,recorder.size)
            self.assertEqual(recorder.size,(root/"sas.jsonl").stat().st_size)
            recorder.verify()

    def test_growth_verifies_preceding_responses_and_refuses_a_failed_reservation(self):
        from disktest import sas_record
        for attack in ("full","changed","partial-edited"):
            with self.subTest(attack=attack), TemporaryDirectory() as where, \
                    sas_record.new_record(where,"a"*32,reserve=True) as stream:
                stream.record(None,(),None)
                path = Path(where)/"sas.jsonl"
                original = path.read_bytes()
                stream.limit = len(original)
                allocate = sas_record._allocate
                def extend(fd,size):
                    if attack == "full":
                        raise OSError(errno.ENOSPC,"full")
                    allocate(fd,size)
                    with path.open("r+b") as changed:
                        changed.write(b"!")
                    if attack == "partial-edited":
                        raise OSError(errno.ENOSPC,"partial allocation")
                with patch.object(sas_record,"_allocate",side_effect=extend) as call:
                    with self.assertRaises(OSError):
                        stream.record(None,(),None)
                    call.assert_called_once()
                self.assertEqual(path.stat().st_size,len(original))
                self.assertEqual(stream.size,len(original))
                if attack != "full":
                    with self.assertRaises(PermissionError):
                        stream.check()
                else:
                    self.assertEqual(path.read_bytes(),original)


class ObservationLoss(TestCase):
    def check_loss(self, order, session):
        from io import BytesIO, StringIO
        from disktest.report import export_prefix, verify_saved_report
        self.assertIsNone(session.active)
        self.assertTrue(session.lost)
        self.assertIsNone(session.decision().grade)
        self.assertNotIn(session.choose(session.clock).method,("zero","pattern","write","read"))
        text = StringIO()
        root = order.recorder.directory
        export_prefix(root,session.journal_witness,text,native=order.recorder)
        body = text.getvalue().encode()
        verify_saved_report(root,BytesIO(body),incomplete=True)
        with self.assertRaises(ValueError):
            verify_saved_report(root,BytesIO(body))

    def test_full_store_at_baseline_and_post_cannot_strand_a_worker(self):
        from disktest import sas_record
        from .test_linux_station import connected,prepare,run
        for size, stage in ((4096,"baseline"),(6144,"post"),(8192,None)):
            with self.subTest(stage=stage), patch.object(sas_record,"_LIMIT",size), connected() as args:
                order, image, *_ = args
                ui = prepare(order,"verify")
                with patch.object(sas_record,"_allocate",side_effect=OSError(errno.ENOSPC,"full")) as grow:
                    s = run(order,ui)
                    self.assertEqual(grow.called,stage is not None)
                if stage:
                    self.check_loss(order,s)
                    recorded = evidence.replay(order.recorder.directory,s.journal_witness).synced
                    self.assertEqual(any(isinstance(row,evidence.Review) and row.method == "baseline"
                                         for row in recorded),stage=="post")
                    self.assertNotIn("post",s.proofs)
                    self.assertEqual(any(image.read_bytes()),stage=="post")
                else:
                    self.assertTrue(s.decision().complete)

    def test_path_observation_storage_failure_withdraws_its_claim(self):
        from .test_direct_order import trial, prepare, step, reply
        with trial() as (order, image, root, external, pages, *_):
            ui = prepare(order,"read")
            session = order.start(ui,ui.preview)
            step(order,session)
            data = pages["non-medium"].payload
            pages["non-medium"] = reply("non-medium",data[:-1]+bytes([11]))
            for _ in range(14):
                if session.choose(0).method == "path":
                    break
                step(order,session)
            self.assertEqual(session.counter_change,(10,11))
            with patch.object(order.recorder,"record",side_effect=OSError(errno.ENOSPC,"full")):
                self.assertEqual(step(order,session),"path")
            self.check_loss(order,session)
