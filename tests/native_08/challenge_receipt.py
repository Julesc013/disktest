"""Challenge a real 3.12 receipt without touching its files or running its commands."""
import copy
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
import assemble_validation as assembly


def challenges(report):
    for field in ("checks", "commands"):
        for index in range(len(report[field])):
            for change in ("omit", "duplicate"):
                case = copy.deepcopy(report)
                rows = case[field]
                if change == "omit":
                    del rows[index]
                else:
                    rows[index] = rows[index-1]
                yield "%s %s %d" % (change, field, index), case
    for index, row in enumerate(report["commands"]):
        for field, value in (("expected_success", not row["expected_success"]),
                             ("executed_argv", row["executed_argv"] + ["--extra"]),
                             ("returncode", 0 if row["returncode"] else 1)):
            case = copy.deepcopy(report)
            case["commands"][index][field] = value
            yield "alter %s %d" % (field, index), case
        if row["command_builder_argv"][0] == "fio" and "--version" not in row["command_builder_argv"]:
            case = copy.deepcopy(report)
            case["commands"][index].update(stdout="{}", stderr="")
            yield "lose fio observation %d" % index, case
    case = copy.deepcopy(report)
    case["unavailable"] = [] if report["unavailable"] else [{"engine": "io_uring"}]
    yield "contradict async coverage", case


def main(path):
    report = assembly.read_json(path)
    source_hash = assembly.digest(ROOT / "run.py")
    assembly.validate_native(report, ROOT, source_hash)
    escaped = []
    for count, (name, case) in enumerate(challenges(report), 1):
        try:
            assembly.validate_native(case, ROOT, source_hash)
        except assembly.ReceiptError:
            continue
        escaped.append(name)
    print("%d/%d native receipt challenges rejected" % (count-len(escaped), count))
    if escaped:
        raise SystemExit("Incorrectly accepted examples: " + ", ".join(escaped[:8]))


if __name__ == "__main__":
    main(sys.argv[1])
