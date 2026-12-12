"""Crash-inspectable job history, independent of optional operator recording.

The history is evidence only. It never resumes work, approves effects, or
supplies accepted coverage to a new execution. Each accepted record has a
bounded canonical encoding; chain hashes detect corruption, not malicious
rewrites by an actor with access to the owned file.
"""
import dataclasses
import datetime
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import time

from . import destinations, journal, journal_setup, log_backing, provenance
from . import runtime_errors, status_board, version


SCHEMA = 1
RECORD_LIMIT = 512 * 1024
FILE_LIMIT = 128 * 1024 * 1024
RECORD_COUNT_LIMIT = 100000
INITIAL_HASH = "0" * 64

EVENTS = {
    "command.start": "command.intent",
    "command.admitted": "command.admitted",
    "command.launch": "command.launch",
    "command.terminal": "command.settled",
    "observation.terminal": "observation.terminal",
    "stage.start": "stage.start",
    "stage.terminal": "stage.terminal",
    "stage.accepted": "stage.accepted",
    "coverage.accepted": "coverage.accepted",
    "coverage.invalidated": "coverage.invalidated",
    "finding.created": "finding.created",
    "finding.transition": "finding.transition",
    "recovery.transition": "recovery.transition",
    "internal_io.start": "local.intent",
    "internal_io.terminal": "local.settled",
    "target.context": "target.context",
}


def state_directory(config, identity, simulated):
    if simulated and not config.recovery_state_dir:
        return journal_setup.operator_state_directory(identity).parent / "jobs"
    return destinations.resolve_directory("recovery_state_dir", config, identity, simulated=simulated)


def is_job_id(value):
    return isinstance(value, str) and bool(re.fullmatch(r"[0-9a-f]{32}", value))


def canonical(data):
    return json.dumps(data, ensure_ascii=True, sort_keys=True,
                      separators=(",", ":"), allow_nan=False).encode("ascii")


class HistoryFile(journal.EvidenceLog):
    """Reuse exclusive held-file and supervised writer custody.

    The history's open/close records are created by JobHistory, never by a
    second event sequencer. EvidenceLog owns actual file writes and sync.
    """
    def _write_open_content(self, prelude):
        if prelude:
            raise runtime_errors.CheckError("Unexpected job history prelude")

    def _write_close_content(self):
        pass

    def append(self, records, *, synchronize=True):
        if synchronize:
            self._write_bytes_and_sync(records)
        else:
            self._write_bytes(records)


class JobHistory:
    def __init__(self, device, config, policy, plan, runner):
        self.runner, self.device, self.ui = runner, device, runner.ui
        self.identity = journal_setup.log_operator_identity()
        self.job_id = os.urandom(16).hex()
        self.sequence = 0
        self.digest = INITIAL_HASH
        self._pending = bytearray()
        self._synced_sequence = 0
        self.commands = set()
        self.local_actors = set()
        self.enabled = False
        self.closed = False
        self.file = HistoryFile()
        directory = state_directory(config, self.identity, runner.simulated)
        self.path = str(directory / ("job-" + self.job_id + ".job.jsonl"))
        if not config.approved_plan_digest:
            raise runtime_errors.CheckError("Job state requires the currently reviewed plan")
        try:
            journal_setup.open_protected_log(self.file, self.path, self.identity, runner,
                                             device, prepare=True, persistent=True)
            self.file.status_observer = lambda: status_board.snapshot(runner)
            self.enabled = True
            # No authority can be recovered from this document; it identifies
            # the source and exact review that bounded the original work.
            from . import saved_settings
            self._append("job.open", {
                "job_id": self.job_id,
                "version": version.VERSION,
                "source": provenance.source_identity(),
                "target": dataclasses.asdict(runner.target_context),
                "identity": saved_settings.recovery_identity(device),
                "settings": saved_settings.recovery_settings(config),
                "reviewed_plan_sha256": config.approved_plan_digest,
                "policy_sha256": config.policy_digest,
                "plan": [dataclasses.asdict(step) for step in plan],
                "profile": policy.profile,
                "backing": self.file.directory_observation,
                "simulated": bool(runner.simulated),
                "created_unix": time.time(),
                "clock_origin_monotonic": self.ui.events.started_monotonic,
                "boot_id": _boot_id(runner.simulated),
                "authority_reusable": False,
                "coverage_reusable": False,
            })
            self.ui.events.add_sink(self.accept_event)
        except BaseException as exc:
            self._failed(exc)
            try:
                self.file.close()
            except BaseException:
                pass
            raise runtime_errors.CheckError("Required job state could not be established: " + str(exc)) from exc

    def _failed(self, exc):
        self.enabled = False
        self.runner.blocked_reason = "Required job state failed: " + str(exc)
        self.ui.log_failed = True
        self.ui._fallback(self.runner.blocked_reason + "; no later work is permitted.\n")

    def _append(self, kind, payload, *, durable=True, flush=False):
        if not self.enabled or not self.file.active:
            raise runtime_errors.CheckError("Required job state is unavailable")
        body = {"schema": SCHEMA, "sequence": self.sequence + 1, "kind": kind,
                "previous_sha256": self.digest, "payload": payload}
        digest = hashlib.sha256(canonical(body)).hexdigest()
        raw = canonical(dict(body, sha256=digest)) + b"\n"
        if (len(raw) > RECORD_LIMIT or self.file.bytes_written + len(self._pending) + len(raw) > FILE_LIMIT or
                self.sequence >= RECORD_COUNT_LIMIT):
            raise runtime_errors.CheckError("Job state exceeds its bounded record budget")
        self._pending.extend(raw)
        self.sequence += 1
        self.digest = digest
        # Auxiliary observations may share a write and sync with the next
        # critical boundary. Intent, settlement, proof and closure are durable
        # before return. A crash can lose the auxiliary tail but cannot erase
        # a previously durable intent or fabricate an accepted settlement.
        if durable or flush or len(self._pending) >= RECORD_LIMIT:
            self._flush(synchronize=durable)

    def _flush(self, *, synchronize):
        if self._pending:
            self.file.append(bytes(self._pending), synchronize=synchronize)
            self._pending.clear()
        elif synchronize and self._synced_sequence != self.sequence:
            self.file.checkpoint()
        if synchronize:
            self._synced_sequence = self.sequence

    def _check_location(self):
        def guard(fd, info):
            forbidden = 0o022 if Path(self.path).parent == Path(self.identity["home"]) else 0o077
            if info.st_uid != self.identity["uid"] or stat.S_IMODE(info.st_mode) & forbidden:
                raise runtime_errors.CheckError("Job-state directory ownership or private permissions changed")
            observation = log_backing.log_directory_guard(
                fd, info, self.device, simulated=self.runner.simulated)
            if not isinstance(observation, dict) or observation.get("volatile"):
                raise runtime_errors.CheckError("Job-state backing is no longer proven persistent")
            if not self.runner.simulated:
                space = os.fstatvfs(fd)
                if space.f_bavail * space.f_frsize < RECORD_LIMIT * 2:
                    raise runtime_errors.CheckError("Job-state filesystem lacks space for another bounded intent and settlement")
            return observation
        if self.runner.simulated:
            # Simulation has no physical backing to interrogate. Avoid a
            # per-command fork solely to repeat inexpensive FD metadata; the
            # isolated writer still verifies its destination on actual writes.
            self.file._verify_file()
            guard(self.file.directory_fd, os.fstat(self.file.directory_fd))
        else:
            self.file.validate_location(guard)

    def checkpoint(self):
        """Fresh held-path/target backing and persistent sync before effects."""
        if not self.enabled:
            raise runtime_errors.CheckError("Required job state is unavailable")
        try:
            self._check_location()
            self._flush(synchronize=True)
        except BaseException as exc:
            self._failed(exc)
            raise

    def accept_event(self, event):
        data = event.as_dict()
        original = data["kind"]
        kind = EVENTS.get(original)
        if not kind and not original.startswith(("incident.", "coverage.", "recovery.")):
            return
        kind = kind or original
        payload = dict(data["payload"], event_id=data["event_id"],
                       target_epoch=data["target_epoch"], time_utc=data["time_utc"],
                       monotonic_seconds=data["monotonic_seconds"])
        command_id = data.get("command_id", "")
        if command_id:
            payload["command_id"] = command_id
        if not self.enabled:
            return  # Original failure already blocks effects; preserve valid prefix.
        try:
            if kind in ("command.intent", "local.intent"):
                # Append and sync once: the same commit persists the new
                # intent and any preceding auxiliary observation.
                self._check_location()
            durable = kind not in ("command.admitted", "command.launch", "observation.terminal",
                                    "stage.start", "target.context")
            self._append(kind, payload, durable=durable, flush=(kind == "command.launch"))
            if kind == "command.intent":
                self.commands.add(command_id)
            elif kind == "command.settled" and payload.get("actor_state") in ("terminated", "not-launched"):
                self.commands.discard(command_id)
            elif kind == "local.intent":
                self.local_actors.add(payload["activity_id"])
            elif kind == "local.settled":
                self.local_actors.discard(payload["activity_id"])
        except BaseException as exc:
            if self.enabled:
                self._failed(exc)
            raise

    def close(self, outcome=None):
        if self.closed:
            return
        self.ui.events.remove_sink(self.accept_event)
        try:
            if self.enabled:
                self._append("job.close", {
                    "job_id": self.job_id,
                    "execution_returned": outcome is not None,
                    "outstanding_commands": sorted(self.commands),
                    "outstanding_local_io": sorted(self.local_actors),
                    "worker_observed_active": self.runner.active is not None,
                    "disposition": getattr(outcome, "disposition", "incomplete"),
                    "verdict": getattr(outcome, "verdict", "INCOMPLETE"),
                    "partial_io_unknown": bool(getattr(outcome, "partial_io_unknown", True)),
                    "mutation_attempted": bool(getattr(outcome, "mutation_attempted", False)),
                    "closed_unix": time.time(),
                    "authority_reusable": False,
                    "coverage_reusable": False,
                })
        except BaseException as exc:
            self._failed(exc)
            raise
        finally:
            self.enabled = False
            self.closed = True
            try:
                self.file.close()
            except BaseException as exc:
                self._failed(exc)
                raise


def _boot_id(simulated):
    if simulated:
        return "simulation"
    with open("/proc/sys/kernel/random/boot_id", "r", encoding="ascii") as stream:
        value = stream.read(128).strip()
    if not re.fullmatch(r"[0-9a-f-]{36}", value):
        raise runtime_errors.CheckError("No valid current boot identity for job state")
    return value


def _pairs(pairs):
    data = {}
    for key, value in pairs:
        if key in data:
            raise ValueError("duplicate record field")
        data[key] = value
    return data


def inspect_job(path, identity, *, device=None, simulated=False, include_sample=True):
    """Check a single private record using held no-follow descriptors.

    A torn final record is reported as incomplete. Other corruption is a
    refusal. Even a structurally valid complete chain is historical only.
    """
    path = Path(path)
    if not path.is_absolute() or ".." in path.parts:
        raise runtime_errors.CheckError("Job inspection needs an absolute verified filename")
    parent = os.open("/", os.O_RDONLY | os.O_DIRECTORY | os.O_CLOEXEC)
    try:
        for name in path.parts[1:-1]:
            fd = os.open(name, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC, dir_fd=parent)
            os.close(parent)
            parent = fd
        if device is not None:
            backing = log_backing.log_directory_guard(parent, os.fstat(parent), device, simulated=simulated)
            if not isinstance(backing, dict) or backing.get("volatile"):
                raise runtime_errors.CheckError("Historical job recovery source is not proven persistent and independent of the selected target")
        fd = os.open(path.name, os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC | os.O_NONBLOCK, dir_fd=parent)
        try:
            before = os.fstat(fd)
            if (not stat.S_ISREG(before.st_mode) or before.st_uid != identity["uid"]
                    or before.st_nlink != 1 or stat.S_IMODE(before.st_mode) != 0o600
                    or before.st_size > FILE_LIMIT):
                raise runtime_errors.CheckError("Job record is not the intended account's bounded private regular file")
            sequence, digest, torn = 0, INITIAL_HASH, False
            header, closure = None, None
            commands, local = set(), set()
            seen_commands, seen_local, launched = set(), set(), set()
            accepted, verified_bytes = 0, 0
            coverage_events, stage_terminals = [], []
            active_stage = ""
            mutation_attempted = False
            updated_unix = 0
            with os.fdopen(os.dup(fd), "rb") as stream:
                while True:
                    raw = stream.readline(RECORD_LIMIT + 1)
                    if not raw:
                        break
                    if len(raw) > RECORD_LIMIT or sequence >= RECORD_COUNT_LIMIT:
                        raise runtime_errors.CheckError("Job record exceeds its inspection bound")
                    if not raw.endswith(b"\n"):
                        torn = True
                        break
                    doc = json.loads(raw.decode("ascii"), object_pairs_hook=_pairs,
                                     parse_constant=lambda value: (_ for _ in ()).throw(ValueError(value)))
                    if (not isinstance(doc, dict) or set(doc) != {"schema", "sequence", "kind", "previous_sha256", "payload", "sha256"}
                            or type(doc["sequence"]) is not int or doc["sequence"] != sequence + 1
                            or type(doc["schema"]) is not int or doc["schema"] != SCHEMA
                            or not isinstance(doc["kind"], str) or not isinstance(doc["payload"], dict)
                            or doc["previous_sha256"] != digest):
                        raise runtime_errors.CheckError("Job history sequence or schema is invalid")
                    check = doc.pop("sha256")
                    if check != hashlib.sha256(canonical(doc)).hexdigest():
                        raise runtime_errors.CheckError("Job history record hash mismatch")
                    digest, sequence = check, sequence + 1
                    verified_bytes += len(raw)
                    kind, payload = doc["kind"], doc["payload"]
                    if isinstance(payload.get("time_utc"), str):
                        observed = datetime.datetime.fromisoformat(payload["time_utc"])
                        if observed.tzinfo is not None:
                            updated_unix = max(updated_unix, observed.timestamp())
                    if closure is not None:
                        raise runtime_errors.CheckError("Job history contains records after closure")
                    if sequence == 1:
                        if (kind != "job.open" or not re.fullmatch(r"[0-9a-f]{32}", str(payload.get("job_id", "")))
                                or payload.get("authority_reusable") is not False
                                or payload.get("coverage_reusable") is not False):
                            raise runtime_errors.CheckError("Job history lacks its non-authorizing original header")
                        updated_unix = payload.get("created_unix", 0)
                        if type(updated_unix) not in (int, float):
                            raise runtime_errors.CheckError("Job creation clock is malformed")
                        header = payload
                    elif kind == "job.open":
                        raise runtime_errors.CheckError("Job history has duplicate opening record")
                    if kind == "command.intent":
                        key = payload.get("command_id")
                        if not isinstance(key, str) or not key or key in seen_commands:
                            raise runtime_errors.CheckError("Job command intent identity is invalid")
                        commands.add(key)
                        seen_commands.add(key)
                    elif kind == "command.launch":
                        key = payload.get("command_id")
                        if key not in commands or key in launched:
                            raise runtime_errors.CheckError("Job launch lacks a unique intent")
                        launched.add(key)
                    elif kind == "command.settled":
                        key = payload.get("command_id")
                        if key not in commands:
                            raise runtime_errors.CheckError("Job settlement lacks an outstanding intent")
                        if payload.get("actor_state") in ("terminated", "not-launched"):
                            commands.remove(key)
                    elif kind == "local.intent":
                        key = payload.get("activity_id")
                        if not isinstance(key, str) or not key or key in seen_local:
                            raise runtime_errors.CheckError("Local actor intent identity is invalid")
                        local.add(key)
                        seen_local.add(key)
                    elif kind == "local.settled":
                        key = payload.get("activity_id")
                        if key not in local:
                            raise runtime_errors.CheckError("Local settlement lacks an outstanding intent")
                        local.remove(key)
                    elif kind == "stage.start":
                        active_stage = payload.get("key", "")
                        mutation_attempted |= payload.get("mutation") is True
                    elif kind == "stage.terminal":
                        stage_terminals.append({name: payload.get(name) for name in ("key", "status", "elapsed")})
                        if active_stage == payload.get("key"):
                            active_stage = ""
                    elif kind.startswith("coverage."):
                        accepted += kind == "coverage.accepted"
                        if include_sample and len(coverage_events) < 32 and len(raw) <= 4096:
                            coverage_events.append({"kind": kind, "sequence": sequence, "payload": payload})
                    elif kind == "job.close":
                        if (header is None or payload.get("job_id") != header["job_id"] or
                                payload.get("outstanding_commands") != sorted(commands) or
                                payload.get("outstanding_local_io") != sorted(local)
                                or payload.get("authority_reusable") is not False
                                or payload.get("coverage_reusable") is not False):
                            raise runtime_errors.CheckError("Job closure does not reconcile with recorded actor custody")
                        closure = payload
                        if type(payload.get("closed_unix")) in (int, float):
                            updated_unix = max(updated_unix, payload["closed_unix"])
                        mutation_attempted |= payload.get("mutation_attempted") is True
                    elif kind.startswith("job.") and kind != "job.open":
                        raise runtime_errors.CheckError("Unrecognized structural job history record")
            after = os.fstat(fd)
            named = os.stat(path.name, follow_symlinks=False, dir_fd=parent)
            fingerprint = lambda info: (info.st_dev, info.st_ino, info.st_size,
                info.st_mtime_ns, info.st_ctime_ns, info.st_nlink, info.st_uid, info.st_mode)
            if fingerprint(before) != fingerprint(after) or fingerprint(after) != fingerprint(named):
                raise runtime_errors.CheckError("Job history changed during inspection")
            if os.readlink("/proc/self/fd/" + str(parent)) != str(path.parent):
                raise runtime_errors.CheckError("Job-state directory moved during inspection")
            if header is None:
                raise runtime_errors.CheckError("No complete job history header")
            named_id = re.fullmatch(r"job-([0-9a-f]{32})\.job\.jsonl", path.name)
            if named_id and named_id.group(1) != header["job_id"]:
                raise runtime_errors.CheckError("Selected job filename disagrees with the historical ID")
            clean = bool(closure and not torn and not commands and not local
                         and closure.get("execution_returned") and not closure.get("worker_observed_active"))
            return {"schema_version": SCHEMA, "report_type": "historical_job_inspection",
                    "job_id": header["job_id"], "path": str(path),
                    "status": "closed" if clean else "incomplete",
                    "records_verified": sequence, "last_sha256": digest,
                    "torn_tail": torn, "header": header, "closure": closure,
                    "updated_unix": updated_unix, "bytes_verified": verified_bytes,
                    "historical_stage_terminals": stage_terminals, "active_stage": active_stage,
                    "mutation_may_have_been_attempted": mutation_attempted,
                    "outstanding_commands": sorted(commands), "outstanding_local_io": sorted(local),
                    "historical_coverage_records": accepted, "historical_coverage_event_sample": coverage_events,
                    "coverage_detail": "Sample only; exact historical records remain in the original job file",
                    "operation_authorization": False,
                    "accepted_runtime_coverage": False, "target_accessed": False}
        except (OSError, ValueError, TypeError, RecursionError) as exc:
            raise runtime_errors.CheckError("Job history inspection failed: " + str(exc)) from exc
        finally:
            os.close(fd)
    finally:
        os.close(parent)


def settings_record(report, now=None):
    """Project verified historical data into the existing fresh-selection validator.

    No coverage, actor ownership or old consent is transferred. A missing/torn
    closure is deliberately represented as an earlier possibly partial effect.
    """
    from . import text_formatting
    header = report.get("header")
    if not isinstance(header, dict) or report.get("operation_authorization") is not False:
        raise runtime_errors.CheckError("Settings recovery requires an inspected historical job")
    closure = report.get("closure") or {}
    created, updated = header["created_unix"], report["updated_unix"]
    if (type(created) not in (int, float) or type(updated) not in (int, float) or
            not 0 <= created <= updated <= (time.time() if now is None else now)):
        raise runtime_errors.CheckError("Job history settings timestamps are invalid")
    stages = report["historical_stage_terminals"]
    plan = [step["key"] for step in header["plan"]]
    clean = report["status"] == "closed"
    status = ("running" if not clean else "finished" if closure.get("disposition") == "pass"
              else "interrupted" if closure.get("disposition") == "interrupted" else "stopped")
    # This is an in-memory adapter to the old settings validator, not a
    # fabricated legacy sidecar. The old log count asserts no synchronization
    # or accepted runtime ranges.
    return {"schema_version": 1, "document_type": "disktest-settings-recovery",
            "program_version": header["version"], "run_id": report["job_id"],
            "started_unix": created, "updated_unix": updated,
            "identity": header["identity"], "settings": header["settings"],
            "policy_digest": header["policy_sha256"], "status": status,
            "stage": report["active_stage"], "stages": stages, "plan_keys": plan,
            "summary": {
                "verdict": text_formatting.safe_text(closure.get("verdict", "INCOMPLETE"))[:1024],
                "message": "Historical verified prefix only; old effects, coverage and authority are not resumed.",
                "partial_io_unknown": not clean or closure.get("partial_io_unknown") is not False,
                "mutation_attempted": bool(report["mutation_may_have_been_attempted"])},
            "log": {"name": Path(report["path"]).name, "bytes_synced": 0}}


def recover_history(path, device, runner, identity):
    """Historical settings only; actual target and policy must be reviewed afresh."""
    report = runner.local_io("Check historical job state", lambda: inspect_job(
        Path(path), identity, device=device, simulated=runner.simulated, include_sample=False))
    if report["header"].get("simulated") != bool(runner.simulated):
        raise runtime_errors.CheckError("Synthetic/live job settings cannot be transferred between routes")
    try:
        record = settings_record(report)
    except (KeyError, ValueError, TypeError) as exc:
        raise runtime_errors.CheckError("Historical job settings are malformed") from exc
    return {"record": record, "path": str(path),
            "age_seconds": max(0, time.time() - record["updated_unix"])}


def discover_history(directory, device, runner, identity):
    """Bounded, same-target incomplete-job suggestions from one selected directory.

    Closed histories remain available by explicit path. No recursive filesystem
    search and no automatic old-byte credit or resume is offered.
    """
    from . import saved_settings
    directory = Path(directory)
    wanted = saved_settings.recovery_identity(device)
    def inspect():
        result = {"records": [], "warnings": [], "truncated": False}
        parent = destinations.open_verified_parent(directory / "candidate", identity, strict=os.geteuid() == 0)
        try:
            candidates = []
            with os.scandir(parent) as entries:
                for number, entry in enumerate(entries):
                    if number >= 4096:
                        result["truncated"] = True
                        break
                    if not re.fullmatch(r"job-[0-9a-f]{32}\.job\.jsonl", entry.name):
                        continue
                    try:
                        info = entry.stat(follow_symlinks=False)
                    except OSError:
                        continue
                    if (not stat.S_ISREG(info.st_mode) or info.st_uid != identity["uid"] or
                            info.st_nlink != 1 or info.st_size > FILE_LIMIT or
                            time.time() - info.st_mtime > 86400):
                        continue
                    candidates.append((info.st_mtime_ns, info.st_size, entry.name))
                    if len(candidates) > 16:
                        candidates.sort(reverse=True)
                        candidates.pop()
                        result["truncated"] = True
            consumed = 0
            for _, size, name in sorted(candidates, reverse=True):
                consumed += size
                if consumed > FILE_LIMIT:
                    result["truncated"] = True
                    break
                try:
                    report = inspect_job(directory / name, identity, device=device, simulated=runner.simulated, include_sample=False)
                    if (report["status"] != "incomplete" or report["header"].get("simulated") != bool(runner.simulated)
                            or report["header"].get("identity") != wanted):
                        continue
                    record = settings_record(report)
                    result["records"].append({"record": record, "path": str(directory / name),
                                              "age_seconds": max(0, time.time() - record["updated_unix"])})
                    if len(result["records"]) >= 5:
                        result["truncated"] = True
                        break
                except (runtime_errors.CheckError, ValueError, OSError, KeyError, TypeError) as exc:
                    if len(result["warnings"]) < 8:
                        result["warnings"].append(name + ": " + str(exc)[:200])
        finally:
            os.close(parent)
        return result
    return runner.local_io("Checking incomplete historical jobs", inspect)
