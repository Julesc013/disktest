#!/usr/bin/env python3
"""Measure the RC3 guard loop, invocation journal and release builder without storage targets."""
import argparse
import base64
import hashlib
import io
import json
import math
import os
from pathlib import Path
import platform
import signal
import resource
import subprocess
import sys
import tempfile
import time
from unittest import mock


def run(args, **kwargs):
    return subprocess.run(args, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                          check=True, timeout=100, **kwargs).stdout


def guard(cancel=False):
    from disktest_core import engine as dc
    from runner_fixtures import fixture_runner
    ticks = []
    ui = dc.UI("never", io.StringIO(), output="normal")
    runner = fixture_runner(dc, ui, heartbeat=0)
    runner.tick_check = lambda: ticks.append(time.perf_counter_ns())
    runner.tick_interval = .001
    program = """import json, os, time
empty = json.dumps({'jobs':[{'error':0,'padding':''}]}, separators=(',',':'))
frame = empty.replace('"padding":""','"padding":"'+'x'*(2*1024*1024-len(empty))+'"').encode()
for start in range(0,len(frame),8192):
    os.write(1,frame[start:start+8192])
    os.write(2,b'.'*64)
    time.sleep(.002)
"""
    # The producer is a Python child owned by the fixture. Use the real fio parser
    # without impersonating or dispatching a native disk utility.
    capture_type = dc.CommandOutputCapture
    observed = {}
    class MeasuredCapture(capture_type):
        def __init__(self, limit, fio_json=False):
            super().__init__(limit, fio_json=True)
            observed["capture"] = self

        def feed(self, stream, data):
            if (cancel and stream == "stdout" and self.fio.framing_character_visits >= 1024 * 1024
                    and "requested" not in observed):
                observed["requested"] = time.perf_counter_ns()
                os.kill(os.getpid(), signal.SIGINT)
            return super().feed(stream, data)

    started = time.perf_counter_ns()
    with mock.patch.object(dc, "CommandOutputCapture", MeasuredCapture):
        result = runner.run([sys.executable, "-I", "-S", "-B", "-c", program, "--output-format=json"],
                            timeout=20, display=False, announce=False)
    finished = time.perf_counter_ns()
    assert runner.active is None
    actual = observed["capture"].fio
    if cancel:
        assert result.interrupted and actual.framing_character_visits >= 1024 * 1024
        return {"framing_character_visits":actual.framing_character_visits,
                "signal_to_worker_settlement_ms":(finished-observed["requested"])/1e6,
                "returncode":result.returncode, "worker_state":result.actor_state}
    assert result.returncode == 0 and not result.interrupted and actual.frames == 1
    assert len(json.loads(result.stdout)["jobs"][0]["padding"]) > 2_000_000
    gaps = [(b-a)/1e6 for a,b in zip(ticks,ticks[1:])]
    assert len(gaps) >= 100
    return {"tick_count": len(ticks), "gaps_ms": gaps, "max_gap_ms": max(gaps),
            "p99_gap_ms": sorted(gaps)[math.ceil(.99*len(gaps))-1],
            "first_tick_ms": (ticks[0]-started)/1e6, "fio_frames": actual.frames,
            "framing_character_visits":actual.framing_character_visits,
            "scope": "One supervised synthetic 2 MiB fio JSON frame during continuous stdout/stderr traffic"}


def journal(count, level):
    from disktest_core import engine as dc
    payload = bytes(range(256))*16
    digest = hashlib.sha256(payload).hexdigest()
    log = dc.EvidenceLog(level=level)
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "observation.jsonl"
        if level == "none":
            log.discard()
        else:
            log.open(str(path), lambda fd, st: True)
        events = log.events
        start = time.perf_counter()
        cpu = os.times()
        for index in range(count):
            cid = "synthetic-" + str(index)
            events.start_command(cid, ["synthetic", str(index)])
            events.native_bytes(cid, "stdout", payload)
            events.close_stream(cid, "stdout")
            events.close_stream(cid, "stderr")
            events.finish_command(cid, {"status":0})
        log.close()
        elapsed = time.perf_counter() - start
        end = os.times()
        expected_sequence, raw_chunks = 1, 0
        if level == "none":
            assert list(Path(tmp).iterdir()) == [] and log.buffered_records == 0
        else:
            with path.open() as stream:
                for line in stream:
                    event = json.loads(line)
                    assert event["sequence"] == expected_sequence
                    expected_sequence += 1
                    p = event["payload"]
                    if event["kind"] == "command.output":
                        assert p["offset"] == 0 and p["bytes"] == len(payload)
                        assert base64.b64decode(p["data"],validate=True) == payload
                        raw_chunks += 1
                    if event["kind"] == "command.stream_close" and p["stream"] == "stdout":
                        assert p["sha256"] == digest
            assert raw_chunks == count and log.closed_cleanly
        return {"commands":count,"level":level,"generated_events":events.sequence,
                "verified_file_events":expected_sequence-1,"native_bytes":len(payload)*count,
                "journal_bytes":path.stat().st_size if path.exists() else 0,
                "elapsed_seconds":elapsed,"cpu_seconds_parent_and_waited_children":
                sum(end[:4])-sum(cpu[:4]), "peak_rss_kib":resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
                "writer_peak_rss_kib":resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss}


def package(count):
    import build_release as builder
    with tempfile.TemporaryDirectory() as tmp:
        base = Path(tmp)
        root, dist = base/"source", base/"dist"
        (root/"docs").mkdir(parents=True)
        (root/"disktest.py").write_text('VERSION = "0.0.1"\n')
        (root/"README.md").write_text('Synthetic benchmark\n')
        for i in range(count):
            (root/"docs"/("%05d.txt" % i)).write_text("Synthetic payload %d\n" % i)
        run(["git","init","-q",str(root)])
        run(["git","-C",str(root),"add","."])
        run(["git","-C",str(root),"-c","user.name=fixture","-c","user.email=fixture@example.invalid",
             "commit","-qm","Disposable build fixture"])
        original = subprocess.Popen
        processes = []
        def observed(argv, *args, **kwargs):
            processes.append(list(argv))
            return original(argv,*args,**kwargs)
        results = []
        for iteration in range(2):
            processes.clear()
            t = time.perf_counter()
            with mock.patch.object(subprocess,"Popen",side_effect=observed):
                archive, manifest = builder.build_release(root,dist)
            results.append({"wall_seconds":time.perf_counter()-t, "git_processes":len(processes),
                            "batch_readers":sum(row[-2:]==["cat-file","--batch"] for row in processes),
                            "bytes":archive.stat().st_size, "sha256":hashlib.sha256(archive.read_bytes()).hexdigest()})
            assert len(manifest["files"]) == count+2 and results[-1]["batch_readers"] == 1
        assert results[0]["sha256"] == results[1]["sha256"]
        return {"additional_fixture_files":count,"rebuilds":results,
                "peak_rss_kib":resource.getrusage(resource.RUSAGE_SELF).ru_maxrss}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root",type=Path,required=True)
    parser.add_argument("--case", choices=("guard","cancel","journal","package"))
    parser.add_argument("--size",type=int,default=0)
    parser.add_argument("--level",choices=("none","debug"),default="debug")
    args = parser.parse_args()
    root = args.root.resolve()
    sys.path[:0] = [str(root),str(root/"tools"),str(root/"tests")]
    if args.case:
        if args.case in ("guard","cancel"):
            value = guard(cancel=args.case == "cancel")
        elif args.case == "journal":
            value = journal(args.size,args.level)
        else:
            value = package(args.size)
    else:
        tests = [["--case","guard"], ["--case","cancel"]]
        tests += [["--case","journal","--size",str(n),"--level",level] for n in (200,2000) for level in ("none","debug")]
        tests += [["--case","package","--size",str(n)] for n in (100,1000,10000)]
        from source_metadata import runtime_binding
        value = {**runtime_binding(root), "harness_sha256":hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
                 "host":platform.platform(),"python":sys.version,"commit":run(["git","-C",str(root),"rev-parse","HEAD"]).decode().strip(),
                 "physical_hardware":False,"measurements":[]}
        for arguments in tests:
            output = run([sys.executable,"-I","-S","-B",str(Path(__file__).resolve()),"--root",str(root)]+arguments)
            value["measurements"].append({"arguments":arguments,"result":json.loads(output)})
    print(json.dumps(value, sort_keys=True, indent=2))
