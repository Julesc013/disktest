"""A01/A02/A17–20. Fulfil or retire a sampled mismatch exactly once."""
from unittest import TestCase
from unittest.mock import patch
import errno
import json
import os

from disktest import sas_order, workshop
from disktest.controls import Command
from disktest.execution import control
from .test_direct_order import prepare, step
from .test_health_gaps import finish
from .test_station_picker import private_station
from .test_ocp_spare import station


class SampleRecovery(TestCase):
    def exercise(self, mode, fault, *, tail=False, solid=False, reopen=None, after=2):
        with (station() if solid else private_station()) as (host,root,image,_):
            row,selected = host.select(host.refresh(),1)
            with sas_order.acquire_native(row,root/"leases",host.records,station=selected) as order:
                ui = prepare(order,mode,tail=tail)
                session = order.start(ui,ui.preview)
                read,write = os.preadv,os.pwritev
                reads,writes = [],[]
                def observe(fd,buffers,offset):
                    if session.active and session.active.action.method=="write":
                        writes.append((offset,sum(map(len,buffers))))
                    return write(fd,buffers,offset)
                def returned(fd,buffers,offset):
                    n = read(fd,buffers,offset)
                    if session.active and session.active.action.method=="compare":
                        reads.append(offset)
                        if len(reads)==1 or fault=="persistent":
                            if fault=="eio":
                                raise OSError(errno.EIO,"host read failed")
                            buffers[0][17] ^= 255
                    return n

                with patch.object(os,"preadv",returned), patch.object(os,"pwritev",observe):
                    before = []
                    if reopen:
                        for _ in range(20):
                            method = session.choose(session.clock).method
                            if method==reopen and len(writes)==after:
                                break
                            before.append(step(order,session))
                        self.assertEqual(method,reopen)
                        self.assertTrue(control(session,Command.END))
                        for _ in range(8):
                            if session.choose(session.clock).method=="review":
                                break
                            before.append(step(order,session))
                        self.assertTrue(control(session,Command.REOPEN))
                        session.approve_reopen(session.preview_reopen())
                    actions, report = finish(self,order,session,limit=24)
                    self.assertEqual(actions["post"],1)
                    actions.update(before)
                self.assertIsNotNone(report,(actions,session.decision()))
                self.assertIn("post",session.proofs)
                self.assertEqual(writes,[(0,512)]+([(31*512,512)] if tail else
                                                    [] if fault=="eio" else [(0,512)]))
                self.assertEqual(session.journal.history.sample_bytes,512*len(writes))
                self.assertEqual(session.journal.history.retry_bytes,0)
                if mode=="read":
                    self.assertEqual(actions["read"],1)
                self.assertEqual(actions["flush"],len(writes)+int(mode=="write"))
                if fault=="persistent" or tail:
                    self.assertIn("Result  No grade",report)
                    self.assertIsNone(session.decision().grade)
                    self.assertIn("comparison",session.concerns)
                    self.assertEqual(reads,[0,31*512] if tail else [0,0])
                else:
                    self.assertEqual(reads,[0,0])
                    self.assertIn("Result  PASS",report)
                    self.assertNotIn("comparison",session.concerns)
                    self.assertEqual("comparison" in session.resolutions, fault!="eio")
                self.assertEqual(image.read_bytes(),bytes(32*512) if mode=="write" else
                                 b"\xa5"*512 + bytes(30*512) + (b"\x5a" if tail else b"\0")*512)

    def test_repeat_one_exact_sample_only_after_a_real_mismatch(self):
        for mode,solid in (("write",False),("read",False),("read",True)):
            for failure in ("once","persistent","eio"):
                with self.subTest(mode=mode,solid=solid,failure=failure):
                    self.exercise(mode,failure,solid=solid)

    def test_same_approval_reopen_after_repeat(self):
        for stage in ("flush","compare"):
            for after in (1,2):
                with self.subTest(stage=stage,after=after):
                    self.exercise("read","once",reopen=stage,after=after)

    def test_reserved_tail_cannot_be_spent_on_the_first_block(self):
        for mode in ("read","write"):
            with self.subTest(mode=mode):
                self.exercise(mode,"once",tail=True)

    def test_zero_recovery_uses_the_same_bounded_readback_rule_as_verify(self):
        template = json.loads(workshop._TEMPLATE)
        template["settlement"] = dict(base_bytes=8192,windows_per_pass=128)
        for fault in ("once","persistent","eio","mixed"):
            with self.subTest(fault=fault), patch.object(workshop,"_TEMPLATE",json.dumps(template)):
                self.zero_recovery(fault)

    def zero_recovery(self, fault):
        with private_station(blocks=64) as (host,root,image,_):
            row,selected = host.select(host.refresh(),1)
            with sas_order.acquire_native(row,root/"leases",host.records,station=selected) as order:
                ui = prepare(order,"write",tail=fault=="mixed")
                s = order.start(ui,ui.preview)
                read,write = os.preadv,os.pwritev
                reads,writes = [],[]
                def interrupt(fd,data,offset):
                    if s.active.action.method=="zero":
                        writes.append((offset,sum(map(len,data)),s.active.retry))
                        if len(writes)==2:
                            raise OSError(errno.EIO,"second zero window interrupted")
                    return write(fd,data,offset)
                def returned(fd,data,offset):
                    n = read(fd,data,offset)
                    if s.active.action.method=="compare" and fault=="mixed" and not offset:
                        data[0][17] ^= 255
                    if s.active.action.method=="readback":
                        reads.append(offset)
                        if len(reads)==1 or (fault in ("persistent","mixed") and not offset):
                            if fault=="eio":
                                raise OSError(errno.EIO,"missing comparison")
                            data[0][17] ^= 255
                    return n
                with patch.object(os,"preadv",returned),patch.object(os,"pwritev",interrupt):
                    actions,report = finish(self,order,s)
                self.assertIsNotNone(report,(actions,s.decision()))
                self.assertIn("post",s.proofs)
                self.assertEqual(image.read_bytes(),bytes(64*512))
                self.assertEqual([v[:2] for v in writes if v[2]],
                                 [(8192,8192)]+([] if fault in ("eio","mixed") else [(0,512)]))
                self.assertEqual(s.surface.coverage.count("persisted"),64)
                self.assertEqual(s.surface.coverage.count("compared"),64-(fault in ("persistent","mixed")))
                self.assertIn("Result  "+("No grade" if fault in ("persistent","mixed") else "PASS"),report)

    def test_unresolved_sample_cannot_suppress_an_ordered_smart_result(self):
        from .test_station_diagnostics import order
        from disktest.procedure import EXTENDED_SELF_TEST
        for medium in (False,True):
            with self.subTest(medium=medium),order(medium=medium) as (provider,_,opened,_):
                ui = prepare(provider,"smart",tail=True)
                s = provider.start(ui,ui.preview)
                read = os.preadv
                def returned(fd,data,offset):
                    n = read(fd,data,offset)
                    if s.active.action.method=="compare" and offset==0:
                        data[0][17] ^= 255
                    return n
                with patch.object(os,"preadv",returned):
                    actions,report = finish(self,provider,s)
                self.assertEqual(opened,[2])
                self.assertEqual(actions[EXTENDED_SELF_TEST],1)
                self.assertIn("comparison",s.concerns)
                self.assertIn("post",s.proofs)
                self.assertIn("Result  "+("FAIL" if medium else "No grade"),report)

    def test_failed_flush_and_changed_contents_need_a_barrier_before_any_rewrite(self):
        with private_station() as (host,root,image,_):
            row,selected = host.select(host.refresh(),1)
            with sas_order.acquire_native(row,root/"leases",host.records,station=selected) as provider:
                ui = prepare(provider,"read")
                s = provider.start(ui,ui.preview)
                write,sync = os.pwritev,os.fsync
                events = []
                def changed(fd,data,offset):
                    events.append("write")
                    if len(events)==1:
                        data[0][30] ^= 127
                        try:
                            return write(fd,data,offset)
                        finally:
                            data[0][30] ^= 127
                    return write(fd,data,offset)
                def barrier(fd):
                    if os.path.samestat(os.fstat(fd),image.stat()):
                        events.append("flush")
                        if events.count("flush")==1:
                            raise OSError(errno.EIO,"uncertain barrier")
                    return sync(fd)
                with patch.object(os,"fsync",barrier),patch.object(os,"pwritev",changed):
                    actions,report = finish(self,provider,s)
                self.assertIsNotNone(report,(actions,s.decision()))
                self.assertEqual(events,["write","flush","flush","write","flush"])
                self.assertEqual((actions["probe"],actions["compare"]),(1,2))
                self.assertEqual(image.read_bytes(),b"\xa5"*512+bytes(31*512))
                self.assertEqual(s.decision().grade,"PASS")
