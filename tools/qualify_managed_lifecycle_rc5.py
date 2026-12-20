#!/usr/bin/env python3
"""Actual RC4 -> current candidate managed lifecycle in a temporary prefix.

No target devices, system default installation path, real profile or network
are used. --system is only for an explicitly authorized disposable root guest.
The current source may be the exact delivered source ZIP.
"""
import argparse
import ast
import errno
import fcntl
import hashlib
import json
import os
from pathlib import Path
import re
import pty
import select
import signal
import struct
import subprocess
import shutil
import sys
import tempfile
import termios
import time

def candidate_version(root):
    """Read one literal authority using stdlib only under Python -I -S.

    The administrator harness deliberately has no checkout imports. Parse
    source as data; never execute it to obtain its version. Keep the minimum
    qualification boundary aligned with validation_lanes.expanded.
    """
    root = Path(root)
    source = (root / "source/disktest/version.py" if (root / "source/disktest/engine.py").is_file()
              else root / "disktest_core/version.py" if (root / "disktest_core/engine.py").is_file()
              else root / "run.py")
    try:
        declarations = [node.value for node in ast.parse(source.read_text(encoding="utf-8")).body
                        if isinstance(node, ast.Assign) and
                        any(isinstance(target, ast.Name) and target.id == "VERSION" for target in node.targets)]
        if len(declarations) != 1:
            raise ValueError("Expected one literal VERSION authority")
        version = ast.literal_eval(declarations[0])
    except (OSError, UnicodeError, SyntaxError, ValueError, TypeError) as error:
        raise ValueError("Cannot read literal authored lifecycle version") from error
    if not isinstance(version, str):
        raise ValueError("Lifecycle VERSION authority must be a string")
    match = re.fullmatch(r"([0-9]+)\.([0-9]+)\.([0-9]+)(?:-([A-Za-z0-9.-]+))?", version)
    if match is None:
        raise ValueError("Unsupported release version in lifecycle qualification")
    numbers = tuple(int(item) for item in match.groups()[:3])
    if numbers < (0, 9, 0) or (numbers == (0, 9, 0) and
                               match.group(4) in tuple("rc.%d" % number for number in range(1, 5))):
        raise ValueError("Current lifecycle qualification requires the expanded release contract")
    return version


def historical_runtime_digest(root):
    """Bind all selected historical runtime members under isolated stdlib."""
    current = (root / "source/disktest/engine.py").is_file()
    package = root / ("source/disktest" if current else "disktest_core")
    paths = [root / ("run.py" if current else "disktest.py")] + [p for p in sorted(package.rglob("*"))
        if p.is_file() and "__pycache__" not in p.parts and p.suffix not in (".pyc", ".pyo")]
    files = {p.relative_to(root).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest() for p in paths}
    return hashlib.sha256(json.dumps({"schema":1,"files":files}, sort_keys=True,
                                     separators=(",", ":")).encode()).hexdigest()


def verify_rc13_input(root):
    """Check archived bytes before executing the historical installer in isolation."""
    files = {"install.py": "e4ad9972d2f910cbda24db28c351e18d091f7c8ed238d9a89f1ef577badb7e73",
             "tools/disktest_launcher.py": "330ebc35d5deffe9aec7eee7372968f1a32081f0e5527131424e4e8c5de7c227"}
    if (historical_runtime_digest(root) != "f6ca21b31de9905a65ad7ba48b4f3beedeb300a19d86a3424751474ce7994462"
            or any(hashlib.sha256((root / path).read_bytes()).hexdigest() != expected
                   for path, expected in files.items())):
        raise ValueError("Historical RC13 input differs from the archived runtime or installer")


def installed_recovery_review(entry, arguments, root, environment, *, start):
    """Actual installed CLI on a bounded disposable PTY, only explicit simulation."""
    # The command is code-owned by the synthetic journey below; it accepts no
    # target path or physical-device input. Never answer an unexpected prompt.
    if arguments[:2] != ["--simulate", "cancel"] or "--recover" not in arguments:
        raise ValueError("Installed recovery witness requires the explicit cancel simulation")
    prompts = [("Device:", "1"), ("Does this model and serial match your drive [No]:", "yes"),
               ("Brand/OEM on the physical label [SIMVENDOR]:", ""),
               ("Reuse these settings for a fresh run [No]:", "yes"),
               ("Are all these work-order checks complete [No]:", "yes"),
               ("Start this procedure [No]:", "yes" if start else "no"),
               ("Completed run [Done]:", "done") if start else ("Quit this run? [No]:", "yes")]
    command = [str(entry)] + arguments + ["--interactive", "--input-mode", "line"]
    pid, fd = pty.fork()
    if pid == 0:
        try:
            os.chdir(str(root))
            fcntl.ioctl(0, termios.TIOCSWINSZ, struct.pack("HHHH", 60, 120, 0, 0))
            os.execve(str(entry), command, dict(environment, TERM="dumb"))
        except BaseException:
            os._exit(125)
    raw, offset, answered, status = bytearray(), 0, 0, None
    deadline = time.monotonic() + 45
    try:
        while time.monotonic() < deadline:
            if select.select([fd], [], [], .1)[0]:
                try:
                    part = os.read(fd, 65536)
                except OSError as error:
                    if error.errno != errno.EIO:
                        raise
                    part = b""
                if part:
                    raw.extend(part)
                    if len(raw) > 4 * 1024 * 1024:
                        raise RuntimeError("Installed recovery terminal evidence exceeded its bound")
                    if answered < len(prompts):
                        token, value = prompts[answered]
                        if token.encode("ascii") in raw[offset:]:
                            os.write(fd, (value + "\n").encode("ascii"))
                            offset, answered = len(raw), answered + 1
                else:
                    # PTY hangup can precede the child's waitable status.
                    time.sleep(.01)
            observed, state = os.waitpid(pid, os.WNOHANG)
            if observed:
                status = state
                # Drain any last already-emitted terminal bytes after reaping.
                while select.select([fd], [], [], 0)[0]:
                    try:
                        part = os.read(fd, 65536)
                    except OSError as error:
                        if error.errno != errno.EIO:
                            raise
                        break
                    if not part:
                        break
                    raw.extend(part)
                    if len(raw) > 4 * 1024 * 1024:
                        raise RuntimeError("Installed recovery terminal evidence exceeded its bound")
                break
        if status is None or answered != len(prompts):
            raise RuntimeError("Installed recovery did not complete the exact reviewed prompt sequence (%d/%d); %s" % (
                answered, len(prompts), raw[-2000:].decode("utf-8", "replace")))
        return os.WEXITSTATUS(status) if os.WIFEXITED(status) else -os.WTERMSIG(status), bytes(raw)
    finally:
        if status is None:
            try:
                os.kill(pid, signal.SIGTERM)
            except ProcessLookupError:
                pass
            closing = time.monotonic() + 2
            while time.monotonic() < closing:
                observed, _ = os.waitpid(pid, os.WNOHANG)
                if observed:
                    break
                time.sleep(.025)
            else:
                try:
                    os.kill(pid, signal.SIGKILL)
                except ProcessLookupError:
                    pass
                os.waitpid(pid, 0)
        os.close(fd)


def qualify_installed_jobs(entry, installed_root, parent, environment, require):
    """Use exact installed bytes for complete, interrupted and fresh reviewed simulations."""
    root = parent / "installed-job-journey"
    root.mkdir(mode=0o700)
    debug, jobs, activity, reports = (root / name for name in ("private", "jobs", "activity", "reports"))
    # Create only mandatory private destinations; optional destinations must
    # remain unmaterialized. Every run spells out the explicit simulation.
    debug.mkdir(mode=0o700); jobs.mkdir(mode=0o700)
    environment = dict(environment, XDG_CONFIG_HOME=str(root / "config"), TERM="dumb")
    options = ["--no-preferences", "--no-log", "--inventory", "none", "--color", "never", "--progress", "plain",
               "--output", "normal", "--operator-log-dir", str(activity), "--internal-debug-dir", str(debug),
               "--recovery-state-dir", str(jobs), "--qualification-report-dir", str(reports)]
    sha = lambda raw: hashlib.sha256(raw).hexdigest()
    runtime_digest = historical_runtime_digest(installed_root)
    def paths(directory, pattern):
        return set(directory.glob(pattern))
    def only_new(directory, pattern, previous, label):
        created = paths(directory, pattern) - previous
        require(len(created) == 1, label)
        return next(iter(created))
    def debug_record(previous, expected_exit, expect_start):
        path = only_new(debug, "session-*.jsonl", previous, "Actual installed invocation retained a new private Debug journal")
        raw = path.read_bytes()
        rows = [json.loads(line) for line in raw.splitlines()]
        require(rows[-1]["kind"] == "journal.close" and path.stat().st_mode & 0o777 == 0o600 and
                any(row["kind"] == "invocation.finish" and row["payload"].get("exit_before_delivery") == expected_exit for row in rows)
                and any(row["kind"] == "stage.start" for row in rows) is expect_start,
                "Installed Debug journal retains actual exit and correct workload-start boundary")
        return sha(raw)
    def inspect_job(path, scenario, expected_exit, disposition, raw, debug_sha):
        data = path.read_bytes()
        if len(data) > 16 * 1024 * 1024 or not data.endswith(b"\n"):
            raise RuntimeError("Installed synthetic job evidence is too large or incomplete")
        rows = [json.loads(line) for line in data.splitlines()]
        chain = "0" * 64
        for index, row in enumerate(rows, 1):
            if row["sequence"] != index or row["previous_sha256"] != chain:
                raise RuntimeError("Installed job chain lost ordering")
            body = {key: value for key, value in row.items() if key != "sha256"}
            chain = sha(json.dumps(body, sort_keys=True, ensure_ascii=True, separators=(",", ":"), allow_nan=False).encode("ascii"))
            if row["sha256"] != chain:
                raise RuntimeError("Installed job record digest differs")
        header, close = rows[0]["payload"], rows[-1]["payload"]
        decision = json.loads(path.with_suffix(".decision.json").read_text())
        starts = [r["payload"]["key"] for r in rows if r["kind"] == "stage.start"]
        capacity = (18 if scenario == "read-resume" else 2) * 1024**3 + 512
        require(rows[0]["kind"] == "job.open" and rows[-1]["kind"] == "job.close" and
                header["simulated"] is True and header["identity"]["serial"] == "SIM-" + scenario.upper() and
                header["source"]["runtime_tree_sha256"] == runtime_digest and header["target"]["size"] == capacity and
                header["authority_reusable"] is False and header["coverage_reusable"] is False and
                starts and starts[0] == "baseline" and all(r["payload"].get("simulated") is True for r in rows if r["kind"] == "command.launch") and
                all(r["payload"].get("provenance", {}).get("simulated") is True for r in rows if r["kind"] == "observation.terminal") and
                close["execution_returned"] is True and close["disposition"] == "prepared" and
                decision["job_sha256"] == chain and decision["journals"][0]["sha256"] == debug_sha and
                decision["result"]["disposition"] == disposition and decision["result"]["exit_code"] == expected_exit and
                close["partial_io_unknown"] is (expected_exit == 130) and not close["outstanding_commands"] and
                not close["outstanding_local_io"] and close["worker_observed_active"] is False and
                close["authority_reusable"] is False and close["coverage_reusable"] is False,
                "Installed synthetic job exact runtime, fresh baseline, settlement, hash chain and disposition")
        # Reconstruct the read-stage interval union independently of the
        # inspector; samples and unsuccessful native progress never join it.
        intervals = sorted((r["payload"]["range_start"], r["payload"]["range_start"] + r["payload"]["range_bytes"])
            for r in rows if r["kind"] == "coverage.accepted" and r["payload"].get("step") == "read" and r["payload"].get("kind") == "read")
        merged = []
        for lo, hi in intervals:
            if not 0 <= lo < hi <= capacity:
                raise RuntimeError("Installed read proof exceeds its synthetic obligation")
            if merged and lo <= merged[-1][1]:
                merged[-1][1] = max(merged[-1][1], hi)
            else:
                merged.append([lo, hi])
        expected_intervals = [[0, capacity]] if expected_exit == 0 else []
        require(merged == expected_intervals, "Installed synthetic read union is exact and no cancelled read credit was imported")
        observed = subprocess.run([str(entry), "job", "inspect", str(path), "--json", "--no-log", "--no-preferences",
                                  "--internal-debug-dir", str(debug)], env=environment, cwd=str(root), stdin=subprocess.DEVNULL,
                                  stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=45)
        require(observed.returncode == 0, "Installed target-free job inspection returned success")
        report = json.loads(observed.stdout)
        reads = [r for r in report["historical_coverage"] if r["step"] == r["kind"] == "read"]
        require(report["status"] == "closed" and report["job_id"] == header["job_id"] and
                report["records_verified"] == len(rows) and report["last_sha256"] == chain and
                report["closure"] == close and report["decision"] == decision and report["target_accessed"] is False and
                report["operation_authorization"] is False and report["accepted_runtime_coverage"] is False and
                not report["torn_tail"] and not report["outstanding_commands"] and not report["outstanding_local_io"] and
                len(reads) == 1 and reads[0]["historical_intervals"] == merged and
                reads[0]["last_recorded_current_intervals"] == merged and
                reads[0]["unverified_historical_intervals"] == ([] if expected_exit == 0 else [[0, capacity]]),
                "Installed job inspection independently agrees on exact historical intervals and grants no authority/credit")
        return {"scenario": scenario, "exit": expected_exit, "job_id": header["job_id"], "target_epoch": header["target"]["epoch"],
                "runtime_tree_sha256": runtime_digest, "target_capacity_bytes": capacity, "disposition": disposition,
                "read_intervals": merged, "records_verified": len(rows), "job_sha256": sha(data),
                "transcript_sha256": sha(raw), "private_debug_sha256": debug_sha, "inspection_sha256": sha(observed.stdout),
                "first_stage": starts[0], "partial_io_unknown": close["partial_io_unknown"],
                "all_commands_settled": True, "target_accessed_by_inspection": False,
                "operation_authorization": False, "accepted_runtime_coverage": False}
    def automated(scenario, expected_exit, disposition, result_text):
        before_jobs, before_debug = paths(jobs, "*.job.jsonl"), paths(debug, "session-*.jsonl")
        result = subprocess.run([str(entry), "--simulate", scenario, "--yes", "--job-checked", "--allow-destructive", *options],
                                env=environment, cwd=str(root), stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                                stderr=subprocess.PIPE, timeout=45)
        raw = result.stdout + result.stderr
        require(result.returncode == expected_exit and result_text.encode("utf-8") in raw and
                b"SIMULATION - no real device access" in raw, "Actual installed synthetic " + scenario + " result")
        path = only_new(jobs, "*.job.jsonl", before_jobs, "Actual installed synthetic run retained one new job")
        debug_sha = debug_record(before_debug, expected_exit, True)
        return path, inspect_job(path, scenario, expected_exit, disposition, raw, debug_sha)
    _, recovered = automated("read-resume", 0, "pass", "PASS — Recovered")
    old, interrupted = automated("cancel", 130, "interrupted", "INCOMPLETE — Testing interrupted. Coverage is incomplete")
    original = old.read_bytes()
    prompt_arguments = ["--simulate", "cancel", "--recover", str(old), *options]
    def review(start):
        before_jobs, before_debug = paths(jobs, "*.job.jsonl"), paths(debug, "session-*.jsonl")
        status, raw = installed_recovery_review(entry, prompt_arguments, root, environment, start=start)
        text = " ".join(raw.decode("utf-8").split())
        require(status == 130 and "Previous run found" in text and "SIM-CANCEL" in text and
                "Completed stages are not carried over." in text and "Earlier changes may be partial" in text and
                "no earlier choice origin or approval is restored" in text and old.read_bytes() == original,
                "Actual installed explicit historical settings review preserves the previous interrupted job and requires new Start")
        debug_sha = debug_record(before_debug, 130, start)
        if not start:
            require(paths(jobs, "*.job.jsonl") == before_jobs and
                    "CANCELLED — Not started — you chose to quit" in text and
                    "Why: No qualification stage executed." in text and
                    "Next: Start a new test when ready." in text and "DISKTEST ERROR" not in text,
                    "Actual installed settings adoption and declined Start perform no fresh qualification")
            return {"exit": status, "settings_adopted": True, "fresh_start_approved": False, "new_job_created": False,
                    "old_job_unchanged": True, "transcript_sha256": sha(raw), "private_debug_sha256": debug_sha}
        path = only_new(jobs, "*.job.jsonl", before_jobs, "Actual installed fresh Start creates a different historical job")
        require(path != old and "INCOMPLETE — Testing interrupted. Coverage is incomplete" in text,
                "Fresh approved restart executes the same deterministic interruption, not imported coverage")
        result = inspect_job(path, "cancel", 130, "interrupted", raw, debug_sha)
        require(result["job_id"] != interrupted["job_id"] and result["target_epoch"] != interrupted["target_epoch"],
                "Fresh installed restart has independent job and target epoch")
        return dict(result, settings_adopted=True, fresh_start_approved=True, new_job_created=True, old_job_unchanged=True)
    declined = review(False)
    restarted = review(True)
    require(not activity.exists() and not reports.exists() and old.read_bytes() == original,
            "Installed journey retains mandatory independent records with optional destinations uncreated")
    return {"simulation_only": True, "optional_destinations_uncreated": True, "recovered": recovered,
            "interrupted": interrupted, "declined": declined, "restarted": restarted}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--installer", type=Path, required=True)
    parser.add_argument("--old-source", type=Path, required=True)
    parser.add_argument("--current-source", type=Path, required=True)
    workshop = parser.add_mutually_exclusive_group()
    workshop.add_argument("--rc7-source", type=Path, help="Immutable RC7 source for the RC8 workshop transition")
    workshop.add_argument("--rc8-source", type=Path, help="Immutable RC8 source for the RC9 workshop transition")
    workshop.add_argument("--rc13-source", type=Path, help="Failed RC13 archive for the RC14 transition only")
    workshop.add_argument("--rc12-source", type=Path, help="Immutable RC12 source for the RC13 workshop transition")
    workshop.add_argument("--rc11-source", type=Path, help="Immutable RC11 source for the RC12 workshop transition")
    workshop.add_argument("--rc10-source", type=Path, help="Immutable RC10 source for the RC11 workshop transition")
    workshop.add_argument("--rc9-source", type=Path, help="Immutable RC9 source for the RC10 workshop transition")
    parser.add_argument("--commit", default="")
    parser.add_argument("--system", action="store_true")
    args = parser.parse_args()
    candidate = candidate_version(Path(__file__).resolve().parents[1])
    # Keep the isolated administrator harness stdlib-only. The assembly gate
    # independently checks this transition against its reviewed predecessor table.
    supplied = [(version, path) for version, path in (("0.9.0-rc.7", args.rc7_source),
                ("0.9.0-rc.8", args.rc8_source), ("0.9.0-rc.9", args.rc9_source),
                ("0.9.0-rc.10", args.rc10_source), ("0.9.0-rc.11", args.rc11_source),
                ("0.9.0-rc.12", args.rc12_source), ("0.9.0-rc.13", args.rc13_source)) if path is not None]
    expected = {"0.9.0-rc.8": "0.9.0-rc.7", "0.9.0-rc.9": "0.9.0-rc.8",
                "0.9.0-rc.10": "0.9.0-rc.9", "0.9.0-rc.11": "0.9.0-rc.10",
                "0.9.0-rc.12": "0.9.0-rc.11", "0.9.0-rc.13": "0.9.0-rc.12",
                "0.9.0-rc.14": "0.9.0-rc.13"}.get(candidate)
    if expected is None and supplied or expected is not None and [row[0] for row in supplied] != [expected]:
        parser.error("Candidate %s requires its reviewed previous source: %s" % (candidate, expected))
    if args.system != (os.geteuid() == 0):
        parser.error("Root qualification requires explicit --system; use an isolated guest only")
    installer, old, current = (p.resolve(strict=True) for p in
                               (args.installer, args.old_source, args.current_source))
    scope = "system" if args.system else "user"
    checks, transitions, entry_guards, workshop_transition = [], [], [], None
    def require(condition, label):
        if not condition:
            raise RuntimeError(label)
        checks.append(label)
    with tempfile.TemporaryDirectory(prefix="disktest-managed-qualification-") as directory:
        root = Path(directory)
        prefix, home = root / "isolated prefix", root / "home"
        home.mkdir(mode=0o700)
        # Running code and loose historical sources need private root-owned
        # copies. RC13 can verify a caller-owned archive as data in place.
        effective_installer, effective_old, effective_current = installer, old, current
        if args.system:
            if not old.is_dir() or not current.is_file() or any(p.is_symlink() for p in old.rglob("*")):
                raise RuntimeError("System rehearsal requires an ordinary historical source and verified current archive")
            effective_old = root / "rc4-source"
            shutil.copytree(old, effective_old, symlinks=False)
            effective_installer = root / "current-installer.py"
            shutil.copyfile(installer, effective_installer)
            if candidate != "0.9.0-rc.13" or current.stat().st_uid == 0:
                effective_current = root / "current-source.zip"
                shutil.copyfile(current, effective_current)
        environment = {"PATH": os.defpath, "HOME": str(home), "XDG_STATE_HOME": str(root / "state"),
                       "LC_ALL": "C.UTF-8", "PYTHONDONTWRITEBYTECODE": "1"}
        entry = prefix / "bin/disktest"
        def run(command, selected_env=None):
            completed = subprocess.run([str(x) for x in command], env=selected_env or environment,
                cwd=str(root), stdin=subprocess.DEVNULL, text=True, capture_output=True, timeout=90)
            if completed.returncode != 0:
                raise RuntimeError("Disposable lifecycle command failed: %s\n%s\n%s" %
                                   (command, completed.stderr[-3000:], completed.stdout[-3000:]))
            return completed.stdout
        def manage(tool, action, extra=(), selected_env=None):
            return json.loads(run([sys.executable, "-I", "-S", "-B", tool, action,
                "--scope", scope, "--prefix", prefix, "--interpreter", sys.executable, "--json", *extra], selected_env))
        current_digest = hashlib.sha256(current.read_bytes()).hexdigest() if current.is_file() else None
        archive_source_uid = effective_current.stat().st_uid if effective_current.is_file() else None
        def selected_source(source):
            return ("--source", source) + (("--expected-sha256", current_digest) if source == effective_current and current_digest else ())
        def install(tool, source, apply=True):
            return manage(tool, "install", selected_source(source) + ("--no-inventory", "--native-inventory",
                "--disktest-shell", "none") + (("--apply",) if apply else ()))
        def status(expected, schema=None):
            observation = manage(effective_installer, "status")
            product = observation["products"][0]
            require(observation["writes_performed"] is False and observation["executables_launched"] is False,
                    "Read-only installed status")
            require(product["state"] == "record-matches" and product["version"] == expected,
                    "Recorded owned version " + expected)
            if schema is not None:
                require(product["launcher_schema"] == schema, "Selected launcher schema " + str(schema))
            require(run([entry, "--version"]).strip() == "disktest " + expected, "Actual installed version " + expected)
            require(entry.stat().st_uid == os.geteuid() and not entry.stat().st_mode & 0o022,
                    "Installed entrypoint owner/mode")
            return product
        prior = "0.9.0-rc.4"
        require(install(effective_old / "install.py", effective_old, False)["status"] == "preview" and not prefix.exists(),
                "Historical installation preview made no directory")
        installed = install(effective_old / "install.py", effective_old)
        require(installed["status"] == "committed", "Install immutable RC4 using its own installer")
        status(prior)
        transitions.append({"action": "historical-install", "version": prior})
        marker = prefix / "operator-keep.json"
        marker.write_text('{"fixture":"keep"}\n')
        log, preferences = prefix / "operator.log", prefix / "preferences.json"
        log.write_bytes(b"disposable operator activity record\n")
        preferences.write_bytes(b'{"fixture":"preferences"}\n')
        retained_operator_files = {path: path.read_bytes() for path in (marker,log,preferences)}
        saved = marker.read_bytes()
        current_preview = install(effective_installer, effective_current, False)
        require(current_preview["status"] == "preview" and current_preview["scope"] == scope and
                current_preview["selected_products"] == [{"product":"disktest", "recorded_version":prior, "selected_version":candidate}]
                and marker.read_bytes() == saved and run([entry,"--version"]).strip() == "disktest " + prior,
                "Current selected-scope preview names recorded/selected versions without changing active entry or operator file")
        upgrade = install(effective_installer, effective_current)
        require(upgrade["status"] == "committed", "Upgrade actual older installation to " + candidate)
        active = status(candidate, 2)
        require(active["core_inventory"] == "none", "Explicit advisory opt-out retained")
        path_environment = dict(environment, PATH=str(prefix / "bin") + os.pathsep + os.defpath)
        path_report = manage(effective_installer,"status",selected_env=path_environment)
        require(path_report["scope"]==scope and path_report["products"][0]["entrypoints"][0]["path_resolution"]==str(entry) and
                run(["disktest","--version"],path_environment).strip()=="disktest "+candidate,
                "Selected scope has actual exact PATH resolution and version")
        if args.system:
            # Actual safe --version routes on the deliberately selected owned
            # installation inside this explicit disposable administrator guest.
            # Never launch an interactive device wizard or physical operation.
            source_entry = prefix / active["active_version_directory"] / "run.py"
            isolated = [sys.executable,"-I","-S","-B",source_entry,"--version"]
            def guard(name, command, expected, text):
                result=subprocess.run([str(value) for value in command],env=environment,cwd=str(root),
                    stdin=subprocess.DEVNULL,text=True,capture_output=True,timeout=20)
                require(result.returncode==expected and text in (result.stdout if expected==0 else result.stderr)
                        and not (result.stderr if expected==0 else result.stdout),name)
                entry_guards.append({"case":name,"status":result.returncode,"stdout":result.stdout,"stderr":result.stderr})
            guard("Actual owned administrator isolated source version",isolated,0,"disktest "+candidate)
            guard("Actual administrator nonisolated source refuses before dispatch",[sys.executable,"-B",source_entry,"--version"],
                  125,"requires isolated initial startup")
            # The private guest-owned parent stays mode 0700. A disposable
            # child parent is deliberately given an unsafe mode to exercise
            # the production early trust refusal, then restored immediately.
            before_mode = source_entry.parent.stat().st_mode & 0o7777
            source_entry.parent.chmod(before_mode | 0o020)
            try:
                guard("Actual administrator source trust refusal on replaceable child parent",isolated,125,
                      "requires administrator-owned source/archive")
            finally:
                source_entry.parent.chmod(before_mode)
            guard("Actual owned source works after restoring trust boundary",isolated,0,"disktest "+candidate)
        result = json.loads(run([entry, "config", "template", "--no-log"]))
        # RC5 and RC6 exported schema 2; RC7 introduces schema 3 for the
        # explicit recovery-policy migration. Check the exact versioned contract.
        expected_schema = 4 if candidate in ("0.9.0-rc.10", "0.9.0-rc.11", "0.9.0-rc.12", "0.9.0-rc.13") else 2 if candidate in ("0.9.0-rc.5", "0.9.0-rc.6") else 3
        require(set(result) == {"schema_version", "preferences"} and
                type(result["schema_version"]) is int and result["schema_version"] == expected_schema and
                isinstance(result["preferences"], dict),
                "Installed current target-free template")
        synthetic = run([entry, "--simulate", "sata-ssd", "--plan-only", "--no-log", "--inventory", "none", "--color", "never"])
        compact = " ".join(synthetic.split())
        require(all(marker in compact for marker in ("SYNTHETIC", "Procedure for this drive", "Full read", "Coverage:",
                "PLAN ONLY: no test, self-test, metadata change, write, discard or removal was executed")) and
                not re.search(r"(?m)^Step [0-9]+ of ", synthetic),
                "Installed explicit synthetic plan: " + compact[-1500:])
        if candidate not in ("0.9.0-rc.5", "0.9.0-rc.6"):
            raw = run([entry, "--simulate", "sata-ssd", "--plan-only", "--no-log", "--inventory", "none", "--output", "debug"])
            events = [json.loads(row) for row in raw.splitlines()]
            require(bool(events) and all(row.get("kind") not in ("stage.start", "stage.accepted", "coverage.accepted") and
                        (row.get("kind") != "command.admitted" or row["payload"].get("spawn_attempted") is False)
                        for row in events) and any(row.get("kind") == "invocation.finish" for row in events),
                    "Installed synthetic preview never starts or credits a workload")
        require(install(effective_installer, effective_current)["status"] == "unchanged", "Repeat current delivery is idempotent")
        transitions.append({"action": "upgrade", "version": candidate, "transaction": upgrade["transaction"]})
        preview = manage(effective_installer, "rollback", ("--transaction", upgrade["transaction"]))
        require(preview["status"] == "preview", "Rollback preview before any changes")
        rolled = manage(effective_installer, "rollback", ("--transaction", upgrade["transaction"], "--apply"))
        require(rolled["status"] == "rolled-back", "Rollback actual upgrade")
        status(prior)
        require(all(path.read_bytes()==before for path,before in retained_operator_files.items()),
                "Rollback retained operator file, log and preferences bytes")
        transitions.append({"action": "rollback", "version": prior})
        install(effective_installer, effective_current)
        status(candidate, 2)
        downgraded = install(effective_installer, effective_old)
        require(downgraded["status"] == "committed", "Current manager explicitly selects legacy source")
        product = status(prior, 1)
        require(product["core_inventory_supported"] is False and product["core_inventory"] == "none",
                "Legacy schema retains future core preference without claiming support")
        transitions.append({"action": "selected-downgrade", "version": prior, "launcher_schema": 1})
        install(effective_installer, effective_current)
        status(candidate, 2)
        require(manage(effective_installer, "recover")["status"] == "preview", "Recovery preview")
        require(manage(effective_installer, "uninstall")["status"] == "preview" and entry.is_file(),
                "Uninstall preview retained current entry")
        require(manage(effective_installer, "uninstall", ("--apply",))["status"] == "committed", "Uninstall managed product")
        require(not entry.exists() and all(path.read_bytes()==before for path,before in retained_operator_files.items()),
                "Uninstall retained unrelated operator file, log and preferences bytes")
        observation = manage(effective_installer, "status")
        require(observation["products"][0]["state"] == "not-installed", "Fresh status reports not installed")
        transitions.append({"action": "uninstall", "version": None})
        if supplied:
            previous, previous_source = supplied[0]
            previous_source = previous_source.resolve(strict=True)
            require(previous_source.is_dir() and candidate_version(previous_source) == previous and
                    not any(p.is_symlink() for p in previous_source.rglob("*")), "Immutable workshop source selected: " + previous)
            effective_previous = previous_source
            if args.system:
                effective_previous = root / "workshop-source"
                shutil.copytree(previous_source, effective_previous, symlinks=False)
            if previous == "0.9.0-rc.13":
                verify_rc13_input(effective_previous)
            require(install(effective_old / "install.py", effective_old)["status"] == "committed",
                    "Clean legacy installation for retained-version cleanup")
            require(install(effective_previous / "install.py", effective_previous)["status"] == "committed",
                    "Actual workshop installation with its own immutable manager: " + previous)
            status(previous, 2)
            preview = install(effective_installer, effective_current, False)
            require(preview["status"] == "preview" and preview["applied"] is False and
                    preview["writes_performed"] is False and preview["active_version"] == previous,
                    "Workshop upgrade preview retained old active version")
            newer = manage(effective_installer, "upgrade", selected_source(effective_current) + ("--apply",))
            require(newer["status"] == "committed" and newer["verified"] is True and newer["active_version"] == candidate,
                    "Actual verified upgrade: " + previous + " -> " + candidate)
            status(candidate, 2)
            manager = prefix / "bin/disktest-manage"
            require(manager.is_file(), "Installed management entrypoint")
            observed = json.loads(run([manager, "doctor", "--smoke", "--json"], path_environment))
            require(observed["status"] == "observed" and observed["executables_launched"] is True and
                    observed["verification"][0]["version_verified"] is True and
                    observed["verification"][0]["active_version"] == candidate, "Installed manager doctor launches only actual version check")
            rolled = manage(effective_installer, "rollback", ("--transaction", newer["transaction"], "--apply"))
            require(rolled["status"] == "rolled-back" and rolled["verified"] is True, "Actual verified rollback: " + candidate + " -> " + previous)
            status(previous, 2)
            current_upgrade = manage(effective_installer, "upgrade", selected_source(effective_current) + ("--apply",))
            require(current_upgrade["status"] == "committed" and current_upgrade["verified"] is True,
                    "Actual verified reupgrade: " + previous + " -> " + candidate)
            require(manage(effective_installer, "recover", ("--apply",))["status"] == "unchanged",
                    "No-pending recovery is idempotent")
            preview = json.loads(run([manager, "cleanup", "--json"], path_environment))
            require(preview["status"] == "preview" and preview["writes_performed"] is False and
                    any(row["action"] == "remove" for row in preview["actions"]), "Cleanup previews obsolete recorded version")
            cleaned = json.loads(run([manager, "cleanup", "--apply", "--json"], path_environment))
            require(cleaned["status"] == "committed" and cleaned["verified"] is True,
                    "Cleanup removed obsolete managed version with actual active version reverified")
            status(candidate, 2)
            require(manage(effective_installer, "uninstall", ("--apply",))["status"] == "committed" and
                    manage(effective_installer, "uninstall", ("--apply",))["status"] == "unchanged",
                    "Managed removal and repeated removal are idempotent")
            require(install(effective_installer, effective_current)["status"] == "committed",
                    "Verified reinstall after cleanup and removal")
            status(candidate, 2)
            maintenance = installed_jobs = None
            if candidate in ("0.9.0-rc.10", "0.9.0-rc.11", "0.9.0-rc.12", "0.9.0-rc.13"):
                # All operations below affect only this intentionally disposable
                # installation, with source checksum independently computed from
                # the selected full package before it entered staging.
                def installed_manage(action, *extra):
                    return json.loads(run([manager, action, "--json", *extra], path_environment))
                require(current_digest is not None, "RC10 workshop rehearsal requires the selected installable ZIP")
                preview = installed_manage("reinstall", *selected_source(effective_current))
                require(preview["status"] == "preview" and preview["applied"] is False,
                        "Installed explicit reinstall preview made no changes")
                require(installed_manage("reinstall", *selected_source(effective_current), "--apply")["verified"] is True,
                        "Installed explicit same-version reinstall verified")
                current_entry = entry.read_bytes()
                entry.unlink()
                preview = installed_manage("repair", *selected_source(effective_current))
                require(preview["status"] == "preview" and preview["applied"] is False and not entry.exists(),
                        "Installed repair preview did not change the missing disposable entry")
                repaired = installed_manage("repair", *selected_source(effective_current), "--apply")
                require(repaired["verified"] is True and entry.read_bytes() == current_entry,
                        "Installed repair restored the exact recorded entry bytes")
                selected = status(candidate, 2)
                require(installed_manage("reset")["status"] == "preview" and status(candidate, 2) == selected,
                        "Installed reset preview retained the active recorded preferences")
                require(installed_manage("reset", "--apply")["verified"] is True,
                        "Installed selected reset was verified")
                reset = status(candidate, 2)
                require(reset["core_inventory"] == "auto" and reset["provider"] is None,
                        "Reset changed only the selected owned launcher defaults")
                private_debug = root / "private-doctor-debug"
                private_debug.mkdir(mode=0o700)
                doctor = json.loads(run([entry, "--doctor-json", "--no-log", "--internal-debug-dir", private_debug], path_environment))
                require(doctor["target_accessed"] is False and doctor["operation_authorization"] is False,
                        "Actual installed target-free doctor returned no device/operation authorization")
                require(all(path.read_bytes() == before for path, before in retained_operator_files.items()),
                        "Repair, reinstall, reset and doctor retained all unrelated operator bytes")
                maintenance = {"explicit_reinstall_verified": True, "missing_entry_repair_verified": True,
                               "owned_reset_verified": True, "target_free_doctor_verified": True,
                               "unrelated_operator_bytes_preserved": True}
                installed_jobs = qualify_installed_jobs(entry, prefix / reset["active_version_directory"],
                                                        root, path_environment, require)
            require(manage(effective_installer, "uninstall", ("--apply",))["status"] == "committed" and
                    all(path.read_bytes() == before for path, before in retained_operator_files.items()),
                    "Final removal retained all unrelated operator bytes")
            workshop_transition = {"from": previous, "to": candidate,
                "upgrade_transaction": newer["transaction"], "cleanup_transaction": cleaned["transaction"],
                "doctor_verified": True, "rollback_verified": True, "reupgrade_verified": True,
                "cleanup_verified": True, "uninstall_idempotent": True, "reinstall_verified": True,
                "historical_installer_sha256": hashlib.sha256((previous_source / "install.py").read_bytes()).hexdigest()}
            if maintenance is not None or previous == "0.9.0-rc.13":
                workshop_transition["historical_runtime_tree_sha256"] = historical_runtime_digest(previous_source)
            if maintenance is not None:
                workshop_transition["maintenance"] = maintenance
                workshop_transition["installed_job_journey"] = installed_jobs
        require(not list(home.iterdir()), "No real shell or home configuration changed")
    report = {"schema": 1, "commit": args.commit or None, "version": candidate, "status": "passed", "scope": scope,
        "effective_uid": os.geteuid(), "checks": checks, "count": len(checks), "transitions": transitions,
        "entry_guards": entry_guards,
        "historical_source": "v0.9.0-rc.4 (caller-supplied immutable source)",
        "current_archive_sha256": current_digest,
        "archive_source_uid": archive_source_uid,
        "installer_sha256": hashlib.sha256(installer.read_bytes()).hexdigest(),
        "harness_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
        "historical_launcher_sha256": hashlib.sha256((old / "tools/disktest_launcher.py").read_bytes()).hexdigest(),
        "physical_target_operations": 0, "actual_system_default_prefix_touched": False,
        "limitations": ["Disposable prefix and isolated home only", "No physical or operator qualification"]}
    if workshop_transition is not None:
        report["workshop_transition"] = workshop_transition
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
