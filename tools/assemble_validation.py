#!/usr/bin/env python3
"""Validate CI evidence and create the permanent release validation attachment.

No result is accepted solely because a report calls itself passed. Method IDs,
input hashes, CLI buffers, interpreter identity and packaged bytes must agree.
This tool never accesses a storage device.
"""
import argparse
import hashlib
import json
from pathlib import Path
import re
import sys
import tempfile
import zipfile

import native_receipt
from validate_cli08 import EXPECTED, check_cli_result, check_history, runtime_metadata
from build_release import adaptive_input, build_release, clean_snapshot, git
from qualify_software083 import test_catalog
from source_metadata import OFFLINE_SCOPE, application_inputs, runtime_binding, verify_runtime_binding
from validation_lanes import RC10_LAYOUT
from validation_lanes import required_python, preview_lane, require_interpreter, require_preview_status, linux_images, expanded, baseline_commit, workshop_predecessor, PREDECESSOR_RUNTIME


class ReceiptError(ValueError):
    pass


def require(condition, message):
    if not condition:
        raise ReceiptError(message)


def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def read_json(path):
    def unique(pairs):
        result = {}
        for key, value in pairs:
            require(key not in result, "Duplicate JSON field: " + key)
            result[key] = value
        return result
    return json.loads(Path(path).read_text(encoding="utf-8"), object_pairs_hook=unique)


def contained(root, name):
    relative = Path(name)
    require(not relative.is_absolute() and bool(relative.parts) and
            ".." not in relative.parts and "\\" not in name,
            "Receipt path is not a relative payload path: " + name)
    path = root / relative
    require(path.is_file() and not path.is_symlink() and
            root.resolve() in path.resolve().parents,
            "Receipt path is missing, linked or outside its root: " + name)
    return path


def expected_inputs(root, application=False):
    test_paths = set((root / "tests").rglob("*.py"))
    tool_paths = set((root / "tools").rglob("*.py")) | set((root / "tools").rglob("*.sh"))
    fixture_paths = {p for p in (root / "tests/fixtures").rglob("*")
                     if p.is_file() and "__pycache__" not in p.parts and p.suffix != ".py"}
    fixture_paths.update(root / name for name in ("examples/disktest/policy.example.json", "examples/disktest/preferences.example.json"))
    document_paths = {root / "docs/PHYSICAL_QUALIFICATION_TEMPLATE.json"}
    if application:
        fixtures, documents = application_inputs(root)
        fixture_paths.update(fixtures)
        document_paths.update(documents)
    def hashes(paths):
        return {p.relative_to(root).as_posix(): digest(p) for p in sorted(paths)
                if not adaptive_input(p.relative_to(root))}
    return {"test_source_hashes": hashes(test_paths), "tool_source_hashes": hashes(tool_paths),
            "support_source_hashes": hashes({root / "install.py"} if (root / "install.py").is_file() else set()),
            "fixture_and_config_hashes": hashes(fixture_paths),
            "document_hashes": hashes(document_paths)}


def validate_suite(report, root, source_hash, python_version):
    require(report.get("schema") in (2, 3), "Unsupported historical suite receipt")
    _check_methods(report,root,source_hash,python_version,test_catalog(root))


def require_tracked_inputs(root, names):
    tracked = set(git(root,"ls-files","-z").decode("utf-8").split("\0"))
    extras = sorted(set(names) - tracked)
    require(not extras, "Untracked application input " + repr(extras[:1]))


def validate_application_suite(report, root, python_version):
    """Verify an application-only run. This cannot satisfy the historic release catalog."""
    require(isinstance(python_version, str) and re.fullmatch(r"3\.\d+\.\d+(?:(?:a|b|rc)\d+)?",python_version)
            and report.get("python_version") == python_version and report.get("python_implementation") == "CPython",
            "Application interpreter differs from its exact CPython lane")
    require(all(type(report.get(key)) is int for key in
                ("schema", "runtime_source_schema", "test_methods_run", "error_entries", "failure_entries"))
            and report.get("scope") == OFFLINE_SCOPE
            and all(report.get(key) == [] for key in ("error_tests", "failure_tests", "skips",
                    "expected_failures", "unexpected_successes", "changed_files")),
            "Application receipt has missing or contradictory scope, counts or exceptions")
    require(report.get("schema") == 4 and report.get("suite") == "tests.engine"
            and report.get("physical_qualification_performed") is False
            and report.get("source_commit") == clean_snapshot(root),
            "Application receipt has the wrong identity, revision or scope")
    groups = _check_methods(report,root,digest(root/"run.py"),python_version.rsplit(".",1)[0],
                            test_catalog(root,application=True), application=True)
    names = set(report["runtime_source_hashes"])
    for paths in groups.values():
        names.update(paths)
    require_tracked_inputs(root,names)


def _check_methods(report, root, source_hash, python_version, catalog, application=False):
    require(report.get("status") == "passed" and
            report.get("suite_successful") is True and
            report.get("source_tests_and_fixtures_unchanged") is True and
            report.get("source_sha256") == source_hash and
            report.get("test_outcomes_complete_and_unique") is True,
            "Suite receipt is incomplete, stale, unsuccessful or has no supported schema")
    verify_runtime_binding(report, root, require)
    require(report.get("python_version", "").startswith(python_version + "."),
            "Suite interpreter does not match its CI job")
    require(report.get("failure_entries") == report.get("error_entries") == 0 and
            not report.get("skips") and not report.get("expected_failures") and
            not report.get("unexpected_successes") and not report.get("changed_files"),
            "Release suite has failures, skips, expected failures or changed inputs")
    rows = report.get("test_outcomes", [])
    identifiers = [row.get("test_id") for row in rows]
    require(bool(rows) and len(rows) == report.get("test_methods_run") and
            len(set(identifiers)) == len(rows) and
            all(isinstance(name, str) and name for name in identifiers) and
            all(row.get("status") == "passed" for row in rows),
            "Every released test method must have one explicit passing outcome")
    require(set(identifiers) == set(catalog),
            "Release outcomes do not cover the complete current test catalog")
    groups = expected_inputs(root, application=application)
    for name, expected in groups.items():
        require(report.get(name) == expected,
                "Suite receipt does not bind the complete current " + name)
    return groups


def validate_cli(report, directory, root, source_hash, python_version):
    verify_runtime_binding(report, root, require)
    version, scenarios = runtime_metadata(root / "run.py")
    require(report.get("status") == "passed" and report.get("version") == version and
            report.get("source_sha256") == source_hash and report.get("source_unchanged") is True and
            report.get("harness_unchanged") is True and
            report.get("harness_sha256") == digest(root / "tools/validate_cli08.py") and
            report.get("python_version", "").startswith(python_version + "."),
            "CLI receipt does not bind the current successful harness/runtime/interpreter")
    rows = report.get("cases", [])
    names = [row.get("scenario") for row in rows]
    require(len(names) == len(scenarios) and set(names) == set(scenarios),
            "CLI receipt does not cover every scenario exactly once")
    jobs, decisions = set(), set()
    for row in rows:
        expected_exit, expected_disposition = EXPECTED[row["scenario"]]
        argv = row.get("argv", [])
        require(isinstance(argv, list) and argv.count("--simulate") == 1 and
                argv.index("--simulate") + 1 < len(argv) and
                argv[argv.index("--simulate") + 1] == row["scenario"] and
                row.get("status") == "passed" and row.get("expected_exit") == expected_exit and
                row.get("actual_exit") == expected_exit and
                row.get("expected_disposition") == expected_disposition,
                "CLI scenario does not match its code-owned expected result or synthetic arguments")
        buffer = contained(directory, row["buffer"])
        require(buffer.stat().st_size == row["bytes"] and digest(buffer) == row["buffer_sha256"],
                "CLI captured output was changed or omitted: " + row["scenario"])
        text = buffer.read_text(encoding="utf-8")
        require(check_cli_result(row["scenario"], row["actual_exit"], text, version=version),
                "Retained CLI output contradicts the expected outcome: " + row["scenario"])
        if version != "0.8.3":  # Historical receipt fixture predates private job state.
            history = row.get("history")
            require(check_history(row["scenario"], history, text),
                    "Historical evidence contradicts the expected outcome: " + row["scenario"])
            require(history["job_id"] not in jobs and history["decision_id"] not in decisions,
                    "CLI scenarios reused a job or decision")
            jobs.add(history["job_id"])
            decisions.add(history["decision_id"])


def validate_package(report, suite_path, root, source_hash, version, python_version):
    verify_runtime_binding(report, root, require)
    require(report.get("status") == "passed" and report.get("release") == version and
            report.get("runtime_sha256") == source_hash and
            report.get("physical_qualification_performed") is False and
            report.get("python_version", "").startswith(python_version + ".") and
            report.get("suite_receipt", {}).get("sha256") == digest(suite_path) and
            report.get("checksums", "").startswith("verified ") and
            report.get("check_count", 0) == len(report.get("checks", [])) and
            report.get("check_count", 0) > 0,
            "Extracted package verification is missing, stale or not bound to its suite")


def validate_native(report, root, source_hash):
    verify_runtime_binding(report, root, require)
    require(report.get("status") == "passed" and report.get("source_sha256") == source_hash and
            report.get("python_version", "").startswith("3.12.") and
            report.get("source_unchanged") is True and report.get("harness_unchanged") is True and
            report.get("native_executables_unchanged") is True and
            report.get("harness_sha256") == digest(root / "tests/native_08/run_native_file_checks.py") and
            report.get("failure") is None and bool(report.get("checks")) and bool(report.get("commands")),
            "Native regular-file evidence is missing, failed or has changed inputs")
    native_receipt.verify(report, require)


def validate_archive(archive_path, root, version, commit):
    require(git(root, "rev-parse", "HEAD").decode().strip() == commit,
            "The release archive must be rebuilt at its exact validated commit")
    prefix = "DiskTest-" + version + "-python/"
    with zipfile.ZipFile(archive_path) as archive:
        names = archive.namelist()
        require(len(names) == len(set(names)), "Release ZIP contains duplicate members")
        manifest = json.loads(archive.read(prefix + "RELEASE_MANIFEST.json"))
        require(manifest.get("commit") == commit and manifest.get("version") == version and
                manifest.get("runtime_sha256") == digest(root / "run.py") and
                manifest.get("physical_qualification") is False,
                "Release ZIP is not the validated release commit")
        expected_names = {prefix + "RELEASE_MANIFEST.json", prefix + "SHA256SUMS"}
        for row in manifest["files"]:
            name = row["path"]
            path = contained(root, name)
            data = archive.read(prefix + name)
            require(len(data) == row["bytes"] and hashlib.sha256(data).hexdigest() == row["sha256"]
                    and digest(path) == row["sha256"], "Release ZIP/source mismatch: " + name)
            require(prefix + name not in expected_names, "Duplicate manifest payload path: " + name)
            expected_names.add(prefix + name)
        require(set(names) == expected_names, "Release ZIP has missing or unmanifested members")
    with tempfile.TemporaryDirectory(prefix="disktest-release-rebuild-") as directory:
        rebuilt, expected_manifest = build_release(root, Path(directory), version)
        require(expected_manifest["commit"] == commit and expected_manifest["tree"] == manifest["tree"] and
                rebuilt.read_bytes() == archive_path.read_bytes(),
                "Release ZIP differs from the complete deterministic committed payload/checksums")
    return {"file": archive_path.name, "bytes": archive_path.stat().st_size,
            "sha256": digest(archive_path), "commit": commit, "tree": manifest["tree"]}


def validate_rc10_installed_job_journey(journey, runtime_digest, require=require):
    """Independent statement of expected actual installed synthetic outcomes."""
    require(isinstance(journey, dict) and set(journey) == {
                "simulation_only", "optional_destinations_uncreated", "recovered", "interrupted", "declined", "restarted"}
            and journey.get("simulation_only") is True and journey.get("optional_destinations_uncreated") is True,
            "RC10 installed job journey is missing or exceeds its controlled synthetic scope")
    hex64 = lambda value: isinstance(value, str) and re.fullmatch(r"[0-9a-f]{64}", value) is not None
    job_ids, epochs = set(), set()
    for name, scenario, exit_code, disposition, capacity in (
            ("recovered", "read-resume", 0, "pass", 18 * 1024**3 + 512),
            ("interrupted", "cancel", 130, "interrupted", 2 * 1024**3 + 512),
            ("restarted", "cancel", 130, "interrupted", 2 * 1024**3 + 512)):
        row = journey[name]
        require(isinstance(row, dict) and row.get("scenario") == scenario and
                type(row.get("exit")) is int and row["exit"] == exit_code and row.get("disposition") == disposition and
                type(row.get("target_capacity_bytes")) is int and row["target_capacity_bytes"] == capacity and
                row.get("read_intervals") == ([[0, capacity]] if name == "recovered" else []) and
                row.get("runtime_tree_sha256") == runtime_digest and hex64(runtime_digest) and
                row.get("first_stage") == "baseline" and row.get("partial_io_unknown") is (exit_code == 130) and
                row.get("all_commands_settled") is True and row.get("target_accessed_by_inspection") is False and
                row.get("operation_authorization") is False and row.get("accepted_runtime_coverage") is False and
                type(row.get("records_verified")) is int and row["records_verified"] > 0 and
                all(hex64(row.get(key)) for key in ("job_sha256", "transcript_sha256", "private_debug_sha256", "inspection_sha256")),
                "RC10 installed job journey lacks exact runtime, scoped read coverage, disposition or target-free settlement: " + name)
        job_id, epoch = row.get("job_id"), row.get("target_epoch")
        require(isinstance(job_id, str) and re.fullmatch(r"[0-9a-f]{32}", job_id) and job_id not in job_ids and
                isinstance(epoch, str) and re.fullmatch(r"[0-9a-f]{24}", epoch) and epoch not in epochs,
                "RC10 installed job journey reused or lacks a distinct actual job/epoch")
        job_ids.add(job_id); epochs.add(epoch)
    declined = journey["declined"]
    require(isinstance(declined, dict) and type(declined.get("exit")) is int and declined["exit"] == 130 and
            declined.get("settings_adopted") is True and declined.get("fresh_start_approved") is False and
            declined.get("new_job_created") is False and declined.get("old_job_unchanged") is True and
            hex64(declined.get("transcript_sha256")) and hex64(declined.get("private_debug_sha256")),
            "RC10 installed job journey lacks observed declined Start after historical settings review")
    require(all(journey["restarted"].get(key) is True for key in
                ("settings_adopted", "fresh_start_approved", "new_job_created", "old_job_unchanged")),
            "RC10 installed job journey lacks separately approved, non-reusing fresh restart")


def validate_managed_lifecycle(report, root, version, commit, package):
    """Retain and independently bind the required administrator rehearsal."""
    require(isinstance(report, dict) and type(report.get("schema")) is int and report["schema"] == 1 and
            report.get("status") == "passed" and report.get("scope") == "system" and
            type(report.get("effective_uid")) is int and report["effective_uid"] == 0 and report.get("version") == version and
            report.get("commit") == commit and type(report.get("physical_target_operations")) is int and
            report["physical_target_operations"] == 0 and
            report.get("actual_system_default_prefix_touched") is False,
            "Managed lifecycle evidence is missing, failed, stale or outside its disposable scope")
    require(report.get("current_archive_sha256") == package["sha256"] and
            report.get("installer_sha256") == digest(root / "install.py") and
            report.get("harness_sha256") == digest(root / "tools/qualify_managed_lifecycle_rc5.py"),
            "Managed lifecycle evidence does not bind the exact installer, harness and delivered archive")
    archive_source_uid = report.get("archive_source_uid")
    if version == "0.9.0-rc.13":
        require(type(archive_source_uid) is int and archive_source_uid > 0,
                "Managed lifecycle must exercise an ordinary-user-owned archive with the administrator manager")
    checks = report.get("checks")
    require(isinstance(checks, list) and len(checks) >= 52 and
            type(report.get("count")) is int and report["count"] == len(checks) and all(isinstance(x, str) and x for x in checks),
            "Managed lifecycle does not contain its complete required checks")
    transitions = report.get("transitions")
    require(isinstance(transitions, list) and
            [(row.get("action"), row.get("version")) for row in transitions if isinstance(row, dict)] ==
            [("historical-install", "0.9.0-rc.4"), ("upgrade", version),
             ("rollback", "0.9.0-rc.4"), ("selected-downgrade", "0.9.0-rc.4"), ("uninstall", None)] and
            len(transitions) == 5,
            "Managed lifecycle is missing an actual install, upgrade, rollback, downgrade or removal")
    guards = report.get("entry_guards")
    require(isinstance(guards, list) and len(guards) == 4 and
            [row.get("status") for row in guards if isinstance(row, dict)] == [0, 125, 125, 0],
            "Managed lifecycle is missing administrator entry/trust refusal evidence")

    predecessor = workshop_predecessor(version)
    if predecessor:
        previous, pinned = predecessor
        workshop = report.get("workshop_transition")
        require(isinstance(workshop, dict) and workshop.get("from") == previous and workshop.get("to") == version and
                all(workshop.get(field) is True for field in ("doctor_verified", "rollback_verified", "reupgrade_verified",
                    "cleanup_verified", "uninstall_idempotent", "reinstall_verified")) and
                all(isinstance(workshop.get(field), str) and workshop[field] for field in
                    ("upgrade_transaction", "cleanup_transaction", "historical_installer_sha256")),
                "Candidate lacks actual verified previous-version upgrade, doctor, rollback, cleanup or reinstall evidence")
        require(git(root, "rev-parse", "v" + previous + "^{commit}").decode().strip() == pinned and
                hashlib.sha256(git(root, "show", "v" + previous + ":install.py")).hexdigest() == workshop["historical_installer_sha256"],
                "Workshop lifecycle did not use the immutable prior installer")
        if version in PREDECESSOR_RUNTIME:
            require(workshop.get("historical_runtime_tree_sha256") == PREDECESSOR_RUNTIME[version],
                    "Workshop transition did not bind the complete immutable RC%s runtime" % previous.rsplit(".", 1)[-1])
        if version in RC10_LAYOUT:
            maintenance = workshop.get("maintenance")
            required_maintenance = {"explicit_reinstall_verified", "missing_entry_repair_verified",
                                    "owned_reset_verified", "target_free_doctor_verified",
                                    "unrelated_operator_bytes_preserved"}
            require(isinstance(maintenance, dict) and set(maintenance) == required_maintenance and
                    all(maintenance[key] is True for key in required_maintenance),
                    "RC10 lacks actual verified installed maintenance evidence")
            journey = workshop.get("installed_job_journey")
            require(isinstance(journey, dict), "RC10 lacks actual installed job journey evidence")
            validate_rc10_installed_job_journey(journey, runtime_binding(root)["runtime_tree_sha256"])


def assemble(root, evidence_root, versions, archive_path, commit, workflow_url, *, application_matrix=None):
    if (root/"source/disktest/version.py").is_file():
        from source_metadata import runtime_declarations
        if runtime_declarations(root/"run.py")["VERSION"]=="0.9.0-rc.16":
            from qualify_candidate import assemble as current
            require(versions is None,"Current application checks every pinned interpreter")
            return current(root,evidence_root,archive_path,commit,workflow_url,
                           application_matrix or evidence_root/"offline-matrix/matrix.json")
    require(re.fullmatch(r"[0-9a-f]{40}", commit) is not None, "A full release commit is required")
    version, _ = runtime_metadata(root / "run.py")
    required = required_python(version)
    versions = list(required) if versions is None else list(versions)
    require(len(set(versions)) == len(versions) and set(versions) == set(required),
            "Exact reviewed stable interpreter matrix is required")
    source_hash = digest(root / "run.py")
    receipt = {"schema": 3, **runtime_binding(root), "version": version, "commit": commit,
               "runtime_sha256": source_hash, "workflow_url": workflow_url,
               "scope": "Software regressions, simulated hardware and disposable regular files; no physical-drive qualification",
               "physical_qualification_performed": False, "interpreters": {}}
    def assemble_interpreter(python_version):
        directory = evidence_root / ("validation-" + python_version)
        suite_path = directory / ("suite-" + python_version + ".json")
        suite = read_json(suite_path)
        cli_dir = directory / ("cli-" + python_version)
        cli = read_json(cli_dir / "results.json")
        package = read_json(directory / ("package-verification-" + python_version + ".json"))
        validate_suite(suite, root, source_hash, python_version)
        require_interpreter(version, python_version, suite.get("python_version"), require)
        validate_cli(cli, cli_dir, root, source_hash, python_version)
        validate_package(package, suite_path, root, source_hash, version, python_version)
        require_interpreter(version, python_version, cli.get("python_version"), require)
        require_interpreter(version, python_version, package.get("python_version"), require)
        from qualify_software083 import build_report
        qualification = read_json(directory / ("qualification-" + python_version + ".json"))
        rebuilt = build_report(root, suite, digest(suite_path))
        comparable = lambda value: {key: item for key, item in value.items() if key != "generated_at_utc"}
        require(comparable(qualification) == comparable(rebuilt),
                "Qualification mapping receipt does not match independently rebuilt evidence")
        return {"suite": suite, "cli": cli, "package": package, "qualification": qualification}
    for python_version in versions:
        receipt["interpreters"][python_version] = assemble_interpreter(python_version)
    preview = preview_lane(version)
    if preview:
        attempt = read_json(evidence_root / ("validation-" + preview["python"]) / "lane-status.json")
        require_preview_status(version, attempt, commit, require)
        receipt["experimental_preview"] = {"attempt": attempt,
                                           "evidence": assemble_interpreter(preview["python"])}
    native = read_json(evidence_root / "validation-3.12/native/native_regular_file_results.json")
    validate_native(native, root, source_hash)
    receipt["native_regular_files"] = native
    from profile_release083 import verify_report
    performance = read_json(evidence_root / "validation-3.12/performance.json")
    performance_disposition = verify_report(root, performance, require_applied=True)
    require(performance.get("interpreter", {}).get("version", "").startswith("3.12."),
            "Software profile interpreter does not match the required CI job")
    if expanded(version):
        require(performance.get("baseline", {}).get("commit") == baseline_commit(version),
                "RC5 performance evidence must compare the immutable selected baseline source")
    receipt["software_performance"] = performance
    if performance_disposition["status"] in ("accepted_exception", "budget_exceeded"):
        receipt["software_performance_disposition"] = performance_disposition
    if (root / "tools/qualify_linux.py").is_file() and (root / "source/disktest/version.py").is_file():
        from qualify_linux import verify
        matrix = {lane: read_json(evidence_root / "linux-userspace" / (lane + ".json")) for lane in linux_images(version)}
        verify(matrix, receipt)
        receipt["linux_userspace"] = matrix
    receipt["package"] = validate_archive(archive_path, root, version, commit)
    if expanded(version):
        lifecycle = read_json(evidence_root / "validation-3.12/system-install.json")
        validate_managed_lifecycle(lifecycle, root, version, commit, receipt["package"])
        receipt["managed_lifecycle"] = lifecycle
    from validation_lanes import text_transcripts
    if text_transcripts(version):
        from verify_rc7_text import verify_all
        receipt["text_acceptance"] = verify_all(root, evidence_root / "validation-3.12/text-acceptance")
        if version in RC10_LAYOUT:
            require(receipt["text_acceptance"]["route"].get("installable_sha256") == receipt["package"]["sha256"],
                    "Current route captures used a different delivered ZIP")
    return receipt


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path(__file__).resolve().parent.parent)
    parser.add_argument("--evidence-root", required=True, type=Path)
    parser.add_argument("--python", dest="versions", action="append", help="Optional explicit series must match the entire reviewed stable matrix")
    parser.add_argument("--archive", required=True, type=Path)
    parser.add_argument("--commit", required=True)
    parser.add_argument("--workflow-url", required=True)
    parser.add_argument("--application-matrix", type=Path)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    try:
        report = assemble(args.root.resolve(), args.evidence_root.resolve(), args.versions,
                          args.archive.resolve(), args.commit, args.workflow_url,
                          application_matrix=args.application_matrix)
        if args.application_matrix is not None and report["version"]!="0.9.0-rc.16":
            from check_application_matrix import bind_matrix
            manifest = read_json(args.archive.parent/"DELIVERY_MANIFEST.json")
            matrix = read_json(args.application_matrix)
            require(manifest["commit"]==args.commit and manifest["version"]==report["version"],
                    "Application manifest differs from the reviewed release")
            bind_matrix(matrix,manifest,args.root.resolve())
            report["application_matrix"] = matrix
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    except (OSError, ValueError, KeyError, zipfile.BadZipFile) as error:
        print("Validation assembly refused: " + str(error), file=sys.stderr)
        return 1
    print("Validated release evidence: " + str(args.output))
    return 0


if __name__ == "__main__":
    sys.exit(main())
