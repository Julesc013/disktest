"""A04/A12/A17/A24. Only an explicit operator can shorten final retries."""
import ctypes
import errno
import os
from unittest import TestCase
from unittest.mock import patch

from disktest import sas_order,sas_wire
from disktest.controls import Command
from disktest.execution import control
from .test_direct_order import prepare,step
from .test_health_gaps import finish
from .test_station_picker import private_station


class ClosingOutage(TestCase):
    def test_repeated_end_acknowledges_persistent_outage_without_waiving_proof(self):
        for fault in ("post","flush"):
            for count,stop in ((2,False),(8,False),(2,True),(None,True)):
                with self.subTest(fault=fault,count=count,stop=stop), private_station(blocks=128) as (host,root,image,_):
                    row,chosen = host.select(host.refresh(),1)
                    with sas_order.acquire_native(row,root/"leases",host.records,station=chosen) as provider:
                        ui = prepare(provider,"write")
                        s = provider.start(ui,ui.preview)
                        self.check_outage(provider,s,image,fault,count,stop)

    def check_outage(self, provider, s, image, fault, count, stop):
        submit,flush,read,write = sas_wire._submit,os.fsync,os.preadv,os.pwritev
        errors,probes,writes,ends = [],[],[],[]
        def unavailable():
            if count is None or len(errors)<count:
                errors.append(s.clock)
                raise OSError(errno.EIO,"one unavailable observation")
        def sync(fd):
            if fault=="flush" and os.path.samestat(os.fstat(fd),image.stat()) and "zero" in writes:
                unavailable()
            return flush(fd)
        def observe(fd,h):
            if (fault=="post" and s.active and s.active.action.method=="post"
                    and ctypes.string_at(h.cmdp,h.cmd_len)==sas_wire.COMMANDS["verify-errors"][0]):
                unavailable()
            return submit(fd,h)
        def probe(fd,buffers,offset):
            if s.active.action.method=="probe":
                probes.append((offset,sum(map(len,buffers))))
            return read(fd,buffers,offset)
        def issue(fd,buffers,offset):
            writes.append(s.active.action.method)
            return write(fd,buffers,offset)
        with patch.object(os,"pwritev",issue),patch.object(os,"fsync",sync), \
                patch.object(os,"preadv",probe),patch.object(sas_wire,"_submit",observe):
            for _ in range(64):
                a = s.choose(s.clock)
                if a.method=="review":
                    break
                if a.method=="wait":
                    self.assertGreater(a.wake,s.clock)
                    if stop and len(ends)<min(2,len(errors)):
                        self.assertTrue(control(s,Command.INTERRUPT))
                        self.assertTrue(control(s,Command.END))
                        ends.append(s.clock)
                    else:
                        s.clock = a.wake
                else:
                    step(provider,s)
            self.assertEqual(s.choose(s.clock).method,"review",(errors,s.decision()))
            actions,report = finish(self,provider,s)
        self.assertEqual(actions,{})
        self.assertEqual(writes,["write","zero"])
        self.assertEqual(len(ends),2 if stop else 0)
        self.assertEqual(len(errors),3 if count is None else count)
        self.assertEqual(probes,[(0,512)]*len(errors) if fault=="flush" else [])
        self.assertEqual(image.read_bytes(),bytes(128*512))
        if count is None or (fault=="flush" and stop):
            self.assertIn("Result  No grade",report)
            self.assertIn("final health" if fault=="post" else
                          "persistence" if count is None else "readback",s.decision().missing)
        else:
            self.assertIn("Result  PASS",report)
            if fault=="flush":
                self.assertEqual(s.surface.coverage.count("compared"),128)
