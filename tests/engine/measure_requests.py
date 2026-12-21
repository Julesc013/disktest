"""Observe a fresh, disposable-file order. No device or external path options."""
import contextlib
import json
import os
import time
from unittest.mock import patch
from collections import Counter
from disktest.simulation.direct_fixture import trial
from disktest.simulation.host_fixture import task
from .test_direct_order import prepare, run
from disktest.execution import control
from disktest.controls import Command
M = 1 << 20
def sample(mib, extra=0, action="write", request_mib=8):
    with trial(unit=4096, blocks=mib*M//4096,window=mib*M,request_bytes=request_mib*M) as row:
        order,image,_,_,_,issued,_ = row
        for n in range(extra):
            task(image.parent/"proc",1000+n,image.parent/"ns")
        ui=prepare(order, action, tail=False)
        active = [False]
        count=Counter()
        def wrap(name,func):
            def traced(*args, **kwargs):
                if active[0]:
                    count[name]+=1
                    if name=="fsync":
                        count['target_flush' if args[0]==order.owner.disk_fd else 'off_target_flush']+=1
                    if name in ("pwritev","preadv"):
                        assert args[0]==order.owner.disk_fd
                        count["data_bytes"]+=sum(map(len,args[1]))
                return func(*args, **kwargs)
            return traced
        transfer=order.transfer
        @contextlib.contextmanager
        def timed(ticket,cancelled):
            with transfer(ticket,cancelled) as worker:
                if ticket.action.method=={"write":"zero","read":"read","verify":"pattern"}[action]:
                    active[0]=True
                    t0=time.monotonic()
                    c0=time.process_time()
                    try: yield worker
                    finally:
                        count['s']=round(time.monotonic()-t0,6)
                        count['cpu_s']=round(time.process_time()-c0,6)
                        active[0]=False
                else: yield worker
        with contextlib.ExitStack() as stack:
            for obj,method in ((order.owner, "_inventory"),(order.owner, "check_dispatch"),
                (order.owner,"require_idle"),(order.recorder,"verify"),(os,"pwritev"),
                (os,"preadv"),(os,"fsync")):
                stack.enter_context(patch.object(obj,method,wrap(method,getattr(obj,method))))
            stack.enter_context(patch.object(order,"transfer",timed))
            s=run(order,ui)
        assert s.decision().grade=="PASS" and control(s,Command.EXIT)
        if action=="write":
            assert not any(image.read_bytes())
        return dict(request_mib=request_mib,mib=mib, extra_tasks=extra, workload=action, main_ticket=dict(count), sas_commands_entire_order=len(issued))
if __name__=='__main__':
    for m,n,mode in [(1,0,'write'),(16,0,'write'),(64,0,'write'),(16,16,'write'),(16,64,'write'),(16,0,'read'),(16,0,'verify')]:
        for request in (1,8):
          for rep in range(3):
            print(json.dumps(dict(rep=rep+1,**sample(m,n,mode,request))),flush=True)
