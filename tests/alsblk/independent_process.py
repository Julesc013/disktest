#!/usr/bin/env python3
"""Black-box, read-only validation of the portable lsblk version 2.0.

Only mock backends and temporary config files are executed. No live block-device
query is needed. PTY tests measure terminal routing, not hardware performance.
The candidate is copied byte-for-byte into a system temporary directory and made
executable there, so ZIP extraction permissions and install-directory writability
do not affect the process fixtures. Use --output for a writable evidence path.
"""
from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor
import fcntl
import hashlib
import json
import os
from pathlib import Path
import pty
import signal
import struct
import subprocess
import sys
import tempfile
import termios
import traceback

ROOT = Path(__file__).resolve().parent
DEFAULT_TARGET = ROOT.parents[1] / "source/alsblk/lsblk-auto.py"
CONFIG = """MARGIN 1
PADDING 1
FALLBACK_WIDTH 120
TREE unicode
NAME 1000 0 0 none left yes
SIZE 900 0 0 none right no
MODEL 800 0 0 none left no
"""
FIXTURE = {"blockdevices": [
    {"name": "sda", "size": "1T", "model": "Model A", "children": [
        {"name": "sda1", "size": "1T", "model": None}]}]}
MOCK = r'''#!/usr/bin/env python3
import json, os, signal, sys
from pathlib import Path
spec = json.loads(Path(os.environ["MOCK_SPEC"]).read_text())
args = sys.argv[1:]
with open(os.environ["MOCK_LOG"], "a") as stream:
    stream.write(json.dumps({"argv": args, "LC_ALL": os.environ.get("LC_ALL")}) + "\n")
available = spec.get("available", ["NAME", "SIZE", "MODEL"])
if "--list-columns" in args:
    if spec.get("old"):
        print("lsblk: unrecognized option '--list-columns'", file=sys.stderr)
        sys.exit(1)
    print(json.dumps({"lsblk-columns": [{"holder": c} for c in available]}))
    sys.exit(0)
if args == ["--help"]:
    print("Usage: lsblk [options] [<device> ...]\nAvailable output columns:")
    for col in available:
        print("  " + col + " description of column")
    print("\nFor more details see lsblk(8).")
    sys.exit(0)
if args == ["--version"]:
    print("lsblk from util-linux 2.41.5 (synthetic backend)")
    sys.exit(0)
if "--json" in args and ("--output" in args or "-o" in args):
    if spec.get("query_error"):
        print(spec["query_error"], file=sys.stderr)
        sys.exit(spec.get("query_status", 32))
    flag = "--output" if "--output" in args else "-o"
    requested = args[args.index(flag)+1].split(",")
    missing = [c for c in requested if c not in available]
    if missing:
        print("lsblk: unknown column: " + missing[0], file=sys.stderr)
        sys.exit(1)
    if "raw_json" in spec:
        print(spec["raw_json"])
    else:
        print(json.dumps(spec.get("fixture", {"blockdevices": []})))
    sys.exit(0)
if spec.get("native_signal"):
    os.kill(os.getpid(), spec["native_signal"])
print(json.dumps({"native_args": args, "native": True,
                  "LC_ALL": os.environ.get("LC_ALL"), "pid": os.getpid(),
                  "stdin": sys.stdin.read() if spec.get("read_stdin") else None}))
sys.exit(spec.get("native_status", 0))
'''


class Rig:
    def __init__(self, target: Path, directory: Path):
        self.target = target
        self.directory = directory
        self.backend = directory / "native-lsblk"
        self.backend.write_text(MOCK)
        self.backend.chmod(0o755)
        self.specfile = directory / "spec.json"
        self.logfile = directory / "calls.jsonl"
        self.configfile = directory / "lsblk-auto.conf"
        self.configfile.write_text(CONFIG)
        self.env = dict(os.environ, LSBLK_AUTO_REAL=str(self.backend),
                        LSBLK_AUTO_CONFIG=str(self.configfile),
                        MOCK_SPEC=str(self.specfile), MOCK_LOG=str(self.logfile))
        self.spec = {"fixture": FIXTURE}

    def run(self, args=(), *, spec=None, config=None, env=None, tty_width=None, input_text=None):
        self.logfile.write_text("")
        self.specfile.write_text(json.dumps(self.spec if spec is None else spec))
        self.configfile.write_text(CONFIG if config is None else config)
        environ = self.env | (env or {})
        cmd = [str(self.target), *args]
        if tty_width is None:
            proc = subprocess.run(cmd, env=environ, text=True, capture_output=True,
                                  encoding="utf-8", errors="replace", timeout=10, input=input_text)
            stdout, stderr, status = proc.stdout, proc.stderr, proc.returncode
        else:
            master, slave = pty.openpty()
            try:
                fcntl.ioctl(slave, termios.TIOCSWINSZ,
                            struct.pack("HHHH", 24, tty_width, 0, 0))
                proc = subprocess.Popen(cmd, env=environ, stdout=slave,
                                        stderr=subprocess.PIPE, close_fds=True)
                os.close(slave)
                slave = -1
                _, error_bytes = proc.communicate(timeout=10)
                chunks = []
                while True:
                    try:
                        chunk = os.read(master, 65536)
                    except OSError:
                        break
                    if not chunk:
                        break
                    chunks.append(chunk)
                stdout = b"".join(chunks).decode("utf-8", "replace").replace("\r\n", "\n")
                stderr = error_bytes.decode("utf-8", "replace")
                status = proc.returncode
            finally:
                os.close(master)
                if slave >= 0:
                    os.close(slave)
        calls = [json.loads(s) for s in self.logfile.read_text().splitlines()]
        return {"status": status, "stdout": stdout, "stderr": stderr, "calls": calls}


def assert_clean_error(result, phrase=None):
    assert result["status"] != 0, result
    assert "Traceback" not in result["stderr"], result
    if phrase:
        assert phrase.lower() in result["stderr"].lower(), result


def data_calls(result):
    return [call for call in result["calls"] if "--output" in call["argv"] or "-o" in call["argv"]]


def tests(rig):
    def passthrough():
        args = ["--output", "NAME,MODEL", "/dev/a b", "literal*", "$(echo not-executed)"]
        r = rig.run(args, spec={"native_status": 37},
                    env={"LSBLK_AUTO_CONFIG": str(rig.directory / "absent.conf")})
        assert r["status"] == 37 and json.loads(r["stdout"])["native_args"] == args, r
        assert len(r["calls"]) == 1, r
        return r
    yield "native arguments and status bypass missing adaptive config", passthrough

    def native_process_semantics():
        r = rig.run(["--version-mock"], spec={"read_stdin": True},
                    env={"LC_ALL": "C"}, input_text="stdin remains native\n")
        observed = json.loads(r["stdout"])
        assert observed["LC_ALL"] == "C" and observed["stdin"] == "stdin remains native\n", r
        signalled = rig.run(["--version-mock"], spec={"native_signal": 15})
        assert signalled["status"] == -15, signalled
        return {"environment_and_stdin": r, "native_signal": signalled}
    yield "native passthrough preserves environment, stdin and signal termination", native_process_semantics

    def native_sigpipe():
        helper = rig.directory / "native-sigpipe"
        helper.write_text('#!/bin/sh\nkill -s PIPE "$$"\nexit 41\n')
        helper.chmod(0o755)
        baseline = subprocess.run([str(helper)], capture_output=True)
        ignored = subprocess.run([str(helper)], capture_output=True,
                                 preexec_fn=lambda: signal.signal(signal.SIGPIPE, signal.SIG_IGN))
        assert baseline.returncode == -signal.SIGPIPE and ignored.returncode == 41, {
            "default": baseline.returncode, "ignored": ignored.returncode}
        observed = rig.run(["--version-mock"], env={"LSBLK_AUTO_REAL": str(helper)})
        assert observed["status"] == -signal.SIGPIPE, observed
        return {"native_default_status": baseline.returncode,
                "native_deliberately_ignored_status": ignored.returncode,
                "through_wrapper": observed}
    yield "native exec restores SIGPIPE instead of inheriting Python's ignored disposition", native_sigpipe

    def piped_bare():
        r = rig.run()
        assert r["status"] == 0 and r["stdout"].startswith("NAME") and "sda" in r["stdout"], r
        assert len(r["calls"]) == len(data_calls(r)) == 1, r
        return r
    yield "bare non-TTY invocation preserves original adaptive behavior", piped_bare

    def tty_bare():
        r = rig.run(tty_width=80, env={"COLUMNS": "5"})
        assert r["status"] == 0 and "NAME" in r["stdout"] and "MODEL" in r["stdout"].splitlines()[0], r
        assert len(r["calls"]) == len(data_calls(r)) == 1, r
        return r
    yield "bare TTY adapts with live PTY width before stale COLUMNS", tty_bare

    def explicit_devices():
        r = rig.run(["--auto", "--width", "80", "--", "/dev/a b", "-unusual"])
        assert r["status"] == 0 and len(r["calls"]) == 1, r
        assert data_calls(r)[0]["argv"][-3:] == ["--", "/dev/a b", "-unusual"], r
        return r
    yield "explicit adaptive device operands retain boundaries and option terminator", explicit_devices

    def missing_config():
        r = rig.run(["--auto", "--config", str(rig.directory / "absent.conf")])
        assert_clean_error(r)
        assert not data_calls(r), r
        return r
    yield "missing explicitly selected config fails before inventory collection", missing_config

    def optional_capability():
        r = rig.run(["--auto", "--width", "80"], spec={"fixture": FIXTURE, "available": ["NAME", "SIZE"]})
        assert r["status"] == 0 and "MODEL" not in r["stdout"].splitlines()[0], r
        assert "MODEL" in r["stderr"] and len(data_calls(r)) == 2, r
        return r
    yield "unsupported optional column is diagnosed and omitted on retry", optional_capability

    def required_capability():
        r = rig.run(["--auto"], spec={"fixture": FIXTURE, "available": ["NAME", "SIZE"]},
                    config=CONFIG.replace("MODEL 800 0 0 none left no", "MODEL 800 0 0 none left yes"))
        assert_clean_error(r, "MODEL")
        assert len(data_calls(r)) == 1, r
        return r
    yield "unsupported required column fails without a misleading reduced retry", required_capability

    def required_null():
        fixture = {"blockdevices": [{"name": "sda", "size": "1T", "model": None}]}
        r = rig.run(["--auto", "--width", "80"], spec={"fixture": fixture},
                    config=CONFIG.replace("MODEL 800 0 0 none left no", "MODEL 800 0 0 none left yes"))
        assert r["status"] == 0 and "MODEL" in r["stdout"].splitlines()[0], r
        return r
    yield "required column remains visible when its observed value is null", required_null

    def permission_error():
        r = rig.run(["--auto"], spec={"query_error": "lsblk: /dev/mock: Permission denied", "available": ["NAME"]})
        assert_clean_error(r, "Permission denied")
        assert len(r["calls"]) == 1, r
        return r
    yield "ordinary native query failure is not masked by capability fallback", permission_error

    def error_controls():
        r = rig.run(["--auto"], spec={"query_error": "lsblk: bad \x1b[31mname\u202e", "available": ["NAME"]})
        assert_clean_error(r)
        assert all(c not in r["stderr"] for c in ["\x1b", "\u202e"]), r
        return r
    yield "adaptive backend errors escape terminal and bidi controls", error_controls

    def old_capability():
        r = rig.run(["--auto"], spec={"fixture": FIXTURE, "available": ["NAME", "SIZE"], "old": True})
        assert r["status"] == 0 and "MODEL" not in r["stdout"].splitlines()[0], r
        assert any(c["argv"] == ["--help"] and c["LC_ALL"] == "C" for c in r["calls"]), r
        return r
    yield "older native help fallback is locale-controlled and functional", old_capability

    def bad_shapes():
        evidence = []
        for raw in ["null", "[]", '{"blockdevices":null}', '{"blockdevices":[null]}',
                    '{"blockdevices":[{"name":"sda","children":"invalid"}]}']:
            r = rig.run(["--auto"], spec={"raw_json": raw})
            assert_clean_error(r)
            evidence.append({"input": raw, "status": r["status"], "stderr": r["stderr"]})
        return evidence
    yield "incorrect JSON root and recursive node shapes produce concise errors", bad_shapes

    def controls():
        fixture = {"blockdevices": [{"name": "sda", "size": "1T", "model": "A\x1b[31mB\u202eC\u2066D\nE\u2028F\u2029G"}]}
        r = rig.run(["--auto", "--width", "200"], spec={"fixture": fixture},
                    config=CONFIG + "ESCAPE_FORMAT_CONTROLS 1\n")
        assert r["status"] == 0, r
        assert all(c not in r["stdout"] for c in ["\x1b", "\u202e", "\u2066", "\u2028", "\u2029"]), r
        assert all(code in r["stdout"].lower() for code in ["202e", "2066", "2028", "2029"]), r
        assert len(r["stdout"].splitlines()) == 2, r
        return r
    yield "opt-in format-control escaping shows bidi and Unicode separators as visible text", controls

    def original_unicode_controls():
        text = "A\x1b[31mB\u202eC\u2066D\nE\u2028F\u2029G"
        fixture = {"blockdevices": [{"name": "sda", "size": "1T", "model": text}]}
        r = rig.run(["--auto", "--width", "200"], spec={"fixture": fixture})
        assert r["status"] == 0 and "\x1b" not in r["stdout"], r
        assert all(c in r["stdout"] for c in ["\u202e", "\u2066", "\u2028", "\u2029"]), r
        assert r["stdout"].count("\n") == 2, r
        return r
    yield "default table preserves original bidi and Unicode separator characters", original_unicode_controls

    def required_overflow():
        fixture = {"blockdevices": [{"name": "x" * 84, "size": "1T"}]}
        r = rig.run(["--auto", "--width", "40"], spec={"fixture": fixture})
        assert r["status"] == 0 and "x" * 84 in r["stdout"], r
        assert any(word in r["stderr"].lower() for word in ["exceed", "overflow", "wider", "cannot fit"]), r
        return r
    yield "required full-width content is retained with an overflow warning", required_overflow

    def truthful_query():
        r = rig.run(["--auto", "--width", "9", "--explain"])
        assert r["status"] == 0, r
        diagnostic = r["stdout"] + r["stderr"]
        assert "NAME,SIZE,MODEL" in diagnostic, r
        assert len(data_calls(r)) == 1, r
        return r
    yield "explanation exposes all collected fields despite narrower rendered subset", truthful_query

    def invalid_override():
        r = rig.run(["--version"], env={"LSBLK_AUTO_REAL": str(rig.directory / "no-native")})
        assert_clean_error(r)
        assert not r["calls"], r
        return r
    yield "invalid explicit native path is rejected without implicit substitution", invalid_override

    def same_inode():
        evidence = []
        for kind in ["self", "symlink", "hardlink"]:
            path = rig.target
            if kind != "self":
                path = rig.directory / ("recursion-" + kind)
                if kind == "symlink":
                    path.symlink_to(rig.target)
                else:
                    os.link(rig.target, path)
            r = rig.run(["--version"], env={"LSBLK_AUTO_REAL": str(path)})
            assert_clean_error(r, "backend resolves to this wrapper")
            assert not r["calls"], r
            evidence.append({"kind": kind, "status": r["status"], "stderr": r["stderr"]})
        return evidence
    yield "native resolver rejects direct, symlink and hardlink self recursion", same_inode

    def invalid_width():
        evidence = []
        for width in ["0", "-1", "10001", "nonsense"]:
            r = rig.run(["--auto", "--width", width])
            assert_clean_error(r)
            assert not data_calls(r), r
            evidence.append({"width": width, "status": r["status"], "stderr": r["stderr"]})
        return evidence
    yield "invalid explicit width is rejected before inventory collection", invalid_width

    def concurrent_isolation():
        def worker(width):
            directory = rig.directory / ("concurrent-" + str(width))
            directory.mkdir()
            separate = Rig(rig.target, directory)
            return separate.run(["--auto", "--width", str(width)])
        with ThreadPoolExecutor(max_workers=2) as executor:
            narrow, wide = list(executor.map(worker, [9, 80]))
        assert narrow["status"] == wide["status"] == 0, [narrow, wide]
        assert "MODEL" not in narrow["stdout"].splitlines()[0], narrow
        assert "MODEL" in wide["stdout"].splitlines()[0], wide
        assert len(narrow["calls"]) == len(wide["calls"]) == 1, [narrow, wide]
        return {"narrow": narrow, "wide": wide}
    yield "concurrent independent invocations retain their own config and width state", concurrent_isolation

    def redirected_controlling_terminal():
        rig.logfile.write_text("")
        rig.specfile.write_text(json.dumps({"fixture": FIXTURE}))
        master, slave = pty.openpty()
        fcntl.ioctl(slave, termios.TIOCSWINSZ, struct.pack("HHHH", 24, 80, 0, 0))
        def establish_terminal():
            os.setsid()
            fcntl.ioctl(slave, termios.TIOCSCTTY, 0)
        try:
            process = subprocess.run([str(rig.target)], env=rig.env,
                                     preexec_fn=establish_terminal, pass_fds=(slave,),
                                     text=True, capture_output=True, timeout=10)
            observed = process.stdout
            calls = [json.loads(s) for s in rig.logfile.read_text().splitlines()]
            assert process.returncode == 0 and observed.startswith("NAME") and "MODEL" in observed, observed
            assert len(calls) == 1 and "--output" in calls[0]["argv"], calls
            return {"status": process.returncode, "stdout": process.stdout, "calls": calls}
        finally:
            os.close(master)
            os.close(slave)
    yield "redirected adaptive output retains original controlling-terminal behavior", redirected_controlling_terminal


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--target", type=Path, default=DEFAULT_TARGET)
    parser.add_argument("--output", type=Path, default=Path("evidence/alsblk/independent_process_results.json"))
    args = parser.parse_args()
    results = []
    target = args.target.resolve()
    source = target.read_bytes()
    source_digest = hashlib.sha256(source).hexdigest()
    with tempfile.TemporaryDirectory(prefix="lsblk-mock-") as temp:
        copy = Path(temp) / "lsblk-auto.py"
        copy.write_bytes(source)
        copy.chmod(0o755)
        assert copy.read_bytes() == source
        rig = Rig(copy, Path(temp))
        for name, test in tests(rig):
            try:
                evidence = test()
                results.append({"name": name, "passed": True, "evidence": evidence})
                print("PASS:", name)
            except Exception as exc:
                results.append({"name": name, "passed": False, "error": str(exc),
                                "traceback": traceback.format_exc()})
                print("FAIL:", name, "—", str(exc))
    report = {"scope": "mock-native and PTY behavior; no real hardware benchmark",
              "python": sys.version, "target": str(target),
              "target_sha256": source_digest,
              "target_mode": oct(target.stat().st_mode & 0o777),
              "execution": "byte-identical executable copy in system temporary directory",
              "execution_copy_sha256": source_digest,
              "passed": sum(r["passed"] for r in results), "total": len(results),
              "results": results}
    args.output.write_text(json.dumps(report, indent=2) + "\n")
    print(f"{report['passed']}/{report['total']} validation cases passed")
    return int(report["passed"] != report["total"])


if __name__ == "__main__":
    raise SystemExit(main())
