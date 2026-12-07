#!/usr/bin/env python3
"""RC5 finishing audit: exact synthetic projection streams and authored Python.

No real storage target, network, package installation or physical test.
A named function witness is a lower bound for the test runner's own process;
it is not branch/path coverage and excludes separately executed subprocesses.
"""
import argparse
import ast
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import threading
import unittest

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "tools"))
sys.path.insert(0, str(ROOT))
from source_metadata import runtime_binding
from audit_baseline import verify_events


def require(condition, explanation):
    if not condition:
        raise ValueError(explanation)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def matrix(folder):
    data = json.loads((folder/"baseline.json").read_text())
    require(data["runtime_unchanged"] is True and data["runtime_binding"] == runtime_binding(ROOT),
            "Projection audit binds different runtime bytes")
    expected = {(s,d,l) for s in ("sata-ssd","flush-error")
                for d in ("concise","normal","verbose","debug")
                for l in ("none","concise","normal","verbose","debug")}
    rows = data["matrix"]
    require(len(rows)==len(expected) and {(r["scenario"],r["display"],r["log_level"]) for r in rows}==expected,
            "Matrix scope changed")
    checks=[]
    def records(raw):
        rows=[json.loads(line) for line in raw.splitlines()]
        require(bool(rows) and [r["sequence"] for r in rows]==list(range(1,len(rows)+1)),
                "Incomplete invocation JSONL")
        session=rows[0]["session"]
        require(all(r["session"]==session and r["event_id"]==session+":"+str(r["sequence"])
                    for r in rows), "Mixed/duplicated event identity")
        require(not verify_events(rows)["errors"], "Command lifecycle/stream digest failure")
        starts={r["payload"]["key"] for r in rows if r["kind"]=="stage.start"}
        terminals=[r["payload"] for r in rows if r["kind"]=="stage.terminal"]
        require(len({r["key"] for r in terminals})==len(terminals)
                and starts=={r["key"] for r in terminals if r["attempted"]}, "Stage lifecycle mismatch")
        return rows
    for r in rows:
        s,d,l=r["scenario"],r["display"],r["log_level"]
        name="-".join((s,d,l))
        base=folder/"matrix"/name
        stdout,stderr=(base/"process.stdout").read_bytes(),(base/"process.stderr").read_bytes()
        exit_code=0 if s=="sata-ssd" else 3
        verdict="PASS — Required tests completed" if exit_code==0 else "Testing incomplete: connection needs attention"
        require(r["exit_code"]==r["expected_exit"]==exit_code and
                sha(stdout)==r["stdout_sha256"] and sha(stderr)==r["stderr_sha256"] and not stderr,
                "Unexpected actual process exit or raw stream change: "+name)
        events=records(stdout) if d=="debug" else None
        if events is not None:
            messages=" ".join(str(e["payload"].get("text","")) for e in events if e["kind"]=="message")
            finish=[e["payload"] for e in events if e["kind"]=="invocation.finish"]
            require(len(finish)==1 and finish[0]["exit_before_delivery"]==exit_code,
                    "Changed canonical invocation result: "+name)
        else:
            messages=stdout.decode("utf-8")
        require(verdict in " ".join(messages.split()) and "Why:" in messages and "Next:" in messages,
                "Output level changed final result/guidance: "+name)
        logfile=base/"activity.log"
        require(logfile.is_file()==r["log_exists"]==(l!="none"), "File logging choice not independent: "+name)
        if l=="none":
            require({p.name for p in base.iterdir()}=={"process.stdout","process.stderr"},
                    "Explicit none unexpectedly retained files: "+name)
        else:
            log=logfile.read_bytes()
            require(sha(log)==r["log_sha256"], "Changed activity bytes: "+name)
            if l=="debug":
                stored=records(log)
                require(stored[-1]["kind"]=="journal.close", "Missing complete close")
                if events is not None:
                    require(stored==events[:len(stored)] and events[-1]["kind"]=="journal.delivery"
                            and events[-1]["payload"]["status"]=="synchronized",
                            "Screen and complete log differ before independent close receipt")
            else:
                text=log.decode("utf-8")
                require("journal.close" in text and (("command.output" in text)==(l=="verbose")),
                        "Summary/full projection scope not independent: "+name)
        checks.append({"case":name,"exit":exit_code,"display":d,"log_level":l,"status":"passed"})
    edges=data["edge_cases"]
    for name in ("debug-invalid-preferences","interactive-debug-without-control",
                 "debug-rejected-argument","doctor-json-debug"):
        edge=edges[name]; raw=(folder/"edge"/(name+".stdout")).read_bytes()
        require(edge["exit_code"]==2 and sha(raw)==edge["stdout_sha256"],"Early rejection changed: "+name)
        if name in ("debug-rejected-argument","doctor-json-debug"):
            require(not raw, "Parser rejection polluted stdout")
        else:
            observed=[json.loads(line) for line in raw.splitlines()]
            require([r["sequence"] for r in observed]==list(range(1,len(observed)+1)) and
                    not any(r["kind"]=="command.start" for r in observed), "Rejected request reached native work")
    for name in ("doctor-json-normal","doctor-json-verbose","doctor-json-logged"):
        row=edges[name]; raw=(folder/"edge"/(name+".stdout")).read_bytes()
        obj=json.loads(raw)
        require(row["exit_code"]==0 and sha(raw)==row["stdout_sha256"]
                and obj["target_accessed"] is False and obj["operation_authorization"] is False,
                "Doctor JSON document boundary changed: "+name)
    require(edges["doctor-json-logged"].get("doctor_report_event_present") is True and
            not edges["doctor-json-logged"]["log_events"]["errors"], "Doctor log scope not observed")
    projection=data["projection_observations"]
    require(all(projection[key] for key in ("verbose_includes_resolved_executable","verbose_includes_supplied_input",
                    "verbose_retains_exact_elapsed_value")) and
            projection["editor_debug_transition"]["output_level"]=="normal",
            "Complete human projection or debug/control transition changed")
    return {"scope":"40 synthetic success/held display/log combinations; seven actual entry edge cases; no physical access",
            "status":"passed","cases":checks,"edge_cases":7,"intake_report_sha256":sha((folder/"baseline.json").read_bytes()),
            **runtime_binding(ROOT)}


def source_surface():
    paths=subprocess.check_output(["git","-C",str(ROOT),"ls-files","*.py"],text=True).splitlines()
    files=[]; targets={}
    for name in paths:
        path=ROOT/name
        raw=path.read_bytes()
        text=raw.decode("utf-8")
        tree=ast.parse(text,filename=name,feature_version=(3,8))
        compile(text,name,"exec",dont_inherit=True)  # No import or execution.
        definitions=[]
        for node in ast.walk(tree):
            if isinstance(node,(ast.FunctionDef,ast.AsyncFunctionDef)):
                line=min([node.lineno]+[d.lineno for d in node.decorator_list])
                definitions.append({"name":node.name,"line":line})
                targets[(name,line,node.name)]=True
        files.append({"path":name,"sha256":sha(raw),"named_functions":len(definitions),
                      "classes":sum(isinstance(n,ast.ClassDef) for n in ast.walk(tree)),
                      "definitions":sorted(definitions,key=lambda n:n["line"])})
    return {"status":"passed","grammar_floor":"Python 3.8","compiled_with":sys.version.split()[0],
            "files":files,"file_count":len(files),"named_functions":sum(f["named_functions"] for f in files)},targets


def witness(targets):
    """Optional named-call witness; child processes intentionally not instrumented."""
    calls=set()
    file_cache={}
    root=str(ROOT)+os.sep
    def profile(frame,event,arg):
        if event!="call": return
        code=frame.f_code
        filename=code.co_filename
        if filename not in file_cache:
            file_cache[filename]=filename[len(root):] if filename.startswith(root) else None
        rel=file_cache[filename]
        key=(rel,code.co_firstlineno,code.co_name)
        if key in targets: calls.add(key)
    sys.path.insert(0,str(ROOT/"tests"))
    previous=os.environ.get("XDG_STATE_HOME")
    with tempfile.TemporaryDirectory(prefix="disktest-call-witness-") as directory:
        os.environ["XDG_STATE_HOME"]=directory
        try:
            suite=unittest.defaultTestLoader.discover(str(ROOT/"tests"))
            threading.setprofile(profile); sys.setprofile(profile)
            # Ordinary worker processes and native commands are qualified
            # separately; avoid changing their timing by inheriting profiling.
            os.register_at_fork(after_in_child=lambda: sys.setprofile(None))
            try:
                result=unittest.TextTestRunner().run(suite)
            finally:
                sys.setprofile(None); threading.setprofile(None)
        finally:
            if previous is None: os.environ.pop("XDG_STATE_HOME",None)
            else: os.environ["XDG_STATE_HOME"]=previous
    def records(values):
        return [{"path":p,"line":n,"name":f} for p,n,f in sorted(values)]
    return {"scope":"In-process named-function call witness only; not branch/path coverage; excludes child/subprocess calls",
            "methods":result.testsRun,"failures":len(result.failures),"errors":len(result.errors),"skips":len(result.skipped),
            "observed":len(calls),"not_observed_in_parent":len(set(targets)-calls),
            "observed_definitions":records(calls),"unobserved_definitions":records(set(targets)-calls)}


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--matrix",type=Path)
    p.add_argument("--output",type=Path,required=True)
    p.add_argument("--witness-suite",action="store_true")
    a=p.parse_args()
    surface,targets=source_surface()
    result={"schema":1,**runtime_binding(ROOT),"physical_qualification":False,"python_surface":surface}
    if a.matrix: result["projection_matrix"]=matrix(a.matrix.resolve())
    if a.witness_suite: result["call_witness"]=witness(targets)
    a.output.write_text(json.dumps(result,indent=2)+"\n")
    print("Parsed/compiled",surface["file_count"],"tracked Python files;",surface["named_functions"],"named functions;",
          "matrix",len(result.get("projection_matrix",{}).get("cases",[])))
