#!/usr/bin/env python3
"""Execute every built-in synthetic scenario through the delivered CLI.

Four isolated processes run concurrently. Every invocation explicitly includes
--simulate; this harness accepts no device and never authorizes real hardware.
"""
import argparse
import ast
import concurrent.futures
import hashlib
import json
import os
import platform
import signal
import time
import tempfile
import re
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from source_metadata import runtime_declarations, runtime_binding


ROOT = Path(__file__).resolve().parent.parent
EXPECTED = {
    'sata-hdd': (0, 'PASS'), 'sas-hdd': (0, 'PASS'), 'sata-ssd': (0, 'PASS'), 'ssd-no-discard': (0, 'PASS'),
    'nvme-ssd': (0, 'PASS'), 'nvme-4kn': (0, 'PASS'), 'nvme-legacy-dell': (0, 'PASS'),
    'nvme-permission-denied': (3, 'BLOCKED — DIAGNOSTICS ONLY'), 'hpe-hdd': (0, 'PASS'),
    'hpe-ssd': (0, 'PASS'), 'missing-host-tools': (3, 'BLOCKED — REQUIRED EVIDENCE OR ACCEPTANCE'),
    'read-backend-unavailable': (3, 'BLOCKED — REQUIRED EVIDENCE OR ACCEPTANCE'),
    'emc-520': (4, 'STOP'), 'sun-disk': (4, 'STOP LOCAL'), 'usb-limited': (3, 'BLOCKED — DIAGNOSTICS ONLY'),
    'medium-error': (2, 'FAIL DRIVE'), 'crc-error': (3, 'BLOCKED — CONNECTION'),
    'unsupported-selftest': (0, 'PASS'), 'identity-change': (2, 'STOPPED UNSAFE'),
    'discard-error': (3, 'BLOCKED — REQUIRED EVIDENCE OR ACCEPTANCE'), 'cancel': (130, 'INCOMPLETE — INTERRUPTED'),
    'sata-hdd-1k': (0, 'PASS'), 'sata-hdd-2k': (0, 'PASS'),
    'sata-8k-physical': (0, 'PASS'),
    'nvme-8k': (3, 'BLOCKED — REQUIRED EVIDENCE OR ACCEPTANCE'), 'sas-4kn-pi2': (0, 'PASS'),
    'scsi-8k-native': (4, 'STOP'), 'ata-pending': (2, 'FAIL DRIVE'),
    'nvme-worn': (3, 'BLOCKED — REQUIRED EVIDENCE OR ACCEPTANCE'), 'scsi-history': (3, 'BLOCKED — REQUIRED EVIDENCE OR ACCEPTANCE'),
    'async-fallback': (0, 'PASS'), 'flush-error': (3, 'BLOCKED — CONNECTION'),
    'unknown-media': (0, 'PASS'), 'encrypted-layout': (3, 'BLOCKED — REQUIRED EVIDENCE OR ACCEPTANCE'),
    'inactive-member': (3, 'BLOCKED — REQUIRED EVIDENCE OR ACCEPTANCE'), 'sed-locked': (4, 'STOP'),
    'missing-metadata-tools': (3, 'BLOCKED — REQUIRED EVIDENCE OR ACCEPTANCE'),
    'hpe-unknown-defects': (3, 'BLOCKED — REQUIRED EVIDENCE OR ACCEPTANCE'), 'other-disk-events': (0, 'PASS'),
    'hot-hdd': (0, 'PASS'), 'hot-ssd': (0, 'PASS'),
    'nvme-temperature': (0, 'PASS'),
    'diagnostic-gap': (3, 'BLOCKED — REQUIRED EVIDENCE OR ACCEPTANCE'),
    'diagnostic-command-gap': (3, 'DISKTEST ERROR — INCOMPLETE'),
    'read-resume': (0, 'PASS'), 'write-resume': (0, 'PASS'),
    'write-local-fault': (3, 'BLOCKED — CONNECTION'), 'write-growing-fault': (2, 'FAIL DRIVE'),
    'sata-hdd-1536': (3, 'BLOCKED — REQUIRED EVIDENCE OR ACCEPTANCE'), 'sata-ssd-3072': (3, 'BLOCKED — REQUIRED EVIDENCE OR ACCEPTANCE'),
    'sas-short-same-hour': (0, 'PASS'),
}
RESULT_LABELS = {
    'PASS': 'Required tests completed',
    'FAIL DRIVE': 'Drive failed required checks',
    'STOPPED UNSAFE': 'Testing stopped: target safety needs attention',
    'STOP': 'Testing needs a compatible system',
    'STOP LOCAL': 'Full logical read completed; specialist acceptance remains',
    'BLOCKED — DIAGNOSTICS ONLY': 'Diagnostics collected. Testing is still required',
    'BLOCKED — CONNECTION': 'Testing incomplete: connection needs attention',
    'DISKTEST ERROR — INCOMPLETE': 'Not qualified for release',
    'BLOCKED — REQUIRED EVIDENCE OR ACCEPTANCE': 'BLOCKED — Not qualified for release',
    'INCOMPLETE — INTERRUPTED': 'Testing interrupted. Coverage is incomplete',
    'BLOCKED — THERMAL': 'Testing incomplete: temperature needs attention',
}


RECOVERED_SCENARIOS = frozenset(("read-resume", "write-resume"))


def scenario_result_label(name, version=None):
    if version in ("0.9.0-rc.10", "0.9.0-rc.11", "0.9.0-rc.12") and name in RECOVERED_SCENARIOS:
        return "PASS — Recovered"
    return RESULT_LABELS[EXPECTED[name][1]]


def emitted_synthetic_commands(buffer):
    """Rejoin wrapped command continuations before checking forbidden effects."""
    commands, current = [], None
    for line in buffer.splitlines():
        if line.startswith('  $ '):
            # Current runtime emits exact argv on an unbroken logical line.
            # The planned command preview is unindented. Do not append the
            # following native result to the command under test.
            commands.append(line[4:])
            current = None
            continue
        match = re.search(r'CMD \[SYNTHETIC\]\s+(.*)', line)
        if match:
            current = match[1]
            commands.append(current)
        elif current is not None and re.match(r'^\s{2,}\S', line) and not re.match(
                r'^\s*(?:Effect:|stdout:|stderr:|Exit status:|EXIT \[SYNTHETIC\]:|executable:|Supplied input|command:|fio status sample)', line):
            commands[-1] += ' ' + line.strip()
        else:
            current = None
    return commands


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def runtime_metadata(script):
    """Read literal version/fixture declarations without running the program."""
    values = runtime_declarations(script)
    version, scenarios = values.get('VERSION'), values.get('SCENARIOS')
    if (not isinstance(version, str) or not version or
            not isinstance(scenarios, (dict, tuple, list)) or not scenarios or
            any(not isinstance(value, str) or not value for value in scenarios) or
            len(set(scenarios)) != len(scenarios)):
        raise RuntimeError('Runtime version and unique synthetic scenario registry are required')
    if set(scenarios) != set(EXPECTED):
        raise RuntimeError('Every built-in case needs a deliberately reviewed expected result')
    return version, tuple(scenarios)


def check_cli_result(name, returncode, buffer, *, version=None):
    """Evaluate recorded bytes against code-owned expected outcomes.

    Shared by execution and release assembly so receipt-owned labels cannot
    redefine a fault scenario as a successful procedure.
    """
    if name not in EXPECTED or type(returncode) is not int or not isinstance(buffer, str):
        return False
    expected_code, expected_text = EXPECTED[name]
    card = re.split(r'\nResult\n-+\n', buffer)[-1]
    compact_card = re.sub(r'\s+', ' ', card)
    ok = (returncode == expected_code and card != buffer
          and scenario_result_label(name, version) in compact_card and 'Why:' in card and 'Next:' in card
          and 'Traceback' not in buffer and 'SYNTHETIC' in buffer)
    if version in ("0.9.0-rc.10", "0.9.0-rc.11", "0.9.0-rc.12") and name in RECOVERED_SCENARIOS:
        compact = re.sub(r'\s+', ' ', buffer)
        ok = (ok and card.lstrip().startswith("PASS — Recovered\n") and
              "the original incident and verified recovery remain in the evidence" in compact_card and
              "Finding (resolved):" in compact)
        if name == "read-resume":
            ok = ok and "Full readback: full logical read complete" in compact
        else:
            ok = ok and "Full zero write: COMPLETE" in compact and "persistence barriers completed" in compact
    if name in ('sun-disk', 'unknown-media', 'encrypted-layout', 'inactive-member', 'diagnostic-gap',
                'diagnostic-command-gap'):
        emitted = emitted_synthetic_commands(buffer)
        ok = ok and not any('parted ' in line or 'wipefs --all' in line or '--rw=write' in line
                            or 'dd if=/dev/zero' in line or 'blkdiscard ' in line for line in emitted)
        if name in ('sun-disk', 'diagnostic-gap'):
            compact = re.sub(r'\s+', ' ', buffer)
            ok = ok and 'Full readback: full logical read complete' in compact
        if name in ('sun-disk', 'diagnostic-gap', 'diagnostic-command-gap'):
            ok = ok and not any('smartctl -t ' in line or 'device-self-test' in line for line in emitted)
        if name == 'sun-disk':
            ok = ok and not any('sg_start ' in line or re.search(r'\btee\b.*?/delete', line) for line in emitted)
        if name == 'diagnostic-command-gap':
            ok = (ok and 'Logical reads: 0 /' in re.sub(r'\s+', ' ', buffer) and
                  'Coverage: 0 unique bytes read; 0 written; 0 compared; 0 persisted' in compact_card)
            ok = ok and not any('--rw=read' in line or re.search(r'\bif=(?:/dev/|/proc/self/fd/)', line)
                                for line in emitted)
    if name in ('hot-hdd', 'hot-ssd', 'nvme-temperature'):
        compact = re.sub(r'\s+', ' ', buffer)
        stages = re.search(r'Steps: (\d+) complete / (\d+) planned', compact)
        coverage = ('Full zero write: COMPLETE' if name == 'hot-hdd' else
                    'Full readback: full logical read complete')
        ok = ok and 'Temperature guard: off' in compact and coverage in compact and 'Continuing approved work' in compact
        not_needed = re.search(r'Steps: \d+ complete / \d+ planned; (\d+) not needed', compact)
        ok = ok and bool(stages and int(stages[1]) > 0 and
                        int(stages[1]) + (int(not_needed[1]) if not_needed else 0) == int(stages[2]))
    if name in ('hpe-hdd', 'hpe-ssd'):
        emitted = emitted_synthetic_commands(buffer)
        ok = ok and any('--rw=write' in line for line in emitted)
        ok = ok and any('--rw=read' in line or re.search(r'\bif=(?:/dev/|/proc/self/fd/)', line) for line in emitted)
        ok = ok and not any('dd if=/dev/zero' in line or 'smartctl -t long' in line for line in emitted)
        ok = ok and 'Full readback: full logical read complete' in re.sub(r'\s+', ' ', buffer)
    if name in ('missing-host-tools', 'read-backend-unavailable'):
        emitted = emitted_synthetic_commands(buffer)
        compact = re.sub(r'\s+', ' ', buffer)
        ok = ok and any('smartctl -t long' in line for line in emitted)
        ok = ok and 'Internal tests: short, long fresh completion verified' in compact
        ok = ok and 'Full zero write: COMPLETE' not in compact and 'Full readback: full logical read complete' not in compact
    return ok


def supervise_case(argv, warning=30.0, hard=300.0, cwd=ROOT, *, env=None):
    """Supervise one isolated synthetic process and preserve slow or incomplete traces."""
    if not 0 < warning < hard:
        raise ValueError("Simulation warning must precede the hard deadline")
    started = time.monotonic()
    evidence = {"warning_seconds": warning, "hard_seconds": hard, "timed_out": False, "warnings": []}
    check = started + warning
    high_water = 0
    with subprocess.Popen(argv, stdout=subprocess.PIPE, stderr=subprocess.PIPE, stdin=subprocess.DEVNULL,
                          cwd=str(cwd), env=env, start_new_session=True) as process:
        while True:
            try:
                stdout, stderr = process.communicate(timeout=max(0.001, min(check, started + hard) - time.monotonic()))
                break
            except subprocess.TimeoutExpired as exc:
                now = time.monotonic()
                # Output volume and repeated heartbeats are not stage progress.
                records = {line.strip() for line in (exc.output or b"").splitlines()
                           if line.strip().startswith((b"Accepted coverage:", b"Accepted stage evidence:"))}
                evidence["warnings"].append({"elapsed_seconds": round(now - started, 3),
                    "distinct_proofs": len(records), "new_proof": len(records) > high_water})
                high_water = max(high_water, len(records))
                if now >= started + hard:
                    evidence["timed_out"] = True
                    # This session contains only our simulator and its child writers.
                    try:
                        os.killpg(process.pid, signal.SIGKILL)
                    except ProcessLookupError:
                        pass
                    stdout, stderr = process.communicate()
                    break
                check = now + warning
    evidence["elapsed_seconds"] = round(time.monotonic() - started, 3)
    return subprocess.CompletedProcess(argv, process.returncode, stdout.decode("utf-8", "replace"),
                                       stderr.decode("utf-8", "replace")), evidence


def check_history(name, history, buffer):
    """Compare independent scenario expectations with retained CLI identifiers."""
    if not isinstance(history, dict):
        return False
    code, label = EXPECTED[name]
    verdict = next((v for v in ("PASS", "FAIL", "STOP", "BLOCKED", "INCOMPLETE", "DISKTEST ERROR") if label.startswith(v)), None)
    post = {"identity-change": "prohibited", "nvme-permission-denied": "attempted-unavailable",
            "usb-limited": "attempted-unavailable", "diagnostic-command-gap": "attempted-unavailable"}
    return (history.get("status") == "closed" and history.get("post") == post.get(name, "current")
            and type(history.get("exit_code")) is int and history["exit_code"] == code
            and history.get("verdict") == verdict and verdict is not None
            and all(isinstance(history.get(key), str) and re.fullmatch(r"[0-9a-f]{64}", history[key])
                    for key in ("decision_id", "job_sha256", "debug_sha256"))
            and re.findall(r"Decision ID: ([0-9a-f]{64})\b", buffer) == [history["decision_id"]]
            and re.findall(r"Job state: [^\n]+/job-([0-9a-f]{32})\.job\.jsonl", buffer) == [history.get("job_id")])


def inspect_case(script, state, env):
    """Check one disposable run via the public reader, then hash its actual Debug bytes."""
    job, = (state / "disktest/jobs").glob("*.job.jsonl")
    debug, = (state / "disktest/logs").glob("session-*.jsonl")
    inspection = subprocess.run([sys.executable, "-I", "-S", "-B", str(script), "job", "inspect",
                                 str(job), "--json", "--no-log"], cwd=str(ROOT), env=env,
                                stdin=subprocess.DEVNULL, capture_output=True, timeout=90)
    if inspection.returncode:
        raise ValueError("Historical inspection failed: " + inspection.stderr.decode("utf-8", "replace")[-400:])
    report = json.loads(inspection.stdout)
    decision = report["decision"]
    if (not isinstance(decision, dict) or report["job_id"] != decision["job_id"]
            or report["last_sha256"] != decision["job_sha256"] or report["target_accessed"] is not False
            or report["operation_authorization"] is not False or report["accepted_runtime_coverage"] is not False):
        raise ValueError("Job receipt lacks its exact non-authorizing decision")
    raw = debug.read_bytes()
    receipt = dict(role="internal-debug", sequence=len(raw.splitlines()), bytes=len(raw),
                   sha256=hashlib.sha256(raw).hexdigest())
    if decision["journals"] != [receipt]:
        raise ValueError("Actual Debug journal differs from the decision")
    return dict(job_id=report["job_id"], status=report["status"], decision_id=decision["decision_id"],
                job_sha256=decision["job_sha256"], debug_sha256=receipt["sha256"],
                post=decision["post"]["state"], verdict=decision["result"]["verdict"],
                exit_code=decision["result"]["exit_code"])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output-dir', type=Path, required=True)
    options = parser.parse_args()
    destination = options.output_dir.resolve()
    destination.mkdir(parents=True, exist_ok=True)
    script = ROOT / 'run.py'
    before = sha(script)
    runtime_before = runtime_binding(script.parent)
    harness_before = sha(Path(__file__))
    version, scenarios = runtime_metadata(script)

    def run(name):
        argv = [sys.executable, '-I', '-B', str(script), '--simulate', name,
                '--yes', '--job-checked', '--allow-destructive', '--no-log',
                '--accept-optional-smart-gap', '--color', 'never', '--progress', 'plain', '--output', 'verbose']
        if name == 'discard-error':
            argv.append('--discard')
        history = None
        with tempfile.TemporaryDirectory(prefix="disktest-cli-") as folder:
            state = Path(folder) / "state"
            env = dict(os.environ, XDG_STATE_HOME=str(state), XDG_CONFIG_HOME=str(Path(folder) / "config"))
            try:
                completed, supervision = supervise_case(argv, env=env)
            except OSError as exc:
                completed = subprocess.CompletedProcess(argv, None, "", "Simulation launch failed: " + str(exc))
                supervision = {"timed_out": False, "launch_error": str(exc)}
            if not supervision["timed_out"] and completed.returncode is not None:
                try:
                    history = inspect_case(script, state, env)
                except (OSError, KeyError, ValueError, TypeError, subprocess.TimeoutExpired) as exc:
                    supervision["inspection_error"] = str(exc)
        buffer = completed.stdout + ('\nSTDERR:\n' + completed.stderr if completed.stderr else '')
        path = destination / (name + '.txt')
        path.write_text(buffer)
        expected_code, expected_text = EXPECTED[name]
        ok = (not supervision["timed_out"] and check_cli_result(name, completed.returncode, buffer, version=version)
              and check_history(name, history, buffer))
        return {'scenario': name, 'argv': argv, 'history': history, 'supervision': supervision, 'expected_exit': expected_code,
                'expected_disposition': expected_text, 'actual_exit': completed.returncode,
                'status': 'passed' if ok else 'failed', 'buffer': path.name,
                'buffer_sha256': sha(path), 'bytes': path.stat().st_size}

    with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
        cases = list(pool.map(run, scenarios))
    unchanged = before == sha(script) and runtime_before == runtime_binding(script.parent)
    harness_unchanged = harness_before == sha(Path(__file__))
    report = {'schema': 2, **runtime_before,
              'version': version, 'source_sha256': before, 'source_unchanged': unchanged,
              'harness_sha256': harness_before, 'harness_unchanged': harness_unchanged,
              'python_version': platform.python_version(), 'concurrent_process_limit': 4,
              'utc': datetime.now(timezone.utc).isoformat(timespec='seconds'),
              'scope': 'Actual CLI processes; synthetic hardware only; no physical commands',
              'status': 'passed' if unchanged and harness_unchanged and all(row['status'] == 'passed' for row in cases) else 'failed',
              'cases': cases}
    (destination / 'results.json').write_text(json.dumps(report, indent=2) + '\n')
    print('%s / %s synthetic CLI scenarios passed; source unchanged: %s' %
          (sum(row['status'] == 'passed' for row in cases), len(cases), unchanged))
    for row in cases:
        if row['status'] != 'passed':
            print('FAILED', row['scenario'], 'expected', row['expected_exit'], row['expected_disposition'],
                  'actual', row['actual_exit'], 'see', row['buffer'])
    return 0 if report['status'] == 'passed' else 1


if __name__ == '__main__':
    sys.exit(main())
