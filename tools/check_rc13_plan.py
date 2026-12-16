"""Audit the RC13 planning index offline. No test execution or release decision."""
import argparse
import ast
from collections import Counter
import csv
from hashlib import sha256
from pathlib import Path
import re
import sys

from qualify_software083 import test_catalog


ROOT = Path(__file__).resolve().parents[1]
BASE = "44bb5f2d2ba1742fd23b930875481821287b31f1"
BASE_IDS = "35a9715051994d9ad47d8a069e5f6fd204bec10062335ac3a139541c9489ebcf"
BASE_MODULES = "585b8762c29cbd58d051417980af58b3d8b20ff6e58ba8581a8aa302d3a223c7"
LEGACY = {
    "TRACEABILITY.csv": "4bde6d428b6f9fb13cca6c5e6726eae1cbab61d6d30762307aab87232a7c0ae6",
    "ACCEPTANCE.md": "6475bf3709bc5c1499cad3a783a7a39700548915b7866d6b7b3906e3ccdb5625",
}
FIELDS = ["case_id", "unit", "stage", "inherited_families", "scope", "predecessor_example"]


def require(condition, message):
    if not condition:
        raise ValueError(message)


def read(path):
    return path.read_text(encoding="utf-8")


def exact(actual, expected, label):
    diff = Counter(actual)
    diff.subtract(expected)
    require(not any(diff.values()), label + " missing or unexpected IDs " +
            str({key: n for key, n in diff.items() if n}))


def module_hashes(root, catalog):
    return {path: sha256((root / path).read_bytes()).digest() for path in sorted(set(catalog.values()))}


def frozen(catalog, modules):
    ids = "".join(name + "\n" for name in sorted(catalog))
    files = b"".join(path.encode() + b"\0" + modules[path] for path in sorted(modules))
    return sha256(ids.encode()).hexdigest() == BASE_IDS and sha256(files).hexdigest() == BASE_MODULES


def compare_tests(root, baseline):
    current = test_catalog(root)
    modules = module_hashes(root, current)
    if frozen(current, modules):
        return current
    require(baseline is not None, "Test inventory changed. Supply --baseline with a checkout at " + BASE)
    old = test_catalog(baseline)
    previous = module_hashes(baseline, old)
    require(frozen(old, previous), "Wrong predecessor tests for " + BASE)
    missing = sorted(set(old) - set(current))
    require(not missing, "Missing predecessor methods. Review T13-29 before migration " + str(missing))
    changed = sorted(path for path, digest in previous.items() if modules.get(path) != digest)
    print("Added methods", len(current) - len(old), "Changed predecessor modules for review", changed)
    return old


def check(root, baseline=None):
    folder = root / "docs/0.9.0/rc13"
    legacy = folder.parent / "rc12"
    for name, digest in LEGACY.items():
        require(sha256((legacy / name).read_bytes()).hexdigest() == digest,
                "Changed inherited register " + name)
    with (legacy / "TRACEABILITY.csv").open(encoding="utf-8", newline="") as source:
        prior = list(csv.DictReader(source))
    families = {"A12-%02d" % i for i in range(1, 35)}
    require(len(prior) == len({item["source_id"] for item in prior}) == 623, "Inherited source ID loss")
    require({k for item in prior for k in item["acceptance_families"].split()} == families,
            "Inherited family mismatch")
    spec = read(folder / "WORKSHOP-PLAN.md")
    cases = ["T13-%02d" % i for i in range(1, 33)]
    units = ["W13-%02d" % i for i in range(1, 8)]
    exact(re.findall(r"^\| (T13-\d+) \| .+", spec, re.M), cases, "Specification")
    exact(re.findall(r"^\| (W13-\d+) ", spec, re.M), units, "Work units")
    exact(re.findall(r"^- \[[ xX]\] (W13-\d+) ", read(root / "TODO.md"), re.M), units, "Checklist")
    tree = ast.parse(read(root / "source/disktest/operation_catalog.py"))
    operations = [node.args[0].value for node in ast.walk(tree) if isinstance(node, ast.Call)
                  and isinstance(node.func, ast.Name) and node.func.id == "OperationSpec"]
    require(len(set(operations)) == len(operations) == 14, "Review changed operation registry")
    table = spec.split("### Operation contracts\n", 1)[-1].split("\n##", 1)[0]
    exact(re.findall(r"^\| `(\w+)` \| ", table, re.M), operations, "Operation contracts")
    with (folder / "TRACEABILITY.csv").open(encoding="utf-8", newline="") as source:
        reader = csv.DictReader(source, strict=True)
        require(reader.fieldnames == FIELDS, "Unexpected test map fields")
        rows = list(reader)
    exact([r["case_id"] for r in rows], cases, "Test map")
    require({r["unit"] for r in rows} == set(units), "Incomplete or unknown work units")
    covered = set()
    for row in rows:
        require(None not in row and all(row.values()), "Invalid test map row")
        case = row["case_id"]
        require(row["stage"] == ("field" if case == "T13-32" else "engineering"), "Wrong stage " + case)
        references = row["inherited_families"].split()
        require(bool(references) and len(references) == len(set(references)) and
                set(references) <= families, "Invalid family " + case)
        covered.update(references)
        scope = row["scope"].split()
        require(scope in (["delivery"], ["all"]) or (scope and set(scope) <= set(operations)
                and len(scope) == len(set(scope))), "Invalid operation scope " + case)
    exact(covered, families, "Inherited family coverage")
    methods = compare_tests(root, baseline)
    for row in rows:
        require(row["predecessor_example"] in methods, "Missing predecessor example " + row["case_id"])
    print("Index only | 7 units | 32 cases | 14 operations | 34 families | 623 sources |",
          len(methods), "predecessor methods | No execution or acceptance evidence")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--baseline", type=Path, help="Prior checkout when tests change, at " + BASE)
    try:
        check(ROOT, parser.parse_args().baseline)
    except (ValueError, OSError, SyntaxError, csv.Error) as exc:
        sys.exit(str(exc))
