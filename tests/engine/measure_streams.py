"""Independent GNU dd and fio controls. New files only, never a device provider."""
import argparse
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import subprocess
from tempfile import TemporaryDirectory
from time import monotonic


MIB = 1 << 20


def arguments(tool, mode, length, block):
    if tool == "dd":
        params = (["if=blank","of=image","iflag=fullblock","oflag=direct","conv=fdatasync,notrunc,nocreat"]
                  if mode=="write" else ["if=image","iflag=direct,fullblock"])
        return params+["bs="+str(block)]
    params = ["--name=control","--filename=image","--size="+str(length),"--bs="+str(block),
              "--ioengine=psync","--iodepth=1","--numjobs=1","--thread=1","--direct=1",
              "--allow_file_create=0","--eta=never","--disk_util=0","--output-format=json"]
    if mode=="write":
        return params+["--rw=write","--zero_buffers=1","--scramble_buffers=0","--end_fsync=1"]
    params += ["--rw=read","--readonly"]
    if mode=="compare":
        return params+["--verify=pattern","--verify_pattern=0x00","--verify_fatal=1",
                       "--verify_dump=0","--verify_state_save=0"]
    return params+["--verify=0"]


def counted(tool, mode, size, out, err):
    if tool == "dd":
        return re.findall(r"^([0-9]+) bytes .* copied,",err,re.M)==[str(size)]
    try:
        job, = json.loads(out)["jobs"]
        return (type(job["error"]) is int and job["error"]==0
                and all(type(job[k]["io_bytes"]) is int and job[k]["io_bytes"]==expected
                        for k,expected in (("write",size if mode=="write" else 0),
                                           ("read",0 if mode=="write" else size))))
    except (KeyError, TypeError, ValueError):
        return False


def check(path, size, *, last=0):
    zero = bytes(MIB)
    with path.open("rb") as source:
        for i in range(size//MIB):
            expected = zero if not last or (i+1)*MIB!=size else zero[:-1]+bytes([last])
            if source.read(MIB)!=expected:
                raise AssertionError(("different content",i))
        if source.read(1):
            raise AssertionError("file grew")


def measure(tool, size, block, *, challenge):
    with TemporaryDirectory() as d:
        base = Path(d)
        env = dict(HOME=d,TMPDIR=d,LC_ALL="C",PATH=os.defpath)
        path = base/"image"
        with (base/"blank").open("xb") as blank:
            blank.truncate(size)
        rows = []

        def run(mode, failure=None):
            cmd = [tool]+arguments(tool,mode,size,block)
            start = monotonic()
            result = subprocess.run(cmd, cwd=d, env=env, stdin=subprocess.DEVNULL,
                                    stdout=subprocess.PIPE if tool=="fio" else subprocess.DEVNULL,
                                    stderr=subprocess.PIPE, text=True, timeout=180)
            elapsed = monotonic()-start
            out, err = result.stdout or "", result.stderr
            if failure:
                if result.returncode<=0 or failure not in out+err:
                    raise AssertionError((cmd, result.returncode, out[:300], err[:300]))
            elif result.returncode or not counted(tool,mode,size,out,err):
                raise AssertionError((cmd, result.returncode, out[:300], err[:300]))
            rows.append(dict(argv=cmd, result=result.returncode, expect_error=failure, seconds=elapsed,
                             output_sha256=sha256((out+err).encode()).hexdigest()))

        if challenge:
            run("write","No such file" if tool=="dd" else "allow_file_create")
            if path.exists():
                raise AssertionError("created missing image")
        # Every byte starts nonzero. A successful no-op or partial operation
        # cannot inherit a clean file. Setup and independent checks are untimed.
        with path.open("xb") as stream:
            data = b"\xa5"*MIB
            for _ in range(size//MIB):
                stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
            before = os.fstat(stream.fileno())
        for mode in ("write","read"):
            run(mode)
            if not os.path.samestat(before,path.lstat()):
                raise AssertionError("replaced image")
            check(path,size)
        if challenge and tool=="fio":
            run("compare")
            with path.open("r+b") as stream:
                stream.seek(-1, os.SEEK_END)
                stream.write(b"\x01")
                stream.flush()
                os.fsync(stream.fileno())
            run("compare","bad pattern")
            check(path,size,last=1)
        return dict(size=size,block=block,tool=tool,commands=rows)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--tool",choices=("dd","fio","both"),default="both")
    parser.add_argument("--large",action="store_true",help="Include one GiB buffers")
    options = parser.parse_args()
    if os.geteuid()==0:
        parser.error("Run as an ordinary user")
    results = []
    versions = {}
    matrix = [(64,(8,16,32,64))]
    if options.large:
        matrix.append((1024,(8,64,1024)))
    for tool in (("dd","fio") if options.tool=="both" else (options.tool,)):
        versions[tool] = subprocess.check_output([tool,"--version"],env=dict(PATH=os.defpath,LC_ALL="C"),
                                                 text=True).splitlines()[0]
        for size,blocks in matrix:
            for block in blocks:
                results.append(measure(tool,size*MIB,block*MIB,challenge=size==block==64))
    print(json.dumps(dict(schema=1,scope="disposable regular files",versions=versions,runs=results),
                     sort_keys=True))


if __name__=="__main__":
    main()
