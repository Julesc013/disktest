#!/usr/bin/env python3
"""Bind every physical checklist item to executed software evidence and limits.

Consumes a fresh run_suite_08.py receipt. It does not run a disk command, alter
the physical qualification template, or promote simulations to hardware passes.
"""
import argparse
import ast
import datetime
import hashlib
import json
import sys
from pathlib import Path

from qualification_catalog import CASES, CHECKS
from build_release import adaptive_input
from source_metadata import runtime_declarations, runtime_binding, verify_runtime_binding


ROOT = Path(__file__).resolve().parents[1]
TEMPLATE = "docs/PHYSICAL_QUALIFICATION_TEMPLATE.json"


class QualificationError(ValueError):
    pass


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def literal_version(root):
    value = runtime_declarations(root / "run.py").get("VERSION")
    if not isinstance(value, str):
        raise QualificationError("Runtime needs one literal VERSION")
    return value


def test_catalog(root, *, application=False):
    """Resolve exact test IDs without importing runtime or executing tests."""
    found = {}
    directory = root / "tests"
    scope = directory / "engine" if application else directory
    for path in sorted(scope.rglob("test*.py")):
        if adaptive_input(path.relative_to(root)):
            continue
        relative = path.relative_to(directory).with_suffix("")
        if not all(part.isidentifier() for part in relative.parts):
            raise QualificationError("Unimportable test module: " + str(relative))
        for parent in path.parents:
            if parent == directory:
                break
            if not (parent / "__init__.py").is_file():
                raise QualificationError("Test package would be missed by discovery: " + str(parent))
        module = ("tests." if application else "") + ".".join(relative.parts)
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in tree.body:
            if not isinstance(node, ast.ClassDef):
                continue
            for method in node.body:
                if isinstance(method, ast.FunctionDef) and method.name.startswith("test_"):
                    test_id = module + "." + node.name + "." + method.name
                    if test_id in found:
                        raise QualificationError("Duplicate test declaration: " + test_id)
                    found[test_id] = str(path.relative_to(root))
    return found


def require(condition, message):
    if not condition:
        raise QualificationError(message)


def verify_hashes(root, hashes, label, allowed_prefix):
    require(isinstance(hashes, dict) and bool(hashes), label + " hashes are missing")
    for name, digest in hashes.items():
        require(isinstance(name, str) and name.startswith(allowed_prefix),
                "Unexpected " + label + " path: " + str(name))
        path = root / name
        require(path.is_file() and root.resolve() in path.resolve().parents,
                "Unsafe or missing " + label + " path: " + name)
        require(isinstance(digest, str) and sha(path) == digest,
                label + " changed since suite execution: " + name)


def build_report(root, receipt, receipt_sha256):
    root = Path(root).resolve()
    require(isinstance(receipt, dict), "Suite receipt must be an object")
    require(receipt.get("status") == "passed" and receipt.get("suite_successful") is True,
            "A successful suite receipt is required")
    require(receipt.get("schema") in (2, 3) and receipt.get("test_outcomes_complete_and_unique") is True,
            "A complete versioned suite receipt is required")
    verify_runtime_binding(receipt, root, require)
    require(receipt.get("source_tests_and_fixtures_unchanged") is True,
            "Suite inputs changed during execution")
    require(receipt.get("source_sha256") == sha(root / "run.py"),
            "Runtime changed since suite execution")
    support = {"install.py": sha(root / "install.py")} if (root / "install.py").is_file() else {}
    require(receipt.get("support_source_hashes", {}) == support,
            "Installer support changed or is not bound to suite execution")
    for field in ("failure_entries", "error_entries"):
        require(type(receipt.get(field)) is int and receipt[field] == 0,
                "Suite has errors or failures: " + field)
    require(not receipt.get("unexpected_successes"), "Unexpected successes require review")
    verify_hashes(root, receipt.get("test_source_hashes"), "test", "tests/")
    verify_hashes(root, receipt.get("tool_source_hashes"), "tool", "tools/")
    for field, directory in (("test_source_hashes", "tests"), ("tool_source_hashes", "tools")):
        current = {str(path.relative_to(root)) for path in (root / directory).rglob("*.py")}
        if directory == "tools":
            current.update(str(path.relative_to(root)) for path in (root / directory).rglob("*.sh"))
        current = {name for name in current if not adaptive_input(name)}
        require(set(receipt[field]) == current,
                "Receipt does not bind the complete current " + directory + " source tree")
    fixtures = receipt.get("fixture_and_config_hashes")
    require(isinstance(fixtures, dict), "Fixture/config hashes are missing")
    fixture_paths = {str(path.relative_to(root)) for path in (root / "tests/fixtures").rglob("*")
                     if path.is_file() and not adaptive_input(path.relative_to(root))
                     and path.suffix != ".py" and "__pycache__" not in path.parts}
    fixture_paths.update(name for name in ("examples/disktest/policy.example.json", "examples/disktest/preferences.example.json")
                         if (root / name).is_file())
    require(set(fixtures) == fixture_paths, "Receipt does not bind the complete fixture/config inputs")
    require(all(sha(root / name) == digest for name, digest in fixtures.items()),
            "Fixtures/config changed since suite execution")
    documents = receipt.get("document_hashes", {})
    require(isinstance(documents, dict), "Document hashes are missing")
    require(documents.get(TEMPLATE) == sha(root / TEMPLATE),
            "Physical template is not bound to this suite receipt")
    tool_hashes = receipt["tool_source_hashes"]
    for name in ("tools/qualification_catalog.py", "tools/qualify_software083.py"):
        require(tool_hashes.get(name) == sha(root / name),
                "Qualification tooling is not bound to this suite receipt: " + name)

    outcomes = receipt.get("test_outcomes")
    require(isinstance(outcomes, list) and outcomes, "Per-test execution outcomes are required")
    statuses = {}
    for row in outcomes:
        require(isinstance(row, dict) and isinstance(row.get("test_id"), str),
                "Invalid per-test outcome")
        test_id = row["test_id"]
        require(test_id not in statuses, "Duplicate per-test outcome: " + test_id)
        require(row.get("status") in ("passed", "failed", "error", "skipped", "expected_failure", "unexpected_success"),
                "Unknown test outcome for " + test_id)
        require(row["status"] not in ("failed", "error", "unexpected_success"),
                "Unsuccessful per-test outcome contradicts suite status: " + test_id)
        statuses[test_id] = row["status"]
    require(type(receipt.get("test_methods_run")) is int and
            receipt["test_methods_run"] == len(statuses),
            "Per-test outcomes do not reconcile with executed method count")
    declared = test_catalog(root)
    require(set(statuses) == set(declared),
            "Suite receipt does not contain the complete current test catalog")
    template = json.loads((root / TEMPLATE).read_text(encoding="utf-8"))
    require(isinstance(template, dict), "Physical qualification template must be an object")
    require(template.get("document_type") == "physical_qualification_template",
            "Expected a physical qualification template")
    require(template.get("qualification_status") == "pending" and
            template.get("release_approved") is False,
            "The unexecuted physical template must retain pending approval")
    physical_cases = template.get("cases")
    require(isinstance(physical_cases, list) and len(physical_cases) == len(CASES),
            "Physical case catalog changed; review its evidence mapping")
    require(all(isinstance(case, dict) and isinstance(case.get("id"), str)
                for case in physical_cases), "Invalid physical case record")
    require({case.get("id") for case in physical_cases} == set(CASES),
            "Physical case IDs differ from the reviewed software map")

    rows = []
    references = set()
    for case in physical_cases:
        case_id = case["id"]
        require(case.get("status") == "not_run", "Template contains a physical result: " + case_id)
        checks = case.get("checks")
        require(isinstance(checks, list) and all(isinstance(item, dict) for item in checks),
                "Invalid physical check record: " + case_id)
        require(isinstance(checks, list) and len(checks) == len(CHECKS) and
                {item.get("id") for item in checks} == set(CHECKS),
                "Physical check IDs differ from the reviewed map: " + case_id)
        for check in checks:
            check_id = check["id"]
            require(check.get("status") == "not_run", "Template contains a physical check result")
            invariant = CHECKS[check_id]
            tests = sorted(set(invariant["tests"]) | set(CASES[case_id]["tests"]))
            for test_id in tests:
                require(test_id in declared, "Mapped test no longer exists: " + test_id)
                require(receipt["test_source_hashes"].get(declared[test_id]) == sha(root / declared[test_id]),
                        "Mapped test file is not receipt-bound: " + declared[test_id])
                require(statuses.get(test_id) == "passed", "Mapped evidence did not pass: " + test_id)
            references.update(tests)
            rows.append({
                "case_id": case_id, "check_id": check_id,
                "physical_requirement": check["description"],
                "software_evidence_status": "verified",
                "software_scope": invariant["software_scope"],
                "shared_invariant_test_ids": list(invariant["tests"]),
                "case_regression_test_ids": list(CASES[case_id]["tests"]),
                "physical_status": "not_run",
                "remaining_physical_observation": invariant["physical_boundary"],
                "case_boundary": CASES[case_id]["boundary"],
            })
    return {
        "schema_version": 2, **runtime_binding(root), "version": literal_version(root),
        "document_type": "software_qualification_traceability",
        "generated_at_utc": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds"),
        "status": "passed", "source_sha256": sha(root / "run.py"),
        "suite_report_sha256": receipt_sha256,
        "python_version": receipt.get("python_version"),
        "scope": "Executed software regressions mapped to a physical checklist; no physical results or company approvals",
        "physical_qualification_status": "pending", "physical_checks_executed": 0,
        "company_acceptance": "pending", "physical_release_approved": False,
        "mapped_cases": len(physical_cases), "mapped_checks": len(rows),
        "unique_executed_test_methods": len(references),
        "input_hashes": {TEMPLATE: sha(root / TEMPLATE),
                         "tools/qualification_catalog.py": sha(root / "tools/qualification_catalog.py"),
                         "tools/qualify_software083.py": sha(root / "tools/qualify_software083.py")},
        "evidence_test_ids": sorted(references), "checks": rows,
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--suite-report", required=True, type=Path)
    parser.add_argument("--output-json", required=True, type=Path)
    args = parser.parse_args(argv)
    try:
        raw = args.suite_report.read_bytes()
        report = build_report(ROOT, json.loads(raw), hashlib.sha256(raw).hexdigest())
    except (OSError, ValueError, KeyError, TypeError, SyntaxError) as exc:
        print("Software qualification rejected: " + str(exc), file=sys.stderr)
        return 1
    args.output_json.parent.mkdir(parents=True, exist_ok=True)
    args.output_json.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print("%d physical checklist items mapped to %d executed software tests; physical checks executed: 0" %
          (report["mapped_checks"], report["unique_executed_test_methods"]))
    print("Report: " + str(args.output_json))
    return 0


if __name__ == "__main__":
    sys.exit(main())
