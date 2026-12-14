"""Reconcile an external request roster against verified, historical jobs.

Read a JSON object with requests, observations and investigations on stdin.
Pass the absolute private jobs directory as the sole argument. A witnessed
custody assertion is external input. This tool never probes a live device.
"""
from collections import Counter
import json
import os
from pathlib import Path
import re
import sys


ERROR = "DISKTEST ERROR"
MAX_PACKET = 2 * 1024 * 1024
CASE_FIELDS = ("incident", "first_divergence", "containment", "owner", "next")
CLOSURE_FIELDS = ("cause", "prevention", "retest")


def _text(value):
    return isinstance(value, str) and value.isprintable() and bool(value.strip())


def _complete(record, fields):
    return all(_text(record.get(field)) for field in fields)


def _index(rows, *, roster=None):
    if not isinstance(rows, list):
        raise ValueError("Expected a list of request records")
    index, jobs = {}, set()
    for row in rows:
        key = row.get("id") if isinstance(row, dict) else None
        if not _text(key) or key in index:
            raise ValueError("Invalid or duplicate request")
        if roster is None:
            if "retry_of" in row and (not _text(row["retry_of"]) or row["retry_of"] not in index):
                raise ValueError("Retry must refer to an earlier request")
        else:
            job = row.get("job_id")
            if (key not in roster or not isinstance(job, str) or not re.fullmatch("[0-9a-f]{32}", job)
                    or job in jobs or row.get("custody") not in ("active", "lost", "settled", "unknown")):
                raise ValueError("Invalid or duplicate custody record")
            jobs.add(job)
        index[key] = row
    return index


def _classify(observation, report):
    custody = observation.get("custody")
    if not _text(observation.get("witness")) or custody == "unknown":
        return "unaccounted", "missing independent custody", None
    if report is None:
        if custody == "lost":
            return ERROR, "witnessed loss before receipt", None
        return "unaccounted", "job absent", None
    if (not isinstance(report, dict) or report.get("job_id") != observation["job_id"]
            or any(report.get(key) is not False for key in
                   ("operation_authorization", "target_accessed", "accepted_runtime_coverage"))):
        return "disputed", "invalid historical inspection", None
    if report.get("status") == "incomplete" and report.get("decision") is None:
        if custody == "lost":
            return ERROR, "witnessed loss before closure", None
        if custody == "active" and _complete(observation, ("supervisor", "next_check")):
            return "active", "supervised", None
        return "unaccounted", "incomplete job without supervision", None
    decision = report.get("decision")
    if (custody != "settled" or report.get("status") != "closed" or not isinstance(decision, dict)
            or decision.get("job_id") != observation["job_id"]
            or report.get("outstanding_commands") != [] or report.get("outstanding_local_io") != []
            or report.get("torn_tail") or not isinstance(decision.get("result"), dict)
            or not isinstance(decision.get("decision_id"), str)
            or not re.fullmatch("[0-9a-f]{64}", decision["decision_id"])):
        return "disputed", "decision and custody disagree", None
    verdict = decision["result"].get("verdict")
    if verdict == "STOP" and observation.get("restriction") not in ("authority", "procedure", "safety"):
        return "disputed", "missing restriction", None
    grades = {"PASS · FAST": ("pass-fast", 5), "HOLD": ("hold", 6)}
    result = decision["result"]
    if verdict in grades:
        if (type(result.get("exit_code")) is not int or
                (result.get("disposition"), result["exit_code"]) != grades[verdict]):
            return "disputed", "grade and disposition disagree", None
    elif verdict not in ("PASS", "FAIL", "STOP", ERROR):
        return "disputed", "unknown terminal classification", None
    return verdict, "verified decision", decision


def reconcile(requests, observations, investigations, read_job):
    """Keep every request in input order. Only the historical reader supplies decisions."""
    roster = _index(requests)
    observed = _index(observations, roster=roster)
    if (not roster or not isinstance(investigations, dict)
            or any(k not in roster or not isinstance(v, dict) for k, v in investigations.items())):
        raise ValueError("Empty roster or orphan investigation")
    rows, gaps, open_cases, decisions = [], [], [], set()
    for key, request in roster.items():
        observation = observed.get(key, {})
        job = observation.get("job_id", "")
        report = read_job(job) if job else None
        state, basis, decision = _classify(observation, report)
        case = investigations.get(key, {})
        row = dict(id=key, retry_of=request.get("retry_of", ""), job_id=job, state=state, basis=basis,
                   decision_id="", incident=case.get("incident", ""), witness=observation.get("witness", ""))
        if decision is not None:
            digest = decision["decision_id"]
            if digest in decisions:
                raise ValueError("Duplicate decision")
            decisions.add(digest)
            row.update(decision_id=digest, category=decision["result"].get("category", ""),
                       disposition=decision["result"].get("disposition", ""))
        if isinstance(report, dict):
            row["last_sequence"] = report.get("records_verified")
        if state == "active":
            row.update(supervisor=observation["supervisor"], next_check=observation["next_check"])
        if state in ("disputed", "unaccounted") or (state == ERROR and not _complete(case, CASE_FIELDS)):
            gaps.append(key)
        if state == ERROR and not _complete(case, CASE_FIELDS + CLOSURE_FIELDS):
            open_cases.append(key)
        rows.append(row)
    return {"rows": rows, "counts": dict(Counter(row["state"] for row in rows)),
            "investigation_gaps": gaps, "open_errors": open_cases,
            "promotion_ready": False, "operation_authorization": False}


def main():
    if len(sys.argv) != 2 or os.geteuid() == 0:
        raise ValueError("Run as an ordinary user with one private jobs directory")
    directory = Path(sys.argv[1])
    if not directory.is_absolute() or ".." in directory.parts or not directory.is_dir():
        raise ValueError("An existing absolute jobs directory is required")
    sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "source"))
    from disktest import job_history, journal_setup, runtime_errors, value_parsing

    identity = journal_setup.log_operator_identity()
    packet = sys.stdin.buffer.read(MAX_PACKET + 1)
    if len(packet) > MAX_PACKET:
        raise ValueError("Handover packet exceeds two MiB")
    data = value_parsing.strict_json_loads(packet.decode("utf-8"))
    if not isinstance(data, dict) or set(data) != {"requests", "observations", "investigations"}:
        raise ValueError("Expected requests, observations and investigations")

    def inspect(key):
        try:
            return job_history.inspect_job(directory / ("job-" + key + ".job.jsonl"), identity,
                                           include_sample=False)
        except FileNotFoundError as exc:
            if exc.filename == "job-" + key + ".job.jsonl":
                return None
            return {}
        except (OSError, runtime_errors.CheckError):
            return {}

    audit = reconcile(read_job=inspect, **data)
    print(json.dumps(audit, sort_keys=True))
    return int(bool(audit["investigation_gaps"] or audit["open_errors"]))


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (ValueError, OSError) as error:
        sys.exit("Invalid handover: %s" % error)
