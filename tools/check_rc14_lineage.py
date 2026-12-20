"""Join historical source IDs to replacement expectations. No gate credit."""
import argparse
import csv
from hashlib import sha256
from pathlib import Path
import re
import sys


ROOT = Path(__file__).resolve().parents[1]
PINS = {"rc12": "4bde6d428b6f9fb13cca6c5e6726eae1cbab61d6d30762307aab87232a7c0ae6",
        "rc13": "a8b2979651b8abe89f7275ece921468a29360dde385be0d222e1ce7880dac2e2"}


def require(ok, message):
    if not ok:
        raise ValueError(message)


def inputs(root):
    base = root / "docs/0.9.0"
    result = []
    for name in ("rc12", "rc13", "rc14"):
        file = base / name / "TRACEABILITY.csv"
        if name in PINS:
            require(sha256(file.read_bytes()).hexdigest() == PINS[name], "modified register " + name)
        with file.open(encoding="utf-8", newline="") as stream:
            result.append(list(csv.DictReader(stream, strict=True)))
    text = (base / "rc14/ACCEPTANCE.md").read_text(encoding="utf-8").split("| ID |", 1)[1]
    require(sorted(re.findall(r"^\| (A\d\d) \|", text, re.M)) == sorted(ids("A", 32)), "case definitions")
    return result


def ids(prefix, count):
    return {prefix + "%02d" % i for i in range(1, count+1)}


def link(sources, prior, current):
    families, previous, cases = ids("A12-", 34), ids("T13-", 32), ids("A", 32)
    require(len(sources) == len({r["source_id"] for r in sources}) == 623, "source IDs")
    require(len(prior) == 32 and {r["case_id"] for r in prior} == previous, "RC13 cases")
    lookup = {row["source"]: row for row in current}
    require(len(current) == 66 and set(lookup) == families | previous, "missing or duplicate decision")
    for source, row in lookup.items():
        require(set(row) == {"source", "decision", "cases", "expectation", "opposite"}
                and all(v and v.strip() for v in row.values()), "invalid row " + source)
        require(row["decision"] in ("retain", "correct", "retire"), "unexpected disposition")
        refs = row["cases"].split()
        require(len(refs) == len(set(refs)) and set(refs) <= cases, "case references")
        field = source in ("A12-32", "T13-32")
        require((refs == ["A32"]) if field else "A32" not in refs, "physical scope")
    by_family = {family: [] for family in families}
    for case in prior:
        refs = case["inherited_families"].split()
        require(refs and set(refs) <= families and len(refs) == len(set(refs)), "inherited references")
        for family in refs:
            by_family[family].append(case["case_id"])
    require(all(by_family.values()), "unmapped family")
    require({f for row in sources for f in row["acceptance_families"].split()} == families, "source families")
    for row in sources:
        refs = row["acceptance_families"].split()
        require(refs and len(refs) == len(set(refs)), "missing or duplicate source family")
        for family in refs:
            for case in by_family[family]:
                # Join only a common obligation. Never infer a new requirement
                # from every other family that happens to share this old case.
                common = set(lookup[family]["cases"].split()) & set(lookup[case]["cases"].split())
                # The physical sequence inherits the contention and timing
                # families exclusively as requirements for the field trial.
                if case == "T13-32" and family in ("A12-26", "A12-31"):
                    common = {"A32"}
                require(common, "unmapped edge %s to %s" % (family, case))
                for replacement in sorted(common):
                    yield row["source_id"], family, case, replacement


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--csv", action="store_true", help="write the expanded source paths to stdout")
    args = parser.parse_args()
    source, prior, current = inputs(ROOT)
    rows = list(link(source, prior, current))
    for i, count in enumerate((623, 34, 32, 32)):
        require(len({r[i] for r in rows}) == count, "incomplete path column %d" % i)
    if args.csv:
        writer = csv.writer(sys.stdout, lineterminator="\n")
        writer.writerow(("source_id", "family", "witness", "case"))
        writer.writerows(rows)
    else:
        print("623 sources, 34 families, 32 historical cases, 32 current cases, %d paths. No acceptance credit." % len(rows))


if __name__ == "__main__":
    main()
