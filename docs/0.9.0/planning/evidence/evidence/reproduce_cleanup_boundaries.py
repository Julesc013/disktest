#!/usr/bin/env python3
"""Verify no automatic metadata cleanup after a synthetic ownership/identity stop.
Only SimRunner fixtures; native execution forbidden; no runtime changes.
"""
import argparse,hashlib,json,sys
from pathlib import Path
from unittest import mock

def main():
    p=argparse.ArgumentParser();p.add_argument('--repo',type=Path,required=True);p.add_argument('--output',type=Path,required=True);a=p.parse_args()
    sys.dont_write_bytecode=True;sys.path.insert(0,str(a.repo/'tests'))
    from test_foundation import dc
    from test_qualification_083 import complete
    before=hashlib.sha256((a.repo/'disktest.py').read_bytes()).hexdigest()
    cases=[]
    with mock.patch.object(dc.subprocess,'Popen',side_effect=AssertionError('Native execution forbidden')):
        for name,message,blocked in [('ownership_stop','Another process owns the target; ownership is unknown',False),('identity_stop','Target identity changed after scratch preparation',False),('supervision_stop','Command supervision failed; owned worker completion remains unknown',True)]:
            class Stop(dc.SimRunner):
                def __init__(self,*args,**kw):
                    super().__init__(*args,**kw);self.injected=[]
                def run(self,argv,**kw):
                    if not self.injected and argv[0]=='fio' and '--rw=write' in argv:
                        self.injected.append({'next_argv':list(argv),'history_index':len(self.history),'cause':message})
                        if blocked:self.blocked_reason=message
                        raise dc.CheckError(message)
                    return super().run(argv,**kw)
            out,flow,runner,text=complete('sata-hdd',Stop,recovery='auto')
            assert len(runner.injected)==1
            later=runner.history[runner.injected[0]['history_index']:]
            effects=[{'argv':argv,'effect':dc.command_effect(argv)} for argv in later]
            assert not any(x['effect'] in ('metadata','payload-write','deallocate') for x in effects)
            assert 'prepare' in out.completed and 'teardown' not in out.completed
            assert not out.verdict.startswith('PASS')
            cases.append({'case':name,'injected':runner.injected,'subsequent_commands':effects,'verdict':out.verdict,'completed':out.completed,'required_missing':out.required_missing,'final_state':out.final_state,'partial_io_unknown':out.partial_io_unknown,'mutation_attempted':out.mutation_attempted,'explicit_no_automatic_cleanup':'No automatic cleanup' in text,'limitations':out.limitations})
        out,flow,runner,text=complete('sata-hdd',recovery='auto')
        assert out.verdict.startswith('PASS') and 'teardown' in out.completed
        cases.append({'case':'clean_control','verdict':out.verdict,'completed':out.completed,'final_state':out.final_state})
    assert hashlib.sha256((a.repo/'disktest.py').read_bytes()).hexdigest()==before
    a.output.write_text(json.dumps({'runtime_sha256':before,'scope':'Synthetic stop-boundary controls; no physical disk commands; existing correct behavior','input_unchanged':True,'cases':cases},indent=2)+'\n')
    print(json.dumps([{'case':r['case'],'verdict':r['verdict'],'teardown_completed':'teardown' in r['completed']} for r in cases]))
if __name__=='__main__':main()
