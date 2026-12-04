#!/usr/bin/env python3
"""Reproduce the RC3 audit's bounded, synthetic-only performance observations.

No DiskTest device/doctor route is admitted. The checksum control builds two
temporary local Git snapshots; neither this checkout nor a remote is modified.
Python 3.8+ standard library. Run each section separately to bound wall time.
"""
import argparse
import collections
import datetime
import hashlib
import importlib.util
import io
import json
import os
from pathlib import Path
import platform
import statistics
import subprocess
import sys
import tempfile
import time
import zipfile

AUDITED_COMMIT = "510379f6a7bea72c06e3ef858600e8952b6e4f15"
RUNTIME_SHA256 = "13d0681c807627d29d5c6b451ff1ba04b4b43f02c069164e7301db27922b4feb"
ROOT = Path(__file__).resolve().parents[4]


def digest(data):
    return hashlib.sha256(data).hexdigest()


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, str(path))
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


def run(argv, cwd=None, timeout=40):
    result = subprocess.run(argv, cwd=str(cwd) if cwd else None,
                            stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                            timeout=timeout, check=False)
    if result.returncode:
        raise RuntimeError("Command failed: %r: %s" %
                           (argv, result.stderr.decode("utf-8", "backslashreplace")[-1000:]))
    return result.stdout


def summary(samples, keys):
    return {key: {"median": statistics.median(row[key] for row in samples),
                  "min": min(row[key] for row in samples),
                  "max": max(row[key] for row in samples)} for key in keys}


def timed(function, repeats=3):
    samples = []
    for _ in range(repeats):
        wall, cpu = time.perf_counter(), time.process_time()
        extra = function()
        row = {"wall_seconds": time.perf_counter() - wall,
               "cpu_seconds": time.process_time() - cpu}
        row.update(extra)
        samples.append(row)
    return {"samples": samples, "summary": summary(samples, ("wall_seconds", "cpu_seconds"))}


def micro(root):
    runtime = load("rc3_audit_runtime", root / "disktest.py")
    output = {"fio": [], "wrapping": [], "scope":
              "Pure synthetic parser/renderer inputs; timing excludes import; no native worker."}
    sizes_and_chunks = [(size, chunk) for size in (16384, 32768, 65536, 131072, 262144)
                        for chunk in (1024, size)]
    sizes_and_chunks += [(1048576, 65536), (2097152, 65536)]
    for size, chunk in sizes_and_chunks:
        empty = json.dumps({"jobs": [{"error": 0, "padding": ""}]}, separators=(",", ":"))
        document = empty.replace('"padding":""', '"padding":"' + "x" * (size - len(empty)) + '"')
        assert len(document) == size
        pieces = [document[index:index + chunk] for index in range(0, size, chunk)]

        def parse():
            parser = runtime.FioJSONStream()
            maximum_feed = 0.0
            for piece in pieces:
                started = time.perf_counter()
                parser.feed(piece)
                maximum_feed = max(maximum_feed, time.perf_counter() - started)
            result = parser.finish()
            assert parser.frames == 1 and result["jobs"][0]["error"] == 0
            assert parser.last_text == document and not parser.buffer
            return {"max_feed_seconds": maximum_feed}

        row = {"document_bytes": size, "fragment_bytes": chunk, "fragments": len(pieces)}
        row.update(timed(parse))
        original = runtime.bounded_json_text
        scanned = [0, 0]

        def count_scan(text):
            scanned[0] += 1
            scanned[1] += len(text)
            return original(text)

        runtime.bounded_json_text = count_scan
        try:
            parse()
        finally:
            runtime.bounded_json_text = original
        row["separate_instrumentation"] = {"bounded_json_text_calls": scanned[0],
                                           "bounded_json_text_characters_submitted": scanned[1]}
        output["fio"].append(row)

    for size in (4096, 8192, 16384, 32768, 65536):
        word = "x" * size

        def render():
            lines = runtime.wrap_cells(word, 80)
            assert "".join(lines) == word and all(len(line) <= 80 for line in lines)
            return {"rendered_lines": len(lines)}

        row = {"input_characters": size, "width_cells": 80}
        row.update(timed(render))
        original = runtime.display_cells
        counted = [0, 0]

        def count_cells(text):
            counted[0] += 1
            counted[1] += len(text)
            return original(text)

        runtime.display_cells = count_cells
        try:
            render()
        finally:
            runtime.display_cells = original
        row["separate_instrumentation"] = {"display_cells_calls": counted[0],
                                           "display_cells_characters_submitted": counted[1]}
        output["wrapping"].append(row)
    return output


def cli(root):
    profiler = load("rc3_audit_profiler", root / "tools/profile_release083.py")
    cases = [("version", ["--simulate", "sata-hdd", "--version"], 0),
             ("help", ["--simulate", "sata-hdd", "--help"], 0)]
    for case in profiler.CASES:
        cases.append((case["id"], profiler.command_for(root / "disktest.py", case)[4:], case["exit"]))
    rows = []
    for name, options, expected in cases:
        argv = [sys.executable, "-I", "-B", str(root / "disktest.py")] + options
        assert "--simulate" in argv and "--device" not in argv and "--doctor" not in argv
        # One warm-up, then three sequential fresh processes, no bytecode writes.
        warmup, _stdout, _stderr = profiler.measure(argv, 30, root)
        assert warmup["actual_exit"] == expected and not warmup["timed_out"]
        samples = []
        for _ in range(3):
            row, stdout, stderr = profiler.measure(argv, 30, root)
            assert row["actual_exit"] == expected and not row["timed_out"] and row["output_complete"]
            assert "Traceback" not in stdout + stderr
            if name not in ("version", "help"):
                case = next(case for case in profiler.CASES if case["id"] == name)
                assert all(profiler.validate_output(case, row, stdout, stderr).values())
            elif name == "version":
                assert stdout.strip() == "disktest 0.9.0-rc.2"
            else:
                assert "usage:" in stdout and "--simulate" in stdout
            samples.append(row)
        rows.append({"case": name, "argv": argv, "warmups": 1, "samples": samples,
                     "summary": summary(samples, ("wall_seconds", "cpu_seconds", "peak_rss_kib"))})
    return {"cases": rows, "scope": "Fresh Linux wait4 process measurements with source-bound existing profiler; no throughput claim."}


def build(root):
    builder = load("rc3_audit_builder", root / "tools/build_release.py")
    original = builder.git
    counts, elapsed = collections.Counter(), collections.Counter()

    def count_git(root, *arguments):
        tick = time.perf_counter()
        try:
            return original(root, *arguments)
        finally:
            counts[arguments[0]] += 1
            elapsed[arguments[0]] += time.perf_counter() - tick

    builder.git = count_git
    with tempfile.TemporaryDirectory(prefix="rc3-audit-build-") as temporary:
        started = time.perf_counter()
        path, manifest = builder.build_release(root, Path(temporary), "0.9.0-rc.2")
        wall = time.perf_counter() - started
        raw = path.read_bytes()
        return {"wall_seconds": wall, "git_subprocess_calls": dict(counts),
                "git_subprocess_wall_seconds": dict(elapsed),
                "manifest_payload_files": len(manifest["files"]),
                "payload_bytes": sum(item["bytes"] for item in manifest["files"]),
                "archive_bytes": len(raw), "archive_sha256": digest(raw),
                "archive_source_commit": manifest["commit"],
                "scope": "One complete local build; timings instrument subprocess call boundaries; no publish."}


def checksum(root):
    builder = load("rc3_audit_checksum_builder", root / "tools/build_release.py")
    sys.path.insert(0, str(root / "tools"))
    try:
        verifier = load("rc3_audit_verifier", root / "tools/verify_release08.py")
    finally:
        sys.path.pop(0)
    rows = []
    with tempfile.TemporaryDirectory(prefix="rc3-audit-checksums-") as temporary:
        temporary = Path(temporary)
        repo = temporary / "repo"
        run(["git", "clone", "--quiet", "--shared", "--no-checkout", str(root), str(repo)])
        run(["git", "-C", str(repo), "checkout", "--quiet", "--detach", AUDITED_COMMIT])
        run(["git", "-C", str(repo), "config", "user.name", "DiskTest RC3 audit fixture"])
        run(["git", "-C", str(repo), "config", "user.email", "fixture@example.invalid"])
        folder = repo / "docs/rc3-checksum-fixture"
        folder.mkdir()
        previous = None
        for name, expected_status in (("SHA256SUMS", "rejected"), ("CHECKSUMS.sha256", "passed")):
            if previous is not None:
                previous.rename(folder / name)
            else:
                (folder / name).write_text("Synthetic nested checksum-name fixture.\n", encoding="utf-8")
            previous = folder / name
            run(["git", "-C", str(repo), "add", "docs/rc3-checksum-fixture"])
            run(["git", "-C", str(repo), "commit", "--quiet", "-m", "Local checksum contract fixture: " + name])
            artifact, manifest = builder.build_release(repo, temporary / ("dist-" + name), "0.9.0-rc.2")
            extraction = temporary / ("unpack-" + name)
            with zipfile.ZipFile(artifact) as archive:
                archive.extractall(extraction)
            extracted = extraction / "DiskTest-0.9.0-rc.2-python"
            started = time.perf_counter()
            try:
                receipt = verifier.verify(extracted)
                status, message = "passed", receipt["checksums"]
                extra = {"verifier_checks": receipt["check_count"], "synthetic_cli_runs": len(receipt["cli_runs"])}
            except AssertionError as error:
                status, message, extra = "rejected", str(error), {}
            row = {"nested_path": "docs/rc3-checksum-fixture/" + name,
                   "builder_included_nested_file": any(item["path"] == "docs/rc3-checksum-fixture/" + name
                                                       for item in manifest["files"]),
                   "status": status, "message": message,
                   "wall_seconds": time.perf_counter() - started,
                   "runtime_sha256": manifest["runtime_sha256"]}
            row.update(extra)
            assert row["builder_included_nested_file"] and status == expected_status
            if status == "rejected":
                assert message == "Checksum manifest covers every delivered payload file exactly once"
            rows.append(row)
    return {"cases": rows, "scope": "Actual builder and verifier on two temporary local commits; only nested filename differs; no external writes."}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=ROOT)
    parser.add_argument("--section", required=True, choices=("micro", "cli", "build", "checksum"))
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    root = args.root.resolve()
    source = (root / "disktest.py").read_bytes()
    assert digest(source) == RUNTIME_SHA256, "This receipt is bound to audited RC2 bytes."
    hashes = {name: digest((root / name).read_bytes()) for name in
              ("disktest.py", "tools/profile_release083.py", "tools/build_release.py", "tools/verify_release08.py")}
    before = run(["git", "-C", str(root), "status", "--porcelain", "--untracked-files=no"])
    report = {"schema_version": 1, "report_type": "rc3_performance_audit_probe",
              "audited_base_commit": AUDITED_COMMIT,
              "started_utc": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds"),
              "python": sys.version, "executable": sys.executable, "platform": platform.platform(),
              "cpu_count": os.cpu_count(), "load_average_at_start": list(os.getloadavg()),
              "input_sha256": hashes, "probe_sha256": digest(Path(__file__).read_bytes()),
              "native_disk_commands_run": False, "physical_qualification_performed": False,
              "timing_threshold_applied": False, "section": args.section}
    report["observations"] = globals()[args.section](root)
    report["input_files_unchanged"] = all(digest((root / name).read_bytes()) == value for name, value in hashes.items())
    report["tracked_status_unchanged"] = before == run(["git", "-C", str(root), "status", "--porcelain", "--untracked-files=no"])
    assert report["input_files_unchanged"] and report["tracked_status_unchanged"]
    report["finished_utc"] = datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds")
    report["status"] = "observed"
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps({"section": args.section, "output": str(args.output), "status": report["status"]}))


if __name__ == "__main__":
    main()
