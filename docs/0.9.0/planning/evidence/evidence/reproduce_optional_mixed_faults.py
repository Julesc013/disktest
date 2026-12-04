#!/usr/bin/env python3
"""Synthetic counterexamples for optional NVMe compatibility fallback only.
No disk commands, physical endpoints or runtime edits. Native Popen forbidden.
"""
import argparse, hashlib, json, sys
from pathlib import Path
from unittest import mock

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--repo',type=Path,required=True)
    parser.add_argument('--output',type=Path,required=True)
    args=parser.parse_args()
    sys.dont_write_bytecode=True
    sys.path.insert(0,str(args.repo/'tests'))
    from test_foundation import dc
    from test_qualification_083 import complete
    h=lambda:hashlib.sha256((args.repo/'disktest.py').read_bytes()).hexdigest()
    before=h()
    records=[]
    cases=[('pure_flag_rejection',''),('connection_reset','Connection reset\n'),('transport_error','Transport error\n'),('medium_error','Medium error\n'),('unrecovered_read','Unrecovered read\n'),('input_output_error_control','Input/output error\n'),('permission_control','Operation not permitted\n')]
    with mock.patch.object(dc.subprocess,'Popen',side_effect=AssertionError('Native execution forbidden')):
        for name, fault in cases:
            class Fault(dc.SimRunner):
                def __init__(self,*a,**kw):
                    super().__init__(*a,**kw)
                    self.injected=[]
                def run(self,argv,**kw):
                    result=super().run(argv,**kw)
                    if argv[:2]==['nvme','id-ctrl'] and '-H' in argv and not self.injected:
                        result.returncode=1
                        result.stdout=''
                        result.stderr='id-ctrl: unknown option -H\n'+fault
                        self.injected.append({'argv':list(argv),'returncode':result.returncode,'stdout':result.stdout,'stderr':result.stderr,'history_index':len(self.history)-1,'classified_cause':dc.command_failure_kind(result),'fallback_proposal':dc.readonly_diagnostic_fallback(argv,result)})
                    return result
            out,workflow,runner,text=complete('nvme-ssd',Fault,recovery='auto')
            assert len(runner.injected)==1
            commands=[a for a in runner.history if a[:2]==['nvme','id-ctrl']]
            record={'case':name,'injected':runner.injected,'id_ctrl_commands':commands,'fallback_taken':any('-H' not in a for a in commands),'verdict':out.verdict,'exit_status':dc.outcome_exit(out),'path_fault':out.path_fault,'media_failed':out.media_failed,'required_missing':out.required_missing,'findings':out.findings,'completed':out.completed,'completed_read_bytes':out.read_bytes,'capacity_bytes':workflow.device.size,'mutation_commands_after_fault':[argv for argv in runner.history[runner.injected[0]['history_index']+1:] if dc.command_effect(argv) in ('metadata','payload-write','deallocate')]}
            if name in ('pure_flag_rejection','connection_reset','transport_error','medium_error','unrecovered_read'):
                assert out.verdict.startswith('PASS'),name
                assert record['fallback_taken'],name
            else:
                assert not out.verdict.startswith('PASS'),name
                assert not record['fallback_taken'],name
            records.append(record)
    assert h()==before
    report={'scope':'Synthetic optional-query compatibility counterexamples and positive/negative controls; no native execution or physical devices','runtime_sha256':before,'input_bytes_unchanged':True,'cases':records}
    args.output.write_text(json.dumps(report,indent=2)+'\n')
    print(json.dumps({'cases':len(records),'observations':[{'case':r['case'],'verdict':r['verdict'],'fallback':r['fallback_taken']} for r in records]}))
if __name__=='__main__':main()
