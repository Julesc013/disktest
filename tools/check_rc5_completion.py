#!/usr/bin/env python3
"""Check current RC5 planning integrity; never attest release or hardware readiness."""
import argparse
import collections
import csv
import hashlib
import json
import os
from pathlib import Path
import re
import zipfile


ROOT = Path(__file__).resolve().parents[1]
DOSSIER = Path("docs/0.9.0/rc5")
DOCUMENTS = (
    "AGENTS.md", "CHANGELOG.md", "CONTRIBUTING.md", "README.md", "TODO.md",
    "docs/WORK_0.9.0.md", "docs/INSTALLATION.md", "docs/QUICKSTART.md",
    "docs/ARCHITECTURE.md", "docs/PHYSICAL_QUALIFICATION.md",
    "docs/SUPPORT_MATRIX.md", "docs/SETTINGS_AND_POLICY.md",
    "docs/WORKSHOP_PROCEDURE.md", "docs/REQUIREMENTS_CROSSWALK.md",
    "docs/RELEASE_0.9.0-rc.5.md", "docs/0.9.0/QUALIFICATION-STATUS.md",
    "docs/0.9.0/STABLE-ACCEPTANCE.md", "docs/0.9.0/rc5/COMPLETION-PLAN.md",
    "docs/0.9.0/rc5/TEST-PLAN.md", "docs/0.9.0/rc5/IMPLEMENTATION-HANDOFF.md",
    "docs/0.9.0/rc5/ADAPTIVE-PROCEDURE-DECISIONS.md",
    "docs/0.9.0/rc5/SCREEN-COVERAGE-STATUS.md", "docs/TERMINAL_GALLERY.md",
    "docs/0.9.0/rc5/IMPLEMENTATION-STATUS.md", "docs/0.9.0/rc5/POLICY-RECONCILIATION.md",
    "docs/0.9.0/rc5/README.md", "docs/0.9.0/rc5/PLAN.md",
    "docs/0.9.0/rc5/FIXTURE-MATRIX.md",
    "docs/0.9.0/rc5/DELIVERY-AND-COMPATIBILITY.md",
    "docs/0.9.0/rc5/receipts/qualification-8f0cf6d/README.md",
)


def require(condition, message):
    if not condition:
        raise ValueError(message)


def evidence_path(root, name):
    """Resolve the original reference or its unique current source owner."""
    require(not Path(name).is_absolute(), "Non-relative completion evidence path: " + name)
    candidates = tuple(Path(os.path.abspath(base / name)) for base in (root / DOSSIER, root))
    if name.startswith("disktest_core/"):
        require(re.fullmatch(r"disktest_core/[a-zA-Z_][a-zA-Z_0-9]*\.py", name),
                "Invalid historical source module: " + name)
        candidates = (root / name, root / "source/disktest" / Path(name).name)
    matches = [path for path in candidates if root in path.parents and path.resolve() == path
               and path.is_file()]
    require(len(matches) == 1, "Unresolved or ambiguous completion evidence path: " + name)
    return matches[0]


def source_relocations(root, rows):
    relocated = {}
    for row in rows:
        for name in (row["acceptance_source"] + ";" + row["evidence"]).split(";"):
            selected = evidence_path(root, name).relative_to(root).as_posix()
            if name.startswith("disktest_core/") and name != selected:
                relocated[name] = selected
    return relocated


def validate(root):
    root = root.resolve()
    dossier = root / DOSSIER
    require((dossier / "receipts/qualification-8f0cf6d/candidate-validation.zip").is_file(),
            "Full Git checkout required for retained verification archives. "
            "The installable ZIP omits historical bundles.")
    inputs = {}

    def read(path):
        path = path.resolve()
        require(root in path.parents and path.is_file(), "Missing/outside input: " + str(path))
        raw = path.read_bytes()
        inputs[path.relative_to(root).as_posix()] = hashlib.sha256(raw).hexdigest()
        return raw

    def rows(name):
        return list(csv.DictReader(read(dossier / name).decode("utf-8").splitlines()))

    work, fio, current = rows("work-items.csv"), rows("fio-capabilities.csv"), rows("completion-register.csv")
    work_ids = {"R5-%03d" % n for n in range(1, 52)}
    fio_ids = {"R5-FIO-%02d" % n for n in range(1, 25)}
    fix_ids = {"R5-FIX-%02d" % n for n in range(1, 12)}
    for values, expected, label in ((work, work_ids, "work"), (fio, fio_ids, "FIO"),
                                    (current, work_ids | fio_ids | fix_ids, "completion")):
        ids = [row["id"] for row in values]
        require(len(ids) == len(set(ids)) and set(ids) == expected,
                "Missing, duplicate or unexpected " + label + " IDs")
    fixture_text = read(dossier / "FIXTURE-MATRIX.md").decode("utf-8")
    actual_fix = re.findall(r"^\| (R5-FIX-\d{2}) \|", fixture_text, re.M)
    require(len(actual_fix) == 11 and set(actual_fix) == fix_ids, "Fixture acceptance IDs differ")
    originals = {row["id"]: row for row in work + fio}
    for row in current:
        require(all(row.get(key, "").strip() for key in
                    ("id", "milestone", "release_boundary", "status", "owner", "remaining", "acceptance_source", "evidence")),
                "Incomplete completion row: " + row.get("id", "?"))
        require(row["milestone"] in {"M%d" % n for n in range(9)}, "Unknown milestone")
        require(row["release_boundary"] in ("rc5", "stable", "rc5+stable", "conditional", "postpublication"),
                "Unknown release boundary")
        if row["id"] in originals:
            require(row["status"] == originals[row["id"]]["status"], "Status diverges from originating register")
    relocated = source_relocations(root, current)
    screens, inherited = rows("screens.csv"), rows("traceability.csv")
    screen_ids = [row["screen_id"] for row in screens]
    require(len(screen_ids) == 82 and set(screen_ids) == {"S%02d" % n for n in range(1, 83)},
            "Screen register IDs differ")
    require(len(inherited) == len({(row["source_register"], row["prior_id"]) for row in inherited}) == 172,
            "Inherited traceability has missing or duplicate rows")
    inherited_counts = collections.Counter(row["source_register"] for row in inherited)
    require(inherited_counts == {"original": 129, "rc3_finding": 22, "rc3_amendment": 14, "rc4_work": 7},
            "Inherited traceability categories differ")
    template = json.loads(read(root / "docs/PHYSICAL_QUALIFICATION_TEMPLATE.json"))
    cases = template["cases"]
    checks = [check for case in cases for check in case["checks"]]
    require(len(cases) == 19 and len(checks) == 190, "Physical template catalog differs")
    require(all(case["status"] == "not_run" for case in cases) and
            all(check["status"] == "not_run" for check in checks) and template["release_approved"] is False,
            "Blank physical template must not assert actual qualification")
    links = 0
    for name in DOCUMENTS:
        path = root / name
        text = read(path).decode("utf-8")
        require(not any(line.rstrip() != line for line in text.splitlines()), "Trailing whitespace: " + name)
        for target in re.findall(r"\]\(([^\s)]+)(?:\s+[^)]*)?\)", text):
            if "://" in target or target.startswith(("#", "mailto:")):
                continue
            destination = (path.parent / target.split("#", 1)[0]).resolve()
            require((root == destination or root in destination.parents) and destination.exists(),
                    "Missing/outside local link in %s: %s" % (name, target))
            links += 1
    for directory in ("qualification-8f0cf6d", "qualification-692e634"):
        bundle = dossier / "receipts" / directory
        index = json.loads(read(bundle / "INDEX.json"))
        for item in index["files"]:
            raw = read(bundle / item["path"])
            require(len(raw) == item["bytes"] and hashlib.sha256(raw).hexdigest() == item["sha256"],
                    "Retained evidence changed: " + item["path"])
        summary = json.loads(read(bundle / "hosted-summary.json"))
        with zipfile.ZipFile(bundle / "candidate-validation.zip") as archive:
            names = [name for name in archive.namelist() if name.endswith("VALIDATION.json")]
            require(len(names) == 1, "Ambiguous hosted validation artifact")
            validation = archive.read(names[0])
            require(hashlib.sha256(validation).hexdigest() == summary["validation_sha256"],
                    "Inner hosted validation identity changed")
            record = json.loads(validation)
            require(record["commit"] == index["baseline_commit"] and
                    record["runtime_tree_sha256"] == index["runtime_tree_sha256"],
                    "Historical hosted validation identity changed")
    return {"schema": 1, "status": "passed", "scope": "Planning consistency and retained evidence integrity only",
            "harness_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
            "source_relocations": relocated,
            "counts": {"work": 51, "fio": 24, "fixture_acceptance": 11, "completion": 86,
                       "screens": 82, "inherited": 172, "physical_cases": 19, "physical_checks": 190,
                       "checked_local_links": links, "documents": len(DOCUMENTS)},
            "input_sha256": inputs, "physical_tests_performed": 0,
            "release_readiness_attested": False,
            "limitations": ["Does not prove semantic correctness or completion of accepted requirements.",
                            "Does not execute software, screenshots, physical operations or operator trials.",
                            "Website links and Markdown anchor fragments are not fetched or validated."]}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=ROOT)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args(argv)
    try:
        report = validate(args.root)
    except ValueError as exc:
        parser.error(str(exc))
    if args.output:
        args.output.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps({key: value for key, value in report.items() if key != "input_sha256"}, indent=2))


if __name__ == "__main__":
    main()
