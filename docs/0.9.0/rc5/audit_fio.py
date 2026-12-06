#!/usr/bin/env python3
"""Investigate fio and dd against freshly created disposable ordinary files.

This exploratory probe never selects a block device and does not qualify a
release. Pass the absolute path to a separately reviewed executable named fio,
and an output directory. The chosen target is created only inside a new private
temporary directory. File writes, corruption and comparisons affect that owned
fixture only. Requires Linux, Python 3.8+, GNU dd and direct-I/O support for the
temporary filesystem. Requires no root or system installation.
"""
import argparse, dataclasses, datetime, hashlib, io, json, os, pathlib, platform, re, shutil, stat, subprocess, sys, tempfile
parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('--fio', required=True, type=pathlib.Path, help='Reviewed absolute path of executable named fio')
parser.add_argument('--output-dir', required=True, type=pathlib.Path)
parser.add_argument('--runtime-root', type=pathlib.Path, default=pathlib.Path(__file__).resolve().parents[3],
                    help='Exact DiskTest checkout to exercise; defaults to this audit script checkout')
opts = parser.parse_args()
root = opts.runtime_root.resolve(strict=True)
sys.path.insert(0, str(root))
sys.path.insert(0, str(root / 'tools'))
from disktest_core import command_builders, command_contracts, command_output, command_runner, models, terminal_ui
from source_metadata import runtime_binding
assert opts.fio.is_absolute(), 'fio path must be absolute'
fio = opts.fio.resolve(strict=True)
assert fio.is_file() and fio.name == 'fio' and os.access(fio, os.X_OK), 'Expected an executable named fio'
base = opts.output_dir.resolve()
base.mkdir(parents=True, exist_ok=True)
dd_path = pathlib.Path(shutil.which('dd') or '')
assert dd_path.is_absolute() and dd_path.is_file(), 'GNU dd must be available'
dd_version = subprocess.run([str(dd_path), '--version'], capture_output=True, text=True, timeout=10)
assert dd_version.returncode == 0 and re.match(r'^dd \((?:GNU )?coreutils\) [0-9]', dd_version.stdout), 'Expected GNU coreutils dd'
fio_version = subprocess.run([str(fio), '--version'], capture_output=True, text=True, timeout=10)
assert fio_version.returncode == 0 and re.fullmatch(r'fio-\d[^\n]*\n?', fio_version.stdout), 'Expected Flexible I/O Tester'
receipt = {'observed_at_utc': datetime.datetime.now(datetime.timezone.utc).isoformat(),
           'runtime_commit': subprocess.check_output(['git','-C',str(root),'rev-parse','HEAD'],text=True).strip(),
           'audit_sha256': hashlib.sha256(pathlib.Path(__file__).read_bytes()).hexdigest(),
           'runtime_binding': runtime_binding(root),
           'tool_sha256': hashlib.sha256(fio.read_bytes()).hexdigest(),
           'tool_reported_version': fio_version.stdout.strip(),
           'fio_engines': subprocess.run([str(fio), '--enghelp'], capture_output=True, text=True, timeout=10).stdout.splitlines(),
           'dd_version': dd_version.stdout.splitlines()[0],
           'python_version': platform.python_version(),
           'platform': platform.platform(),
           'scope':  'Actual built upstream development snapshot and GNU dd against newly owned disposable regular files only; no devices or hardware qualification', 'checks': [], 'commands': [], 'findings': {}}
def sha(x): return hashlib.sha256(x).hexdigest()
def check(label, ok, detail=None):
    receipt['checks'].append({'label':label,'status':'passed' if ok else 'failed','detail':detail})
    print(label, 'PASS' if ok else 'FAIL', detail if detail else '', flush=True)
def run(label,args):
    assert pathlib.Path(args[0]) in (fio, dd_path), args[0]
    result=subprocess.run(args,stdin=subprocess.DEVNULL,capture_output=True,text=True,timeout=25,env={'PATH':'/usr/bin:/bin','LANG':'C','LC_ALL':'C'})
    receipt['commands'].append({'label':label,'executable':pathlib.Path(args[0]).name,'argv':[x if not x.startswith('--filename=') and not x.startswith('if=/') else x.split('=',1)[0]+'=<owned-regular-file>' for x in args[1:]],'exit_code':result.returncode,'stdout_sha256':sha(result.stdout.encode()),'stderr_sha256':sha(result.stderr.encode())})
    return result
def owned(t,root):
    assert not t.is_symlink() and t.parent==root and t.exists() and stat.S_ISREG(t.lstat().st_mode)
def build(dev,target,offset,size,mode,cfg=None):
    for argv,n in command_builders.fio_commands(dev,str(target),offset,size,mode,cfg):
        command_contracts.validate_command_contract(argv)
        argv[0]=str(fio)
        yield argv,n
try:
    with tempfile.TemporaryDirectory(prefix='fio-disposable-',dir=str(base)) as d:
        root=pathlib.Path(d)
        size=4*1048576+4096
        target=root/'owned-regular-file'
        target.write_bytes(b'\xa5'*size);owned(target,root)
        dev=models.Device(path=str(target),size=size,logical=4096,physical=4096,media='ssd',protocol='nvme')
        offset=1048576; length=2*1048576+4096
        original=target.read_bytes()
        totals=[0,0]
        for i,(argv,n) in enumerate(build(dev,target,offset,length,'sample')):
            res=run('fio sample '+str(i),argv)
            if res.returncode != 0:
                check('fio sample exits successfully',False,res.stderr[:400]);break
            read,write=command_builders.fio_coverage(json.loads(res.stdout),n,'sample')
            totals[0]+=read;totals[1]+=write
        after=target.read_bytes()
        check('fio sample writes and verifies exact requested range',totals==[length,length],{'read':totals[0],'write':totals[1],'expected':length})
        check('fio sample leaves all bytes outside requested range unchanged',original[:offset]==after[:offset] and original[offset+length:]==after[offset+length:])
        cfg=models.Config(read_engine='psync',read_depth=1,tool_features={'fio_engines':['psync']})
        total=0; before=sha(target.read_bytes())
        for i,(argv,n) in enumerate(build(dev,target,0,size,'read',cfg)):
            res=run('fio psync read '+str(i),argv)
            if res.returncode != 0:
                check('fio psync read exits successfully',False,res.stderr[:400]);break
            total+=command_builders.fio_coverage(json.loads(res.stdout),n,'read')[0]
        check('fio psync full exact read including aligned remainder',total==size,{'observed':total,'expected':size})
        check('fio readonly full read preserves target bytes',sha(target.read_bytes())==before)
        dd=command_builders.read_command(str(target),size);command_contracts.validate_command_contract(dd);dd[0]=str(dd_path)
        res=run('GNU dd direct read',dd)
        match=re.findall(r'(?:^|[\r\n])(\d+) bytes[^\r\n]*copied',res.stderr+res.stdout)
        check('GNU dd full direct read with same exact bytes',res.returncode==0 and match and int(match[-1])==size and sha(target.read_bytes())==before,{'count':int(match[-1]) if match else None,'expected':size})
        target.write_bytes(bytes(size))
        totals=0
        for i,(argv,n) in enumerate(build(dev,target,0,size,'compare')):
            res=run('fio zero compare '+str(i),argv)
            if res.returncode != 0:
                check('fio clean zero compare exits successfully',False,res.stderr[:400]);break
            totals+=command_builders.fio_coverage(json.loads(res.stdout),n,'compare')[0]
        check('fio pattern compare reads exact all-zero file',totals==size,{'read':totals,'expected':size})
        with target.open('r+b') as f:
            f.seek(17);f.write(b'\x01');f.flush();os.fsync(f.fileno())
        before=sha(target.read_bytes())
        argv,n=next(build(dev,target,0,size,'compare'))
        res=run('fio corrupted-zero negative control',argv)
        check('fio zero comparison rejects one-byte corruption',res.returncode != 0,{'exit':res.returncode})
        check('failed compare does not change content',sha(target.read_bytes())==before)
        args=[str(fio),'--readonly','--name=guard','--filename='+str(target),'--rw=write','--size=4096','--ioengine=psync','--allow_file_create=0']
        res=run('fio readonly refuses attempted write',args)
        check('fio readonly guard rejects a write job',res.returncode!=0 and sha(target.read_bytes())==before,{'exit':res.returncode})
        missing=root/'missing-file'
        argv,n=next(build(dev,missing,0,4096,'sample'))
        res=run('fio missing target negative control',argv)
        check('fio sample cannot create an absent target',res.returncode!=0 and not missing.exists(),{'exit':res.returncode})
        cfg=models.Config(read_engine='io_uring',read_depth=1,tool_features={'fio_engines':['psync','io_uring']})
        argv,n=next(build(dev,target,0,4096,'read',cfg));res=run('fio io_uring capability read',argv)
        if res.returncode==0:
            try:
                io_ok=command_builders.fio_coverage(json.loads(res.stdout),n,'read')==(4096,0)
            except Exception: io_ok=False
            check('fio io_uring establishes exact 4096-byte read or is explicitly unavailable',io_ok,{'status':'completed' if io_ok else 'unverified'})
            receipt['findings']['io_uring']={'status':'completed','read_bytes':4096 if io_ok else None}
        else:
            match=re.search(r'(?m)^fio: pid=\d+, err=(\d+)/file:engines/io_uring\.c:\d+, func=io_queue_init, error=([^\n]+)',res.stdout)
            marker=res.stdout.find('{'); structured=None
            if marker>=0:
                try: structured=json.loads(res.stdout[marker:])
                except ValueError: pass
            job=structured.get('jobs',[{}])[0] if isinstance(structured,dict) else {}
            observed=[job.get('read',{}).get('io_bytes'),job.get('write',{}).get('io_bytes')]
            documented=bool(match and job.get('error')==int(match.group(1)) and observed==[0,0])
            check('fio io_uring establishes exact 4096-byte read or is explicitly unavailable',documented,{'status':'unavailable','exit':res.returncode,'diagnostic':match.group(2) if match else 'unrecognized','zero_byte_counts':observed})
            result=models.CommandResult(argv,res.returncode,res.stdout,res.stderr)
            recognized=command_contracts.fio_read_initialization_rejected(argv,result)
            receipt['findings']['io_uring']={'status':'unavailable' if documented else 'unknown','exit':res.returncode,'diagnostic':match.group(2) if match else 'unrecognized','zero_byte_counts':observed,'stdout_has_prose_before_json':marker>0,'rc4_classifier_accepts_alternative':recognized,'classifier_scope':'Direct classifier invocation on actual captured complete output; does not exercise full production Runner or recovery dispatch.'}
            print('io_uring classifier',recognized,'stdout prose prefix',marker>0,flush=True)
        # Exercise the actual DiskTest process supervisor, using an inherited
        # descriptor to the same regular fixture. The diagnostic re-framing and
        # psync retry below are deliberately separate research controls; they do
        # not alter the product's automatic dispatch or any device.
        descriptor = os.open(str(target), os.O_RDONLY)
        try:
            runner = command_runner.Runner(terminal_ui.UI('never', io.StringIO()), heartbeat=0)
            runner.pass_fds = [descriptor]
            pinned = '/proc/self/fd/%d' % descriptor
            argv, _ = next(build(dev, pathlib.Path(pinned), 0, 4096, 'read', cfg))
            observed = runner.run(argv, timeout=5, display=False, announce=False)
            pos = observed.stdout.find('{')
            extracted = None
            if pos >= 0:
                try: extracted = json.loads(observed.stdout[pos:])
                except ValueError: pass
            jobs = extracted.get('jobs') if isinstance(extracted, dict) else None
            job = jobs[0] if isinstance(jobs, list) and len(jobs) == 1 and isinstance(jobs[0], dict) else {}
            summary = {'returncode': observed.returncode, 'actor_state': observed.actor_state,
                       'interrupted': observed.interrupted, 'timed_out': observed.timed_out, 'truncated': observed.truncated,
                       'stdout_sha256': sha(observed.stdout.encode()), 'stderr_sha256': sha(observed.stderr.encode()),
                       'stdout_diagnostic': re.sub(r'pid=\d+', 'pid=<pid>', observed.stdout.split('\n', 1)[0]),
                       'stdout_has_nonjson_prefix': pos > 0, 'job_error': job.get('error'),
                       'read_bytes': job.get('read', {}).get('io_bytes'), 'write_bytes': job.get('write', {}).get('io_bytes'),
                       'failure_causes': command_contracts.command_failure_causes(observed),
                       'classifier_accepts_psync': command_contracts.fio_read_initialization_rejected(argv, observed, runner)}
            if pos > 0:
                split = dataclasses.replace(observed, stdout=observed.stdout[pos:],
                                              stderr=observed.stdout[:pos]+observed.stderr)
                summary['research_control_split_stream_classifier_accepts_psync'] = command_contracts.fio_read_initialization_rejected(argv, split, runner)
            if (observed.returncode and summary['actor_state'] == 'terminated' and
                    summary['read_bytes'] == 0 and summary['write_bytes'] == 0):
                alt = ['--ioengine=psync' if x.startswith('--ioengine=') else x for x in argv]
                retry = runner.run(alt, timeout=5, display=False, announce=False)
                try: counts = command_builders.fio_coverage(command_output.parse_fio_result(retry), 4096, 'read')
                except Exception: counts = None
                summary['explicit_test_control_psync'] = {'exit': retry.returncode, 'counts': counts, 'actor_state': retry.actor_state,
                    'scope': 'Deliberate test-harness positive control; not the product automatic fallback'}
            receipt['production_supervisor_research'] = summary
        finally:
            os.close(descriptor)
        receipt['status']='passed' if all(x['status']=='passed' for x in receipt['checks']) else 'failed'
except Exception as ex:
    receipt['status']='error'
    receipt['exception']=type(ex).__name__+': '+str(ex)
    raise
finally:
    (base/'fio-audit.json').write_text(json.dumps(receipt,indent=2,sort_keys=True)+'\n')
    print('receipt',receipt['status'],len(receipt['checks']),'checks')
