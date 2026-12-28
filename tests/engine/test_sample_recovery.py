"""A01/A02/A17–20. Fulfil or retire a sampled mismatch exactly once."""
from unittest import TestCase
from unittest.mock import patch
import errno
import os

from disktest import sas_order
from .test_direct_order import prepare
from .test_health_gaps import finish
from .test_station_picker import private_station
from .test_ocp_spare import station


class SampleRecovery(TestCase):
    def exercise(self, mode, fault, *, tail=False, solid=False):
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
                    actions, report = finish(self,order,session,limit=24)
                self.assertIsNotNone(report,(actions,session.decision()))
                self.assertIn("post",session.proofs)
                self.assertEqual(actions["post"],1)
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

    def test_reserved_tail_cannot_be_spent_on_the_first_block(self):
        for mode in ("read","write"):
            with self.subTest(mode=mode):
                self.exercise(mode,"once",tail=True)
