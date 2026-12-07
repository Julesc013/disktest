#!/usr/bin/env python3
"""Exploratory exact upstream fio source builds and disposable-file controls.

No accepted target path, privilege, block devices, mounts or physical tests.
Build and native qualification must run as the ordinary hosted guest user.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import platform
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from datetime import datetime, timezone

from source_metadata import runtime_binding

ROOT = Path(__file__).resolve().parents[1]
UPSTREAM = "https://github.com/axboe/fio.git"
TAG = "fio-3.43"
RELEASE = "d2dcd7e053d1902d2420f151c83990e6acdd9f8c"
# Independently reviewed upstream Git commit/tree API identities, 7 Dec 2026.
# https://api.github.com/repos/axboe/fio/git/commits/<commit>
LANES = {
    "release-3.43": {
        "commit": RELEASE, "tree": "2f9aff7a034667d85f9d87967aca46268e0eaa4b",
        "classification": "upstream fio-3.43 release",
    },
    "master-snapshot": {
        "commit": "14cb88074d190c5193ad062660ea31ce4aae57b0",
        "tree": "d8f3a5d70100cd23e5562a0a252a0443bdcb52e6",
        "classification": "development master snapshot, not a release even if version banner falls back",
    },
}
TESTS = (
    "test_runtime_090.NativeProcessContract090Tests",
    "test_native_runtime_090.NativeAsyncRuntime090Tests",
    "test_runner_07.InterruptPTYTests.test_native_fio_read_pause_resume_exact_coverage",
    "test_runner_07.InterruptPTYTests.test_native_fio_stream_live_progress_and_bounded_final_document",
)
CONFIGURE = ("./configure", "--disable-native", "--disable-rdma", "--disable-rados",
             "--disable-rbd", "--disable-gfapi", "--disable-libnfs", "--disable-pmem",
             "--disable-http", "--disable-numa")
# Reuse the normal suite's per-method status recorder, including subtests/skips.
METHOD_WITNESS = """import hashlib,json,os,sys,unittest
from pathlib import Path
root = Path(sys.argv[1])
sys.path.insert(0,str(root))
sys.path.insert(0,str(root/'tests'))
from run_suite_08 import EvidenceTestResult,revision
from test_runtime_090 import fio_tool
expected=Path(os.environ["DISKTEST_NATIVE_TOOL_ROOT"])/"usr/bin/fio"
selected=Path(fio_tool()).resolve()
assert selected==expected.resolve(), "Native methods did not resolve the source-built private fio"
selected_sha=hashlib.sha256(selected.read_bytes()).hexdigest()
before=revision()
suite=unittest.defaultTestLoader.loadTestsFromNames(sys.argv[3:])
result=unittest.TextTestRunner(verbosity=2,resultclass=EvidenceTestResult).run(suite)
after=revision()
rows=result.test_outcomes
statuses=[row['status'] for row in rows]
ids=[row['test_id'] for row in rows]
complete=len(ids)==result.testsRun and len(ids)==len(set(ids)) and 'running' not in statuses
report={'methods':result.testsRun,'test_outcomes':rows,'complete_and_unique':complete,
        'fio_executable':str(selected),'fio_sha256':selected_sha,
        'fio_unchanged':hashlib.sha256(selected.read_bytes()).hexdigest()==selected_sha,
        'source_tests_and_fixtures_unchanged':before==after,
        'input_sha256_before':before,'input_sha256_after':after,
        'all_passed':result.wasSuccessful() and complete and before==after and all(s=='passed' for s in statuses)
          and hashlib.sha256(selected.read_bytes()).hexdigest()==selected_sha}
Path(sys.argv[2]).write_text(json.dumps(report,sort_keys=True,indent=2)+'\\n')
raise SystemExit(0 if report['all_passed'] else 1)
"""


def sha256(path):
    h = hashlib.sha256()
    with Path(path).open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def require(ok, text):
    if not ok:
        raise RuntimeError(text)


def write_json(path, data):
    Path(path).write_text(json.dumps(data, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def ordinary_environment(temp):
    # No inherited CI tokens, secrets, shell startup hooks or writable host PATH.
    directory = Path(temp)
    for name in ("home", "tmp", "xdg-state"):
        (directory / name).mkdir(mode=0o700)
    return {
        "PATH": "/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin",
        "HOME": str(directory / "home"), "TMPDIR": str(directory / "tmp"),
        "XDG_STATE_HOME": str(directory / "xdg-state"),
        "LC_ALL": "C", "TZ": "UTC", "PYTHONDONTWRITEBYTECODE": "1",
        "GIT_CONFIG_NOSYSTEM": "1", "GIT_CONFIG_GLOBAL": "/dev/null",
        "GIT_TERMINAL_PROMPT": "0", "CC": "/usr/bin/gcc",
    }


class Audit:
    def __init__(self, lane, output, scratch):
        self.output = output
        self.scratch = scratch
        self.config = LANES[lane]
        self.report = {
            "schema": 1, "lane": lane, "scope": __doc__.strip(),
            "upstream": UPSTREAM, "expected": self.config,
            "host": {"platform": platform.platform(), "architecture": platform.machine(),
                     "python": platform.python_version(), "effective_uid": os.geteuid()},
            "started_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "runtime": runtime_binding(ROOT), "harness_sha256": sha256(__file__),
            "commands": [], "status": "failed", "physical_qualification_performed": False,
            "release_readiness_attested": False,
            "source_identity_limitation": "Pinned upstream commit/tree byte identity; no independent signature or malware audit.",
        }

    def run(self, label, args, cwd, env, timeout=90, required=True):
        """Retain actual stdout/stderr and exit code for every bounded invocation."""
        stdout = self.output / (label + ".stdout")
        stderr = self.output / (label + ".stderr")
        start = time.monotonic()
        row = {"label": label, "argv": [str(arg) for arg in args],
               "stdout_file": stdout.name, "stderr_file": stderr.name}
        self.report["commands"].append(row)
        try:
            with stdout.open("wb") as out, stderr.open("wb") as err:
                result = subprocess.run(row["argv"], cwd=str(cwd), env=env,
                                        stdin=subprocess.DEVNULL, stdout=out, stderr=err,
                                        timeout=timeout, check=False)
            row["returncode"] = result.returncode
        except (OSError, subprocess.TimeoutExpired) as exc:
            row["failure"] = type(exc).__name__ + ": " + str(exc)
            row["returncode"] = None
        finally:
            row["elapsed_seconds"] = time.monotonic() - start
            for key, path in (("stdout", stdout), ("stderr", stderr)):
                if path.is_file():
                    row[key + "_sha256"] = sha256(path)
                    row[key + "_bytes"] = path.stat().st_size
        if required:
            require(row["returncode"] == 0, label + " did not complete successfully; see retained logs")
        return stdout, row["returncode"]

    def text(self, label, args, cwd, env):
        filename, _status = self.run(label, args, cwd, env)
        return filename.read_text(encoding="utf-8", errors="replace").strip()

    def qualify(self):
        require(os.geteuid() != 0, "Native qualification refuses elevated execution")
        require(sys.platform == "linux", "This exploratory source lane requires Linux")
        # Fail before upstream checkout/build if a named native method was
        # relocated or removed. Loading the catalog does not execute tests.
        sys.path[:0] = [str(ROOT), str(ROOT / "tests")]
        try:
            loader = unittest.TestLoader()
            catalog = loader.loadTestsFromNames(TESTS)
            require(not loader.errors and catalog.countTestCases() == 9,
                    "Native method catalog differs: " + "; ".join(loader.errors))
            self.report["expected_native_methods"] = catalog.countTestCases()
        finally:
            del sys.path[:2]
        with tempfile.TemporaryDirectory(prefix="disktest-fio-source-", dir=self.scratch) as work:
            work = Path(work)
            env = ordinary_environment(work)
            source = work / "source"
            source.mkdir(mode=0o700)
            for name in ("git", "gcc", "make", "dd", "mke2fs", "e2fsck", "wipefs", "blkdiscard"):
                executable = shutil.which(name, path=env["PATH"])
                if not executable:
                    self.report["status"] = "unavailable"
                    raise RuntimeError("Required hosted build/test utility unavailable: " + name)
                path = Path(executable).resolve()
                self.report.setdefault("host_executables", {})[name] = {"path": str(path), "sha256": sha256(path)}
            self.report["disk_test_commit"] = self.text("disktest-commit", ("git", "rev-parse", "HEAD"), ROOT, env)
            self.text("compiler-version", ("gcc", "--version"), source, env)
            self.text("make-version", ("make", "--version"), source, env)
            self.run("git-init", ("git", "init", "--quiet"), source, env)
            self.run("git-remote", ("git", "remote", "add", "origin", UPSTREAM), source, env)
            self.run("fetch-pinned-commit", ("git", "fetch", "--no-tags", "--depth=256", "origin",
                     self.config["commit"]), source, env, timeout=180)
            self.run("fetch-release-tag", ("git", "fetch", "--no-tags", "--depth=256", "origin",
                     "refs/tags/" + TAG + ":refs/tags/" + TAG), source, env, timeout=180)
            self.run("checkout", ("git", "checkout", "--quiet", "--detach", self.config["commit"]), source, env)
            commit = self.text("source-commit", ("git", "rev-parse", "HEAD"), source, env)
            tree = self.text("source-tree", ("git", "rev-parse", "HEAD^{tree}"), source, env)
            tag = self.text("release-tag-commit", ("git", "rev-parse", "refs/tags/" + TAG + "^{commit}"), source, env)
            require((commit, tree, tag) == (self.config["commit"], self.config["tree"], RELEASE),
                    "Pinned upstream source/tag/tree identity differs")
            self.run("release-ancestry", ("git", "merge-base", "--is-ancestor", RELEASE, commit), source, env)
            count = int(self.text("release-distance", ("git", "rev-list", "--count", RELEASE + ".." + commit), source, env))
            require(count == 0 if self.config["commit"] == RELEASE else count > 0,
                    "Release/snapshot classification contradicts actual fetched history")
            description = self.text("git-describe", ("git", "describe", "--tags", "--always", "--long", "HEAD"), source, env)
            manifest, _status = self.run("tracked-tree", ("git", "ls-tree", "-rz", "HEAD"), source, env)
            source_archive, _status = self.run("source-archive", ("git", "archive", "--format=tar", "HEAD"), source, env)
            # Only retain its byte identity, not a second published source archive.
            self.report["source"] = {"commit": commit, "tree": tree, "tag_commit": tag,
                "git_describe": description, "observed_release_distance": count,
                "git_tree_listing_sha256": sha256(manifest),
                "tracked_entry_count": manifest.read_bytes().count(b"\0"),
                "git_archive_sha256": sha256(source_archive),
                "configure_sha256": sha256(source / "configure"),
                "makefile_sha256": sha256(source / "Makefile"),
                "tracked_before_build_clean": not self.text("tracked-before", ("git", "status", "--porcelain",
                                                                              "--untracked-files=no"), source, env)}
            require(self.report["source"]["tracked_before_build_clean"], "Tracked upstream inputs were modified")
            source_archive.unlink()  # Its digest and command outcome remain in the receipt.
            next(row for row in self.report["commands"] if row["label"] == "source-archive")["stdout_retained"] = False
            self.run("configure", CONFIGURE, source, env, timeout=180)
            self.run("compile", ("make", "-j2", "fio"), source, env, timeout=480)
            require(not self.text("tracked-after", ("git", "status", "--porcelain", "--untracked-files=no"), source, env),
                    "Tracked upstream source changed during build")
            self.report["source"]["tracked_after_build_clean"] = True
            generated = {}
            for name in ("config-host.mak", "config-host.h", "config.log", "FIO-VERSION-FILE"):
                path = source / name
                if path.is_file():
                    destination = self.output / ("built-" + name)
                    shutil.copyfile(path, destination)
                    generated[name] = {"file": destination.name, "sha256": sha256(destination)}
            self.report["generated_build_inputs"] = generated
            toolroot = work / "private-tools"
            private = toolroot / "usr/bin/fio"
            private.parent.mkdir(parents=True)
            shutil.copyfile(source / "fio", private)
            private.chmod(0o700)
            binary_hash = sha256(private)
            require(binary_hash == sha256(source / "fio"), "Private executable copy differs from built binary")
            env["PATH"] = str(private.parent) + ":" + env["PATH"]
            env["DISKTEST_NATIVE_TOOL_ROOT"] = str(toolroot)
            require(Path(shutil.which("fio", path=env["PATH"])).resolve() == private.resolve(),
                    "Native harness would select a different fio executable")
            banner = self.text("fio-version", (str(private), "--version"), work, env)
            engines = self.text("fio-engines", (str(private), "--enghelp"), work, env)
            self.text("fio-thread-help", (str(private), "--cmdhelp=thread"), work, env)
            require(banner.startswith("fio-"), "Built executable did not identify as Flexible I/O Tester")
            self.report["executable"] = {"built_sha256": binary_hash, "bytes": private.stat().st_size,
                 "reported_version": banner, "reported_engines": engines.split(), "compiled_not_necessarily_usable": True}
            native_output = self.output / "native"
            _, native_status = self.run("native-harness",
                (sys.executable, "-B", str(ROOT / "tests/native_08/run_native_file_checks.py"),
                 "--output-dir", str(native_output)), ROOT, env, timeout=420, required=False)
            method_output = self.output / "native-methods.json"
            _, method_status = self.run("runtime-native-methods",
                (sys.executable, "-B", "-c", METHOD_WITNESS, str(ROOT), str(method_output)) + TESTS,
                 ROOT, env, timeout=420, required=False)
            require(sha256(private) == binary_hash == sha256(source / "fio"), "Built executable changed during tests")
            native_record = native_output / "native_regular_file_results.json"
            if native_record.is_file():
                native = json.loads(native_record.read_text())
                fio = native.get("native_executables", {}).get("fio", {})
                require(fio.get("sha256") == binary_hash and Path(fio.get("path", "")).resolve() == private.resolve(),
                        "Native regular-file transcript does not bind the independently built executable")
                self.report["native"] = {"receipt_sha256": sha256(native_record), "status": native.get("status"),
                    "checks": len(native.get("checks", ())), "unavailable": native.get("unavailable", ()),
                    "actual_fio_sha256": fio["sha256"], "tools_unchanged": native.get("native_executables_unchanged")}
            if method_output.is_file():
                methods = json.loads(method_output.read_text())
                require(methods.get("fio_sha256") == binary_hash and methods.get("fio_unchanged") is True and
                        Path(methods.get("fio_executable", "")).resolve() == private.resolve(),
                        "Focused runtime method witness does not bind the independently built executable")
                self.report["runtime_methods"] = {"receipt_sha256": sha256(method_output),
                    "methods": methods.get("methods"), "all_passed": methods.get("all_passed"),
                    "actual_fio_sha256": methods["fio_sha256"],
                    "statuses": {row["test_id"]: row["status"] for row in methods.get("test_outcomes", ())}}
            native = self.report.get("native", {})
            methods = self.report.get("runtime_methods", {})
            require(native_status == 0 and native.get("status") == "passed" and native.get("tools_unchanged") is True,
                    "Native regular-file harness was incomplete or failed")
            require(method_status == 0 and methods.get("all_passed") is True,
                    "Focused native source/runtime methods failed, skipped or were incomplete")
            self.report["status"] = "passed_with_explicit_unavailable_engine" if native.get("unavailable") else "passed"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--lane", required=True, choices=sorted(LANES))
    parser.add_argument("--output-dir", required=True, type=Path)
    parser.add_argument("--scratch-parent", required=True, type=Path)
    args = parser.parse_args()
    output = args.output_dir.resolve()
    output.mkdir(parents=True, exist_ok=True)
    audit = Audit(args.lane, output, args.scratch_parent.resolve())
    try:
        audit.qualify()
    except (OSError, RuntimeError, ValueError, KeyError) as exc:
        audit.report["failure"] = type(exc).__name__ + ": " + str(exc)
        print("Exploration stopped: " + str(exc), file=sys.stderr)
    finally:
        audit.report["finished_utc"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
        audit.report["runtime_unchanged"] = audit.report["runtime"] == runtime_binding(ROOT)
        audit.report["harness_unchanged"] = audit.report["harness_sha256"] == sha256(__file__)
        if not audit.report["runtime_unchanged"] or not audit.report["harness_unchanged"]:
            audit.report["status"] = "invalid-source-changed"
        write_json(output / "fio-source-qualification.json", audit.report)
    return 0 if audit.report["status"].startswith("passed") else 1


if __name__ == "__main__":
    sys.exit(main())
