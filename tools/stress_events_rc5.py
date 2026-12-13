#!/usr/bin/env python3
"""Bounded synthetic stream/observation stress; only disposable ordinary files."""
import argparse
import base64
import gc
import hashlib
import io
import json
import os
from pathlib import Path
import resource
import struct
import subprocess
import sys
import tempfile
import time


def raw_chunk(index, size):
    pattern = struct.pack(">Q", index) + b"\x00\xff\n\r'\\\x80\t"
    return (pattern * ((size + len(pattern) - 1) // len(pattern)))[:size]


def usage():
    member = resource.getrusage(resource.RUSAGE_SELF)
    children = resource.getrusage(resource.RUSAGE_CHILDREN)
    return {"cpu_seconds": member.ru_utime + member.ru_stime,
            "peak_rss_kib": member.ru_maxrss,
            "child_cpu_seconds": children.ru_utime + children.ru_stime,
            "child_peak_rss_kib": children.ru_maxrss}


def stream_case(n, size, level):
    from disktest import journal
    expected = {name: [0, hashlib.sha256()] for name in ("stdout", "stderr")}
    with tempfile.TemporaryDirectory(prefix="disktest-stress-regular-") as directory:
        path = Path(directory) / ("evidence.jsonl" if level == "debug" else "evidence.log.txt")
        before = usage()
        started = time.monotonic()
        log = journal.EvidenceLog(level=level, isolated=True)
        log.open(path, lambda fd, st: {"scope": "owned disposable non-device file"})
        stream = log.events
        command_id = "fixture-stream"
        stream.start_command(command_id, ["fixture", "--synthetic"], executable="/synthetic/fixture", simulated=True)
        for i in range(n):
            name = "stdout" if i % 2 == 0 else "stderr"
            payload = raw_chunk(i, size)
            expected[name][0] += len(payload)
            expected[name][1].update(payload)
            stream.native_bytes(command_id, name, payload)
        for name in expected:
            stream.close_stream(command_id, name, complete=True)
        stream.finish_command(command_id, {"status": 0, "simulated": True, "actor_state": "terminated"})
        checkpoint_start = time.monotonic()
        log.checkpoint()
        checkpoint_seconds = time.monotonic() - checkpoint_start
        log.close()
        assert log.closed_cleanly and not log.failed and not stream._streams
        assert log.last_synchronized_sequence == log.last_written_sequence == stream.sequence
        emit_seconds = time.monotonic() - started
        measurement = usage()
        reconstructed = {name: [0, hashlib.sha256()] for name in expected}
        outputs, terminal = 0, 0
        complete = set()
        file_hash = hashlib.sha256()
        verify_start = time.monotonic()
        if level == "debug":
            count, last_kind = 0, None
            with path.open("rb") as f:
                for line in f:
                    file_hash.update(line)
                    count += 1
                    row = json.loads(line)
                    assert row["sequence"] == count
                    assert row["event_id"] == row["session"] + ":" + str(count)
                    kind, payload = row["kind"], row["payload"]
                    if kind == "command.output":
                        data = base64.b64decode(payload["data"], validate=True)
                        name = payload["stream"]
                        assert name in reconstructed and name not in complete
                        state = reconstructed[name]
                        assert payload["offset"] == state[0] and payload["bytes"] == len(data)
                        state[0] += len(data)
                        state[1].update(data)
                        outputs += 1
                    elif kind == "command.stream_close":
                        name = payload["stream"]
                        assert name not in complete and payload["observed_eof"] is True
                        state = reconstructed[name]
                        assert payload["bytes"] == state[0] and payload["sha256"] == state[1].hexdigest()
                        complete.add(name)
                    elif kind == "command.terminal":
                        terminal += 1
                    last_kind = kind
            assert count == stream.sequence and outputs == n * ((size + 65535)//65536)
            assert complete == set(expected) and terminal == 1 and last_kind == "journal.close"
            for name, state in reconstructed.items():
                assert state[0] == expected[name][0] and state[1].hexdigest() == expected[name][1].hexdigest()
            verified = {name:{"bytes":v[0],"sha256":v[1].hexdigest()} for name,v in reconstructed.items()}
        else:
            # Verbose is deliberately not a second raw encoding. Verify
            # observed byte accounting, explicit non-text/capture notices,
            # human closure and one attempted command with one terminal status.
            body = path.read_bytes()
            file_hash.update(body)
            text = body.decode("utf-8")
            assert text.count("  $ fixture --synthetic") == 1
            assert text.count("Exit status: 0") == 1
            assert "close requested; synchronization follows" in text
            assert "exact bytes in Debug" in text
            assert "bytes-literal" not in text and "offset=" not in text and '{"schema"' not in text
            for name, value in expected.items():
                if value[0]:
                    assert "%s (%d observed bytes)" % (name, value[0]) in text
            count, verified = stream.sequence, {name: {"observed_bytes": value[0], "human_view": "non-text notice"}
                                                 for name, value in expected.items()}
        assert not stream._projection.active
        return {"case":"protected-" + level, "status":"passed", "input_chunks":n,
                "chunk_bytes":size, "events":count, "native_bytes":n*size,
                "file_bytes":path.stat().st_size, "file_sha256":file_hash.hexdigest(),
                "verified_streams":verified, "scope": "byte-exact debug" if level == "debug" else "bounded human native view",
                "emit_wall_seconds":emit_seconds, "checkpoint_wall_seconds":checkpoint_seconds,
                "verification_wall_seconds":time.monotonic()-verify_start, "before":before, "after":measurement}


def ledger_case(n):
    from disktest import models, simulation, terminal_ui
    # Do not exhaust the host to demonstrate retained-state growth.
    cap = 512 * 1024 * 1024
    resource.setrlimit(resource.RLIMIT_AS, (cap, cap))
    before = usage()
    runner = simulation.SimRunner("sata-ssd", terminal_ui.UI("never", io.StringIO(), output="concise"))
    runner.set_target_context(runner.device)
    start = time.monotonic()
    completed = 0
    try:
        for i in range(n):
            argv = ["fixture", "--synthetic", str(i)]
            provenance = runner.command_started(argv)
            reply = models.CommandResult(argv, 0, stdout="synthetic observation %d\n" % i,
                                         actor_state="terminated")
            runner.command_finished(reply, provenance)
            completed += 1
        assert len(runner.observations) == len(runner._terminal_observations) == n
        assert not runner.ui.events._streams
        for item in (runner.observations[0], runner.observations[-1]):
            assert runner.terminal_observation(item["command_id"], target=runner.target_context)["complete"]
        state = "passed"
    except MemoryError:
        state = "address-space-budget-exceeded"
        # Release the intentionally retained state so the result can be reported.
        runner = None
        gc.collect()
    return {"case":"synthetic-observation-ledger","status":state,
            "requested_observations":n,"completed_observations":completed,
            "address_space_budget_mib":512,"wall_seconds":time.monotonic()-start,
            "before":before,"after":usage(),"actual_commands":0,"physical_target_access":False}


def main():
    if not __debug__ or sys.platform != "linux":
        raise SystemExit("This Linux evidence harness requires enabled assertions")
    p=argparse.ArgumentParser()
    p.add_argument("--root",type=Path,required=True)
    p.add_argument("--output",type=Path)
    p.add_argument("--worker",choices=("debug","verbose","ledger"))
    p.add_argument("--count",type=int)
    p.add_argument("--size",type=int,default=256)
    a=p.parse_args()
    root=a.root.resolve()
    sys.path.insert(0, str(root / "source"))
    sys.path.insert(0,str(root/"tools"))
    if a.worker:
        if not a.count or not 0 < a.count <= 100000 or not 1 <= a.size <= 131072 or a.count * a.size > 65536000:
            p.error("Worker requires 1..100000 iterations, 1..131072 bytes and at most 65,536,000 bytes per case")
        result=ledger_case(a.count) if a.worker=="ledger" else stream_case(a.count,a.size,a.worker)
        print(json.dumps(result,sort_keys=True))
        return
    if a.output is None:
        p.error("A bounded report requires --output PATH")
    from source_metadata import runtime_binding
    before=runtime_binding(root)
    cases=[(name,n,256) for name in ("debug","verbose") for n in (1000,10000,100000)]
    cases += [("debug",1000,65536),("debug",100,131072)]
    cases += [("ledger",n,256) for n in (1000,10000,100000)]
    results=[]
    for mode,n,size in cases:
        cmd=[sys.executable,"-I","-S","-B",str(Path(__file__).resolve()),"--root",str(root),
             "--worker",mode,"--count",str(n),"--size",str(size)]
        got=subprocess.run(cmd,stdin=subprocess.DEVNULL,capture_output=True,text=True,timeout=240)
        if got.returncode:
            raise RuntimeError("%s %s: %s" % (mode,n,got.stderr[-3000:]))
        row=json.loads(got.stdout);results.append(row)
        print(mode,n,size,row["status"],row.get("emit_wall_seconds",row.get("wall_seconds")),row["after"]["peak_rss_kib"],flush=True)
    assert runtime_binding(root)==before
    passed = all(case["status"] == "passed" for case in results)
    report={"schema":1,**before,"scope":"Synthetic event/observation stress and protected disposable ordinary-file journals; no physical access",
            "harness_sha256":hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
            "runtime_unchanged":True,"status":"passed" if passed else "failed","results":results,
            "limitations":["Linux ru_maxrss is peak per-process KiB, not instantaneous or heap-only memory.",
                           "Measured on this execution host; no hardware throughput or universal constant-memory claim.",
                           "Retained observation ledger intentionally retains full per-command provenance; budget exceedance is a finding, not pass."]}
    a.output.write_text(json.dumps(report,indent=2,sort_keys=True)+"\n")
    if not passed:
        raise SystemExit(1)

if __name__=="__main__":
    main()
