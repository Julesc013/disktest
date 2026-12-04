#!/usr/bin/env python3
"""Isolate non-root invocation rendering; all discovery/native calls mocked."""
import argparse,contextlib,hashlib,io,json,sys,unittest
from pathlib import Path
from unittest import mock

def main():
    p=argparse.ArgumentParser()
    p.add_argument('--repo',type=Path,required=True)
    p.add_argument('--output',type=Path,required=True)
    a=p.parse_args();sys.dont_write_bytecode=True
    sys.path.insert(0,str(a.repo/'tests'))
    from test_foundation import dc
    from test_ux_regressions import TranscriptUX
    before=hashlib.sha256((a.repo/'disktest.py').read_bytes()).hexdigest()
    rows=[]
    for label,path in [('actual_nested_path',str((a.repo/'disktest.py').resolve())),('short_path_control','/tmp/disktest.py')]:
        log=io.StringIO()
        with mock.patch.object(dc,'__file__',path):
            result=unittest.TextTestRunner(stream=log,verbosity=2).run(unittest.TestSuite([TranscriptUX('test_nonroot_stops_before_questions_or_probe_and_gives_quoted_invocation')]))
        out=io.StringIO()
        with mock.patch.object(dc,'__file__',path),contextlib.redirect_stdout(out),mock.patch.object(dc.os,'geteuid',return_value=1000),mock.patch.object(dc.Probe,'discover') as discover,mock.patch.object(dc.Runner,'run') as run,mock.patch('builtins.input') as question:
            status=dc.main(['nvme0n1','--interactive','--color','never'])
        rows.append({'case':label,'path':path,'existing_test_passed':result.wasSuccessful(),'stdout':out.getvalue(),'test_log':log.getvalue(),'exit_status':status,'discover_calls':discover.call_count,'native_run_calls':run.call_count,'question_calls':question.call_count,'path_present_unbroken':path in out.getvalue()})
    assert not rows[0]['existing_test_passed'] and rows[1]['existing_test_passed']
    assert all(r['discover_calls']==r['native_run_calls']==r['question_calls']==0 for r in rows)
    assert hashlib.sha256((a.repo/'disktest.py').read_bytes()).hexdigest()==before
    a.output.write_text(json.dumps({'runtime_sha256':before,'source_unchanged':True,'cases':rows},indent=2)+'\n')
    print(json.dumps([{k:r[k] for k in ('case','existing_test_passed','path_present_unbroken','exit_status')} for r in rows]))
if __name__=='__main__':main()
