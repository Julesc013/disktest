#!/usr/bin/env python3
"""Associate inherited RC5 rows with literal retained suite method identities.

This is a reference/evidence association audit, NOT semantic coverage,
physical/operator acceptance, or a release-readiness assertion. A module
reference is weaker than a specific method reference and stays labeled so.
Historical suites bind to their own exact Git commit, never to newer bytes.
"""
import argparse
import collections
import csv
import hashlib
import io
import json
from pathlib import Path, PurePosixPath
import re
import zipfile

from build_release import adaptive_input, git, read_git_blobs, PackageError
from source_metadata import runtime_binding_from_hashes

ROOT = Path(__file__).resolve().parents[1]
REGISTERS = (
    "docs/0.9.0/requirement-status.csv",
    "docs/0.9.0/rc5/traceability.csv",
    "docs/0.9.0/rc5/completion-register.csv",
)
GROUP_COUNTS = {"original": 129, "rc3_finding": 22, "rc3_amendment": 14, "rc4_work": 7}
STATUS = frozenset(("passed", "skipped", "expected_failure", "unexpected_success", "failed", "error"))
HASH_GROUPS = ("runtime_source_hashes", "test_source_hashes", "tool_source_hashes",
               "support_source_hashes", "fixture_and_config_hashes", "document_hashes")
MAX_RECEIPT = 128 * 1024 * 1024


def require(ok, message):
    if not ok:
        raise ValueError(message)


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def decode_json(raw):
    def unique(pairs):
        data = {}
        for key, value in pairs:
            require(key not in data, "Duplicate JSON field: " + key)
            data[key] = value
        return data
    return json.loads(raw.decode("utf-8"), object_pairs_hook=unique)


def load_report(path, validation=False):
    require(path.is_file() and path.stat().st_size <= MAX_RECEIPT, "Receipt missing or too large")
    raw = path.read_bytes()
    require(len(raw) <= MAX_RECEIPT, "Receipt exceeds byte limit")
    if validation and zipfile.is_zipfile(io.BytesIO(raw)):
        with zipfile.ZipFile(io.BytesIO(raw)) as archive:
            entries = [entry for entry in archive.infolist() if entry.filename == "VALIDATION.json"]
            require(len(entries) == 1 and entries[0].file_size <= MAX_RECEIPT,
                    "Validation archive must contain one bounded VALIDATION.json")
            payload = archive.read(entries[0])  # Never extract files
    else:
        payload = raw
    return decode_json(payload), {"input_sha256": digest(raw), "json_sha256": digest(payload)}


def source_commit(root, ref):
    require(isinstance(ref, str) and re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._/-]*", ref),
            "Source reference must be a literal Git ref or commit; no revision expressions")
    commit = git(root, "rev-parse", "--verify", ref + "^{commit}").decode("ascii").strip()
    require(re.fullmatch(r"[0-9a-f]{40}|[0-9a-f]{64}", commit), "Invalid source commit")
    return commit


def path_groups(root, commit):
    """Exact tracked input catalog using the existing suite runner's groups."""
    objects = {}
    for entry in git(root, "ls-tree", "-rz", commit).split(b"\0"):
        if not entry:
            continue
        metadata, raw = entry.split(b"\t", 1)
        path = raw.decode("utf-8")
        mode, kind, object_id = metadata.decode("ascii").split()
        parts = PurePosixPath(path).parts
        if "__pycache__" in parts or path.endswith((".pyc", ".pyo")):
            continue
        group = None
        if path in ("run.py", "disktest.py") or path.startswith(("source/disktest/", "disktest_core/")):
            group = "runtime_source_hashes"
        elif path.startswith("tests/") and path.endswith(".py"):
            group = "test_source_hashes"
        elif path.startswith("tools/") and path.endswith((".py", ".sh")):
            group = "tool_source_hashes"
        elif path == "install.py":
            group = "support_source_hashes"
        elif path.startswith("tests/fixtures/") or path in ("examples/disktest/policy.example.json", "examples/disktest/preferences.example.json"):
            group = "fixture_and_config_hashes"
        elif path == "docs/PHYSICAL_QUALIFICATION_TEMPLATE.json":
            group = "document_hashes"
        if group:
            require(kind == "blob" and mode in ("100644", "100755"),
                    "Unsupported validation input: " + path)
            objects[path] = (group, object_id)
    blobs = read_git_blobs(root, (item[1] for item in objects.values()))
    groups = {group: {} for group in HASH_GROUPS}
    for path, (group, object_id) in sorted(objects.items()):
        groups[group][path] = digest(blobs[object_id])
    return groups


def verify_suite(suite, expected):
    require(suite.get("schema") in (2, 3) and
            suite.get("source_tests_and_fixtures_unchanged") is True and
            suite.get("test_outcomes_complete_and_unique") is True and not suite.get("changed_files"),
            "Incomplete or changed-input suite receipt")
    require(all(suite.get(group) == expected[group] for group in HASH_GROUPS),
            "Suite input hashes do not match the exact source commit")
    runtime = runtime_binding_from_hashes(expected["runtime_source_hashes"])
    require(all(suite.get(k) == v for k, v in runtime.items()) and
            suite.get("source_sha256") == expected["runtime_source_hashes"].get("run.py", expected["runtime_source_hashes"].get("disktest.py")),
            "Suite runtime identity differs from exact source")
    rows = suite.get("test_outcomes")
    require(isinstance(rows, list) and bool(rows) and len(rows) == suite.get("test_methods_run"),
            "Suite method count differs from retained outcomes")
    methods = {}
    for row in rows:
        identifier = row.get("test_id")
        outcome = row.get("status")
        require(isinstance(identifier, str) and re.fullmatch(r"[A-Za-z0-9_.]+", identifier) and
                identifier not in methods and outcome in STATUS,
                "Missing, duplicated or invalid terminal method outcome")
        methods[identifier] = outcome
    successful = not bool(set(methods.values()).intersection(("failed", "error", "unexpected_success")))
    require(suite.get("suite_successful") is successful and
            suite.get("status") == ("passed" if successful else "failed"),
            "Suite aggregate status contradicts terminal method outcomes")
    return methods


def inventory_catalog(expected, lane_methods):
    """Map actual unittest module prefixes to unambiguous source file paths."""
    sources = expected["test_source_hashes"]
    modules = {}
    for path in sources:
        prefix = path[len("tests/"): -3].replace("/", ".")
        require(prefix not in modules, "Ambiguous test module source: " + path)
        modules[prefix] = path
    catalog = {path: {"sha256": value, "methods": {}} for path, value in sources.items()}
    for lane, methods in lane_methods.items():
        for identifier, outcome in methods.items():
            parts = identifier.rsplit(".", 2)
            require(len(parts) == 3 and parts[0] in modules,
                    "Method receipt has no exact source module: " + identifier)
            path = modules[parts[0]]
            catalog[path]["methods"].setdefault(identifier, {})[lane] = outcome
    return catalog


def classify_reference(reference, catalog):
    if reference.startswith("companions/tests/") or adaptive_input(reference):
        return {"kind": "independent_companion", "scope": "Not executed by DiskTest suite receipt"}
    if reference.startswith("tests/"):
        path, separator, name = reference.partition(":")
        entry = catalog.get(path)
        if not entry:
            return {"kind": "test_not_in_source_receipt", "path": path}
        methods = entry["methods"]
        if separator:
            identifier = path[len("tests/"): -3].replace("/", ".") + "." + name
            if identifier in methods:
                return {"kind": "explicit_method", "path": path, "test_id": identifier,
                        "outcomes": methods[identifier]}
            return {"kind": "explicit_method_not_in_receipt", "path": path, "test_id": identifier}
        if methods:
            return {"kind": "module_association", "path": path, "observed_method_count": len(methods),
                    "scope": "Module referenced; its methods were not individually claimed for this requirement"}
        return {"kind": "test_support_or_unexecuted", "path": path}
    if reference.startswith(("source/disktest/", "disktest_core/", "install.py")):
        return {"kind": "implementation_reference"}
    if reference.startswith("tools/"):
        return {"kind": "tool_or_harness_reference", "scope": "Not a unit-test outcome"}
    if "PHYSICAL_QUALIFICATION" in reference or "STABLE-ACCEPTANCE" in reference:
        return {"kind": "external_acceptance_reference", "scope": "Not satisfied by this suite"}
    if reference.startswith(("https://", "http://")):
        return {"kind": "external_reference", "scope": "Not fetched or attested"}
    if reference.endswith((".md", ".json", ".csv", ".json.gz", ".zip")):
        return {"kind": "document_or_receipt_reference", "scope": "Not interpreted as a unit-test result"}
    return {"kind": "unmapped_reference"}


def split_refs(value):
    return [item.strip() for item in value.split(";") if item.strip()]


def indexed(rows, key):
    by_key = {row[key]: row for row in rows}
    require(len(rows) == len(by_key) and "" not in by_key, "Missing or duplicate register ID: " + key)
    return by_key


def associations(originals, trace, completion, catalog):
    original = indexed(originals, "id")
    work = indexed(completion, "id")
    require(len(original) == 129 and len(work) == 86, "Inherited or completion register size changed")
    require(collections.Counter(row["source_register"] for row in trace) == GROUP_COUNTS and
            len({(row["source_register"], row["prior_id"]) for row in trace}) == len(trace),
            "Missing, duplicated or unexpected inherited traceability rows")
    require({row["prior_id"] for row in trace if row["source_register"] == "original"} == set(original),
            "Traceability does not exactly cover original requirements")
    output = []
    for row in trace:
        provenance = collections.defaultdict(set)
        def refs(text, owner):
            for ref in split_refs(text):
                provenance[ref].add(owner)
        prior = original.get(row["prior_id"]) if row["source_register"] == "original" else None
        if prior:
            require(prior["requirement"] == row["prior_requirement_or_finding"],
                    "Original requirement text differs from traceability: " + row["prior_id"])
            refs(prior["software_test_refs"], "original:software_test_refs")
        refs(row["current_evidence"], "traceability:current_evidence")
        work_ids = split_refs(row["rc5_work_items"])
        require(bool(work_ids) and all(key in work for key in work_ids),
                "Traceability row has unknown or missing work item: " + row["prior_id"])
        for key in work_ids:
            refs(work[key]["evidence"], "completion:" + key)
        mapped = []
        for reference, origins in sorted(provenance.items()):
            mapped.append({"reference": reference, "origins": sorted(origins),
                           **classify_reference(reference, catalog)})
        kinds = {item["kind"] for item in mapped}
        output.append({"source_register": row["source_register"], "prior_id": row["prior_id"],
                       "requirement": row["prior_requirement_or_finding"],
                       "source_disposition": row["rc5_disposition"],
                       "source_work_items": work_ids, "references": mapped,
                       "explicit_method_association": "explicit_method" in kinds,
                       "module_association": "module_association" in kinds,
                       "independent_companion_reference": "independent_companion" in kinds,
                       "external_or_deferred": row["rc5_disposition"] in ("external_open", "deferred_boundary")
                           or "external_acceptance_reference" in kinds,
                       "no_suite_association": not bool(kinds.intersection(("explicit_method", "module_association"))),
                       "semantic_requirement_acceptance_attested": False})
    return output


def build_association(root, suites, commit, receipt_binding):
    expected = path_groups(root, commit)
    lane_methods = {label: verify_suite(suite, expected) for label, suite in sorted(suites.items())}
    require(bool(lane_methods), "At least one suite is required")
    catalog = inventory_catalog(expected, lane_methods)
    harness_paths = [Path(__file__), Path(__file__).with_name("build_release.py"),
                     Path(__file__).with_name("source_metadata.py")]
    harness_hashes = {path.name: digest(path.read_bytes()) for path in harness_paths}
    inputs = {path: (root / path).read_bytes() for path in REGISTERS}
    rows = [list(csv.DictReader(io.StringIO(raw.decode("utf-8")))) for raw in inputs.values()]
    mapped = associations(*rows, catalog)
    summary = collections.Counter(item["kind"] for row in mapped for item in row["references"])
    flags = ("explicit_method_association", "module_association", "independent_companion_reference",
             "external_or_deferred", "no_suite_association")
    require(all((root / path).read_bytes() == raw for path, raw in inputs.items()) and
            all(digest(path.read_bytes()) == harness_hashes[path.name] for path in harness_paths),
            "Mapping registers or harness changed while associating")
    return {"schema": 1, "scope": __doc__.strip(), "source_commit": commit,
            "runtime_tree_sha256": runtime_binding_from_hashes(expected["runtime_source_hashes"])["runtime_tree_sha256"],
            "receipt_input": receipt_binding, "mapping_input_sha256": {path: digest(raw) for path, raw in inputs.items()},
            "mapping_harness_sha256": harness_hashes,
            "all_lane_method_catalogs_identical": len({frozenset(methods) for methods in lane_methods.values()}) == 1,
            "suite_lanes": {label: {"python_version": suites[label].get("python_version"),
                 "method_counts_by_outcome": dict(collections.Counter(methods.values())),
                 "method_count": len(methods)} for label, methods in lane_methods.items()},
            "summary": {"inherited_rows": len(mapped), "reference_counts_by_kind": dict(summary),
                        "row_flags_nonexclusive": {flag: sum(bool(row[flag]) for row in mapped) for flag in flags}},
            "suite_test_catalog": catalog, "rows": mapped,
            "semantic_requirement_acceptance_attested": False, "physical_qualification_performed": False,
            "release_readiness_attested": False}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--validation", type=Path, help="Source-bound VALIDATION.json or its retained ZIP")
    source.add_argument("--suite-report", type=Path, help="A retained run_suite_08.py report")
    parser.add_argument("--source-ref", help="Exact receipt source Git ref, required with standalone suite")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    try:
        report, binding = load_report(args.validation or args.suite_report, bool(args.validation))
        if args.validation:
            require(report.get("schema") == 3 and isinstance(report.get("interpreters"), dict),
                    "Unsupported aggregate validation receipt")
            commit = source_commit(ROOT, args.source_ref or report.get("commit"))
            require(commit == report.get("commit"), "Aggregate receipt commit differs")
            suites = {label: lane["suite"] for label, lane in report["interpreters"].items()}
            preview = report.get("experimental_preview", {}).get("evidence")
            if preview:
                suites["preview"] = preview["suite"]
            require(all(s.get("runtime_tree_sha256") == report.get("runtime_tree_sha256")
                        for s in suites.values()), "Aggregate suite source disagreement")
        else:
            require(args.source_ref, "Standalone suite requires an exact --source-ref")
            commit = source_commit(ROOT, args.source_ref)
            suites = {"standalone": report}
        result = build_association(ROOT, suites, commit, binding)
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(json.dumps(result, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    except (OSError, ValueError, KeyError, TypeError, PackageError, zipfile.BadZipFile) as exc:
        parser.exit(2, "Association rejected: " + str(exc) + "\n")
    print(json.dumps(result["summary"], sort_keys=True))


if __name__ == "__main__":
    main()
