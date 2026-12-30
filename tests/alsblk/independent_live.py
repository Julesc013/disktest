#!/usr/bin/env python3
"""Independent live-view PTY tests with pyte terminal replay (test-only extra).

Install pyte for this optional test, or supply --test-deps DIRECTORY containing
pyte. The alsblk runtime itself has no pyte dependency. All native commands
here are temporary mock programs; no real block devices are queried.
"""
from __future__ import annotations
import argparse
import copy
import fcntl
import hashlib
import json
import os
from pathlib import Path
import pty
import re
import select
import signal
import struct
import subprocess
import sys
import tempfile
import termios
import time
import traceback

ROOT = Path(__file__).resolve().parents[2] / "source/alsblk"
CONFIG = """MARGIN 1
PADDING 1
FALLBACK_WIDTH 120
TREE ascii
NAME 1000 0 0 none left yes
SIZE 900 0 0 none right no
MODEL 800 0 0 none left no
"""
BASE = {"blockdevices":[{"name":"sda","size":"1T","model":"ALPHA"},
                         {"name":"sdb","size":"2T","model":"BRAVO"}]}
MOCK = r'''#!/usr/bin/env python3
import json, os, signal, sys, time
from pathlib import Path
args=sys.argv[1:]
def log(event):
    with open(os.environ['LIVE_LOG'],'a') as f:
        f.write(json.dumps({'event':event,'pid':os.getpid(),'time':time.monotonic(),'argv':args})+'\n')
if '--list-columns' in args:
    print(json.dumps({'lsblk-columns':[{'holder':x} for x in ['NAME','SIZE','MODEL']]}));sys.exit(0)
if args==['--version']:
    print('lsblk from util-linux 2.41.5 (test fixture)');sys.exit(0)
spec=json.loads(Path(os.environ['LIVE_STATE']).read_text())
log('start')
if spec.get('ignore_term'):signal.signal(signal.SIGTERM,signal.SIG_IGN)
time.sleep(spec.get('delay',0))
if spec.get('warning'):print(spec['warning'],file=sys.stderr)
if spec.get('error'):
    print(spec['error'],file=sys.stderr);log('end');sys.exit(1)
print(json.dumps(spec['data']))
log('end')
'''


def alive(pid):
    try:
        os.kill(pid,0)
        return True
    except ProcessLookupError:
        return False


class Rig:
    def __init__(self,target,directory,pyte,*,rows=24,cols=80,term='xterm-256color',
                 args=(),data=None,spec_extra=None,stderr_pipe=False):
        self.directory=directory;directory.mkdir()
        self.target=target;self.pyte=pyte
        self.state=directory/'state.json';self.log=directory/'calls.jsonl';self.log.write_text('')
        self.backend=directory/'native-lsblk';self.backend.write_text(MOCK);self.backend.chmod(0o755)
        self.config=directory/'config';self.config.write_text(CONFIG)
        self.spec={'data':copy.deepcopy(BASE if data is None else data),**(spec_extra or {})}
        self.update()
        self.env={**os.environ,'TERM':term,'LSBLK_AUTO_REAL':str(self.backend),
                  'LSBLK_AUTO_CONFIG':str(self.config),'LIVE_STATE':str(self.state),'LIVE_LOG':str(self.log)}
        self.master,self.slave=pty.openpty()
        fcntl.ioctl(self.slave,termios.TIOCSWINSZ,struct.pack('HHHH',rows,cols,0,0))
        self.original_attrs=termios.tcgetattr(self.slave)
        self.screen=pyte.HistoryScreen(cols,rows,history=10000)
        self.resize_history=[]
        self.stream=pyte.ByteStream(self.screen)
        self.outside=[f'OUTSIDE-{i:03d}' for i in range(rows+3)]
        self.stream.feed(('\r\n'.join(self.outside)+'\r\n').encode())
        def session():
            os.setsid();fcntl.ioctl(0,termios.TIOCSCTTY,0)
        self.primary=self.screen
        self.primary_stream=self.stream
        self.screen=pyte.HistoryScreen(cols,rows,history=1000)
        self.stream=pyte.ByteStream(self.screen)
        self.process=subprocess.Popen([sys.executable,str(target),'--live',*args],
            stdin=self.slave,stdout=self.slave,stderr=subprocess.PIPE if stderr_pipe else self.slave,
            env=self.env,preexec_fn=session,close_fds=True)
        os.set_blocking(self.master,False)
        self.raw=bytearray();self.closed=False

    def update(self,data=None,**extra):
        if data is not None:self.spec['data']=copy.deepcopy(data)
        self.spec.update(extra)
        temp=self.state.with_suffix('.tmp');temp.write_text(json.dumps(self.spec));temp.replace(self.state)

    def calls(self,event=None):
        rows=[]
        for line in self.log.read_text().splitlines():
            try:rows.append(json.loads(line))
            except json.JSONDecodeError:pass
        return [r for r in rows if event is None or r['event']==event]

    def drain(self,seconds=0.05):
        deadline=time.monotonic()+seconds
        new=bytearray()
        while time.monotonic()<deadline:
            ready,_,_=select.select([self.master],[],[],max(0,deadline-time.monotonic()))
            if not ready:break
            try:chunk=os.read(self.master,65536)
            except (BlockingIOError,OSError):break
            if not chunk:break
            new.extend(chunk);self.raw.extend(chunk)
            # pyte has no alternate screen. Separate the two streams explicitly.
            # Wait for complete transitions so chunk boundaries are immaterial.
            enter,leave=b'\x1b[?1049h',b'\x1b[?1049l'
            if enter in self.raw:
                before,rest=bytes(self.raw).split(enter,1)
                assert not before, before
                live,done,final=rest.partition(leave)
                end=live.rfind(b'\x1b')
                if not done and end>=0 and leave.startswith(live[end:]):live=live[:end]
                off=getattr(self,'sent',0)
                self.stream.feed(live[off:])
                self.sent=len(live)
                if done:
                    self.primary_stream.feed(final[getattr(self,'final_sent',0):])
                    self.final_sent=len(final)
        return bytes(new)

    def wait_for(self,predicate,timeout=4):
        deadline=time.monotonic()+timeout
        while time.monotonic()<deadline:
            self.drain(0.02)
            if predicate():return
            if self.process.poll() is not None:break
        raise AssertionError({'waiting_timeout':timeout,'status':self.process.poll(),
                              'output':bytes(self.raw).decode(errors='replace'),'calls':self.calls()})

    def wait_calls(self,n):
        self.wait_for(lambda:len(self.calls('end'))>=n)
        self.drain(0.04)

    def resize(self,rows,cols):
        # pyte 0.8.2 clips resized lines without preserving them in HistoryScreen
        # and can leave the cursor outside the new dimensions. Model ordinary
        # viewport resize explicitly; the application must not depend on reflow.
        if rows<self.screen.lines:
            self.resize_history.extend(self.screen.display[:self.screen.lines-rows])
        self.screen.resize(lines=rows,columns=cols)
        self.screen.cursor.y=min(self.screen.cursor.y,rows-1)
        self.screen.cursor.x=min(self.screen.cursor.x,cols-1)
        fcntl.ioctl(self.slave,termios.TIOCSWINSZ,struct.pack('HHHH',rows,cols,0,0))

    def text(self):
        history=[''.join(row[i].data for i in sorted(row)) for row in self.screen.history.top]
        return '\n'.join(history+self.resize_history+self.screen.display)

    def assert_outside_preserved(self):
        history=[''.join(row[i].data for i in sorted(row)) for row in self.primary.history.top]
        text='\n'.join(history+self.primary.display)
        assert not self.screen.history.top,'live content scrolled'
        assert self.raw.count(b'\x1b[?1049h')==1
        assert b'\n' not in self.raw.split(b'\x1b[?1049l')[0]
        assert all(value in text for value in self.outside), {'lost':[v for v in self.outside if v not in text],'text':text}

    def assert_table(self,expected):
        expected=expected.splitlines()
        y=self.screen.cursor.y
        actual=self.screen.display[:len(expected)]
        assert [x.rstrip() for x in actual]==[x.rstrip() for x in expected], {
            'expected':expected,'actual':actual,'cursor':[self.screen.cursor.x,y],
            'screen':self.screen.display,'raw':bytes(self.raw).decode(errors='replace')}
        assert not any(s.strip() for s in self.screen.display[len(expected):])
        assert not self.screen.history.top

    def one_shot(self,width=None):
        args=[sys.executable,str(self.target),'--auto']
        if width is not None:args+=['--width',str(width)]
        proc=subprocess.run(args,env=self.env,text=True,capture_output=True,timeout=5)
        assert proc.returncode==0,proc.stderr
        return proc.stdout

    def stop(self,sig=signal.SIGINT,via_key=False):
        start=time.monotonic()
        if self.process.poll() is None:
            if via_key:os.write(self.master,b'\x03')
            else:os.kill(self.process.pid,sig)
        self.process.wait(timeout=3)
        self.drain(0.03)
        elapsed=time.monotonic()-start
        active=[r['pid'] for r in self.calls('start') if alive(r['pid'])]
        assert not active,{'lingering_backend_pids':active}
        assert termios.tcgetattr(self.slave)==self.original_attrs,'terminal attributes changed'
        assert b'Traceback' not in self.raw,bytes(self.raw)
        if b'\x1b[?1049h' in self.raw:
            assert self.raw.count(b'\x1b[?1049l') == 1
            assert not forbidden_sequences(self.raw)
            self.assert_outside_preserved()
        return {'status':self.process.returncode,'stop_seconds':elapsed,'native_pids':[r['pid'] for r in self.calls('start')]}

    def close(self):
        if self.closed:return
        self.closed=True
        if self.process.poll() is None:
            try:os.kill(self.process.pid,signal.SIGTERM);self.process.wait(timeout=2)
            except (ProcessLookupError,subprocess.TimeoutExpired):
                try:os.killpg(self.process.pid,signal.SIGKILL)
                except ProcessLookupError:pass
                self.process.wait(timeout=2)
        for row in self.calls('start'):
            if alive(row['pid']):
                try:os.killpg(row['pid'],signal.SIGKILL)
                except ProcessLookupError:pass
        for fd in (self.master,self.slave):
            if fd is not None:
                try:os.close(fd)
                except OSError:pass


def forbidden_sequences(raw):
    return bool(re.search(rb'\x1b\[[0-9;?]*J',raw) or
                re.search(rb'\x1b\[\?(?:47|1047)[hl]',raw) or b'\x1bc' in raw)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--target',type=Path,default=ROOT/'alsblk.py')
    parser.add_argument('--test-deps',type=Path)
    parser.add_argument('--output',type=Path,default=Path("evidence/alsblk/independent_live_results.json"))
    args=parser.parse_args()
    if args.test_deps:sys.path.insert(0,str(args.test_deps))
    try:import pyte
    except ImportError:parser.error('optional PTY replay tests need pyte; install it or supply --test-deps')
    results=[]
    with tempfile.TemporaryDirectory(prefix='lsblk-live-independent-') as temp:
        base=Path(temp);counter=0;rigs=[]
        def rig(**kwargs):
            nonlocal counter
            counter+=1
            value=Rig(args.target,base/str(counter),pyte,**kwargs);rigs.append(value)
            return value
        def check(name,function):
            before=len(rigs)
            try:
                evidence=function()
                results.append({'name':name,'passed':True,'evidence':evidence});print('PASS:',name,flush=True)
            except Exception as exc:
                results.append({'name':name,'passed':False,'error':str(exc),'traceback':traceback.format_exc()});print('FAIL:',name,str(exc),flush=True)
            finally:
                for value in rigs[before:]:value.close()

        def stable_and_diff():
            r=rig(args=['--interval','0.05'])
            r.wait_calls(3)
            r.assert_table(r.one_shot(80));r.assert_outside_preserved()
            stable=r.drain(0.2);assert stable==b'',stable
            changed=copy.deepcopy(BASE);changed['blockdevices'][1]['model']='DELTA'
            start=len(r.raw);r.update(changed)
            r.wait_for(lambda:b'DELTA' in r.raw[start:])
            delta=bytes(r.raw[start:]);r.assert_table(r.one_shot(80))
            assert b'sda' not in delta and b'NAME' not in delta,delta
            expanded=copy.deepcopy(changed);expanded['blockdevices'].append({'name':'sdc','size':'3T','model':'CHARL'})
            r.update(expanded);r.wait_for(lambda:'CHARL' in '\n'.join(r.screen.display));r.assert_table(r.one_shot(80))
            r.update({'blockdevices':[expanded['blockdevices'][0]]})
            r.wait_for(lambda:'CHARL' not in '\n'.join(r.screen.display) and 'DELTA' not in '\n'.join(r.screen.display))
            r.assert_table(r.one_shot(80));r.assert_outside_preserved()
            assert not forbidden_sequences(r.raw),bytes(r.raw)
            return {'unchanged_update_bytes':len(stable),'single_row_change_bytes':len(delta),
                    'native_queries':len(r.calls('start')),'stop':r.stop(via_key=True),'screen':r.screen.display}
        check('unchanged frames are silent; changed row, growth and shrink preserve history',stable_and_diff)

        def resize():
            r=rig(args=['--interval','0.05']);r.wait_calls(2)
            start=len(r.raw);r.resize(15,45)
            r.wait_for(lambda:len(r.raw)>start);first=bytes(r.raw[start:])
            assert not re.search(rb'\x1b\[[0-9]*A',first),first
            r.assert_table(r.one_shot(45));r.assert_outside_preserved()
            start=len(r.raw);r.resize(30,100)
            r.wait_for(lambda:len(r.raw)>start)
            r.assert_table(r.one_shot(100));r.assert_outside_preserved()
            assert not forbidden_sequences(r.raw),bytes(r.raw)
            return {'resize_repaints_in_place':True,'stop':r.stop()}
        check('terminal resize replaces the viewport without touching prior history',resize)

        def unsafe_and_recover():
            data={'blockdevices':[{'name':'long-'+'X'*90,'size':'1T','model':'ALPHA'}]}
            r=rig(cols=40,rows=8,args=['--interval','0.05'],data=data)
            r.wait_calls(3)
            assert b'long-'+b'X'*90 not in r.raw and b'Too narrow' in r.raw,bytes(r.raw)
            stable=r.drain(0.2);assert stable==b'',stable
            r.update(BASE);r.wait_for(lambda:'BRAVO' in '\n'.join(r.screen.display))
            r.assert_table(r.one_shot(40));r.assert_outside_preserved()
            assert not forbidden_sequences(r.raw),bytes(r.raw)
            return {'required_overflow_bounded':True,'paused_update_bytes':len(stable),'stop':r.stop()}
        check('unfit required field is reported once without wrapping, then recovers',unsafe_and_recover)

        def tall_and_recover():
            data={'blockdevices':[{'name':f'dev{i:02d}','size':'1T','model':'ALPHA'} for i in range(14)]}
            r=rig(rows=8,args=['--interval','0.05'],data=data);r.wait_calls(3)
            assert b'dev00' in r.raw and b'dev06' in r.raw and b'dev07' not in r.raw and b'dev13' not in r.raw,bytes(r.raw)
            assert r.drain(0.2)==b''
            r.update(BASE)
            r.wait_for(lambda:'BRAVO' in '\n'.join(r.screen.display))
            # One shorter sample may retain the previous NAME width, the next must release it.
            r.wait_calls(len(r.calls("end")) + 1)
            r.assert_table(r.one_shot(80))
            r.assert_outside_preserved();assert not forbidden_sequences(r.raw)
            return {'bottom_clipped':True,'stop':r.stop()}
        check('tall inventory clips the bottom and later recovers',tall_and_recover)

        def slow_no_overlap():
            r=rig(args=['--interval','0.05'],spec_extra={'delay':0.12});r.wait_calls(3)
            events=r.calls();active=set()
            for e in events:
                if e['event']=='start':assert not active,events;active.add(e['pid'])
                else:active.discard(e['pid'])
            starts=[e['time'] for e in events if e['event']=='start']
            return {'start_gaps_seconds':[b-a for a,b in zip(starts,starts[1:])],'stop':r.stop()}
        check('slow native queries never overlap or accumulate catch-up workers',slow_no_overlap)

        for name,sig,key in [('Ctrl-C',signal.SIGINT,True),('SIGTERM',signal.SIGTERM,False),('SIGHUP',signal.SIGHUP,False)]:
            def cancel(sig=sig,key=key):
                r=rig(args=['--interval','0.05'],spec_extra={'delay':8,'ignore_term':True})
                r.wait_for(lambda:bool(r.calls('start')))
                return r.stop(sig,via_key=key)
            check(name+' during a stubborn query cancels and reaps the backend',cancel)

        def close_terminal():
            r=rig(args=['--interval','0.05'],spec_extra={'delay':8,'ignore_term':True})
            r.wait_for(lambda:bool(r.calls('start')))
            pids=[x['pid'] for x in r.calls('start')];start=time.monotonic()
            os.close(r.master);r.master=None
            r.process.wait(timeout=3)
            assert not [p for p in pids if alive(p)],pids
            return {'status':r.process.returncode,'close_seconds':time.monotonic()-start,'native_pids':pids}
        check('closing the controlling PTY stops the process and its active backend',close_terminal)

        def query_timeout():
            r=rig(args=['--interval','0.05','--timeout','0.12'],spec_extra={'delay':8,'ignore_term':True})
            r.wait_for(lambda:r.process.poll() is not None)
            assert r.process.returncode!=0 and b'Traceback' not in r.raw,bytes(r.raw)
            assert not [x['pid'] for x in r.calls('start') if alive(x['pid'])]
            return {'status':r.process.returncode,'output':bytes(r.raw).decode(errors='replace')}
        check('a timed-out native query reports cleanly and is reaped',query_timeout)

        def terminal_capabilities():
            observed=[]
            for term in ['xterm','xterm-256color','screen']:
                r=rig(term=term,args=['--interval','0.05']);r.wait_calls(2)
                r.assert_table(r.one_shot(80));assert not forbidden_sequences(r.raw)
                observed.append({'term':term,'stop':r.stop()});r.close()
            for term in ['ansi','dumb','vt100']:
                r=rig(term=term,args=['--interval','0.05'])
                r.wait_for(lambda:r.process.poll() is not None)
                assert r.process.returncode!=0 and b'\x1b' not in r.raw,bytes(r.raw)
                observed.append({'term':term,'status':r.process.returncode,'output':bytes(r.raw).decode(errors='replace')})
            return observed
        check('alternate screen required, unsupported entries fail before writing',terminal_capabilities)

        def default_interval_and_idle_cancel():
            r=rig();r.wait_calls(6)
            starts=[x['time'] for x in r.calls('start')]
            gaps=[b-a for a,b in zip(starts,starts[1:])]
            # Backend timestamps include interpreter startup jitter. Verify the cadence
            # over the whole run and check the exact configured value in unit tests.
            assert (starts[-1]-starts[0])/(len(starts)-1) >= 0.45,gaps
            r.stop();r.close()
            idle=rig(args=['--interval','10']);idle.wait_calls(1)
            stopped=idle.stop(signal.SIGTERM)
            assert stopped['stop_seconds']<1,stopped
            return {'observed_default_start_gaps_seconds':gaps,'idle_cancel':stopped}
        check('default refresh is half a second and a long idle interval cancels promptly',default_interval_and_idle_cancel)

        def config_parsed_once():
            r=rig(args=['--interval','0.05']);r.wait_calls(2)
            r.config.write_text('THIS CONFIG IS NOW INVALID\n')
            before=len(r.calls('end'));r.wait_calls(before+3)
            assert r.process.poll() is None and b'Traceback' not in r.raw
            assert r.drain(0.1)==b''
            return {'continued_after_on_disk_config_changed':True,'stop':r.stop()}
        check('live configuration is parsed once instead of reloaded every refresh',config_parsed_once)

        def invalid_and_redirected():
            observed=[]
            for value in ['0','-1','nan','inf','-inf','oops']:
                p=subprocess.run([sys.executable,str(args.target),'--live','--interval='+value],capture_output=True,text=True,timeout=3)
                assert p.returncode!=0 and 'Traceback' not in p.stderr,(value,p.stdout,p.stderr)
                observed.append({'interval':value,'status':p.returncode})
            p=subprocess.run([sys.executable,str(args.target),'--live'],capture_output=True,text=True,timeout=3)
            assert p.returncode!=0 and '\x1b' not in p.stdout+p.stderr,(p.stdout,p.stderr)
            return {'invalid_intervals':observed,'redirected_status':p.returncode}
        check('invalid intervals and redirected live output fail without cursor controls',invalid_and_redirected)

        def warning_stability():
            r=rig(args=['--interval','0.05'],spec_extra={'warning':'lsblk: sample read warning'})
            r.wait_calls(3);stable=r.drain(0.2)
            assert stable==b'',stable
            assert bytes(r.raw).count(b'sample read warning')==1,bytes(r.raw)
            before=len(r.calls('end'));r.update(warning=None);r.wait_calls(before+2)
            r.update(warning='lsblk: sample read warning')
            r.wait_for(lambda:bytes(r.raw).count(b'sample read warning')==2)
            stable=r.drain(0.15);assert stable==b'',stable
            assert not forbidden_sequences(r.raw)
            return {'warning_occurrences':bytes(r.raw).count(b'sample read warning'),'stop':r.stop()}
        check('unchanged warnings are silent; a cleared and recurring warning is reported again',warning_stability)

    report={'scope':'real PTY plus pyte0.8.2 screen/history replay; mock native data only',
            'target_sha256':hashlib.sha256(args.target.read_bytes()).hexdigest(),'python':sys.version,
            'passed':sum(r['passed'] for r in results),'total':len(results),'results':results,
            'limits':'Named terminfo entries and emulator behavior, not all physical terminals. Resize replay clips rather than emulating each terminal reflow policy; alternate and primary buffers modelled separately.'}
    args.output.write_text(json.dumps(report,indent=2)+'\n')
    print(f"{report['passed']}/{report['total']} live scenario groups passed")
    return int(report['passed']!=report['total'])


if __name__=='__main__':raise SystemExit(main())
