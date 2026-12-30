#!/usr/bin/env python3
"""Frozen presentation regression oracle, independent of the new renderer.

Normal use: python3 tests/independent_golden.py
Regenerate ONLY after an intentional reviewed presentation change:
  python3 tests/independent_golden.py --generate ORIGINAL.py --baseline-config ORIGINAL.conf
Generation is never performed automatically during a test run.
"""
import argparse
import contextlib
import copy
import hashlib
import importlib.machinery
import importlib.util
import io
import json
from pathlib import Path
import sys
import tempfile
import time

ROOT = Path(__file__).resolve().parents[2] / "source/alsblk"
GOLDEN = Path(__file__).resolve().parents[2] / "tests/fixtures/alsblk/independent_golden.json"


def digest(data):
    return hashlib.sha256(data.encode("utf-8") if isinstance(data, str) else data).hexdigest()


def load_module(path, name):
    loader = importlib.machinery.SourceFileLoader(name, str(path))
    spec = importlib.util.spec_from_loader(name, loader)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    loader.exec_module(module)
    return module


def fixtures(default_config):
    def disk(name, **kw):
        return dict(name=name, size="931.5G", type="disk", pttype="gpt", fstype=None,
                    fsver=None, mountpoints=None, model="Example Storage", serial="SAMPLE-012345",
                    tran="sata", rota=True, rm=False, ro=False, **kw)

    basic = [disk("sda", children=[
        dict(name="sda1", size="512M", type="part", fstype="vfat", fsver="FAT32", mountpoints=["/boot/efi"], ro=False),
        dict(name="sda2", size="931G", type="part", fstype="ext4", fsver="1.0", mountpoints=["/"], **{"fsuse%":"25%", "fsavail":"680G"})]),
        disk("nvme0n1", children=[dict(name="nvme0n1p1", size="900G", type="part", fstype="xfs", mountpoints=["/data"])]),
        dict(name="sdb", size="0B", type="disk", rm=True, ro=False, rota=False, tran="usb")]
    mapped = [dict(name="sda", type="disk", size="2T", children=[
        dict(name="sda1", type="part", size="1.8T", children=[
            dict(name="crypt-data", type="crypt", size="1.8T", children=[
                dict(name="vg-data", type="lvm", fstype="ext4", size="1.8T", mountpoints=["/srv/data", "/mnt/bind"])])])]),
        dict(name="loop0", type="loop", size="64M", ro=True, fstype="squashfs", mountpoints=["/snap/example/1"])]
    shared = dict(name="mpatha", type="mpath", size="4T", wwn="0x5000000000000001", children=[
        dict(name="mpatha1", type="part", size="4T", mountpoints=["/shared"])])
    multipath = [dict(name="sdc", type="disk", hctl="1:0:0:0", children=[copy.deepcopy(shared)]),
                 dict(name="sdd", type="disk", hctl="2:0:0:0", children=[copy.deepcopy(shared)])]
    deep = dict(name="level00", type="disk")
    current = deep
    for i in range(1, 17):
        child = dict(name=f"level{i:02d}", type="lvm", size="100G")
        current["children"] = [child]
        current = child
    unicode_nodes = [dict(name="sda", type="disk", model="資料庫 café", label="e\u0301-文書", size="1T", mountpoints=["/資料", "/café"]),
                     dict(name="nvme0n1", type="disk", model="Αλφα", serial="A界B", label="東京", size="2T", children=[dict(name="nvme0n1p1", type="part", mountpoints=["/家"])]),
                     dict(name="sdb", type="disk", label="👩\u200d💻", size="3T")]
    mountpoints = [dict(name="sda", type="disk", label="trailing  ", mountpoints=["/", "/path with spaces", "/line\nbreak", "/tab\tpath", "/trailing  "]),
                   dict(name="sdb", type="disk", mountpoints="/old-scalar\n/second", fstype="ext4")]
    identities = [dict(name="nvme0n1", type="disk", size="14T", wwn="nvme.8086-" + "50484c4e" * 28 + "-0001", serial="SERIAL-" + "X" * 160,
                       model="A model with exceptionally long descriptive text " * 3, uuid="12345678-1234-5678-1234-567812345678")]
    long_names = [dict(name="mapped-" + "X" * 300, type="lvm", size="20T", children=[dict(name="child-" + "Y" * 180, type="part")])]
    scalars = [dict(name="sda", type="disk", size=0, rm=False, ro=False, rota=False, hotplug=0, alignment=0, **{"log-sec":512,"phy-sec":4096}),
               dict(name="sdb", type="disk", size="0B", rm="0", ro="1", rota="0", hotplug="1", **{"log-sec":"512","phy-sec":"512"}),
               dict(name="sdc", type="disk", size=None, rm=None, ro=None, rota=None, hotplug=None)]
    controls = [dict(name="sda", type="disk", label="ESC\x1b[31m DEL\x7f C1\x85", model="line\rreturn", mountpoints=["/\x01control"])]
    whitespace = [dict(name=" leading", type="disk", size="1T", serial="trailing ", label="  double  "),
                  dict(name="trailing ", type="disk", size="2T", mountpoints=[" ", "", None])]
    cases = [("empty", []), ("ordinary_partitions", basic), ("device_mapper_and_loop", mapped),
             ("shared_multipath_relationships", multipath), ("deep_tree", [deep]),
             ("unicode_combining_cjk_and_emoji", unicode_nodes), ("multiple_mountpoints", mountpoints),
             ("long_identifiers", identities), ("required_name_overflow", long_names),
             ("old_and_new_scalar_types", scalars), ("escaped_ascii_controls", controls),
             ("meaningful_spaces", whitespace)]
    result = [dict(name=name, config=default_config, blockdevices=nodes) for name,nodes in cases]
    result.append(dict(name="ascii_branches", config=default_config.replace("TREE unicode", "TREE ascii"), blockdevices=basic))
    result.append(dict(name="padding_and_margin", config=default_config.replace("PADDING 1", "PADDING 3").replace("MARGIN 1", "MARGIN 7"), blockdevices=mapped))
    custom = """MARGIN 0
PADDING 0
NAME 1000 8 28 middle left yes
SIZE 500 7 0 none right no
MODEL 500 0 18 end left no
SERIAL 500 0 18 start right no
TYPE 500 0 0 none left no
WWN 500 0 22 middle left no
MOUNTPOINTS 500 0 24 end left no
"""
    result.append(dict(name="width_caps_alignment_and_equal_priorities", config=custom, blockdevices=identities+mountpoints))
    result.append(dict(name="required_secondary_column", config=custom.replace("TYPE 500 0 0 none left no", "TYPE 500 0 0 none left yes"), blockdevices=basic))
    return result


def prepare(module, case, original=False):
    if original:
        with tempfile.TemporaryDirectory(prefix="lsblk-golden-config-") as directory:
            path = Path(directory) / "config"
            path.write_text(case["config"], encoding="utf-8")
            settings, columns = module.parse_config(path)
    else:
        settings, columns = module.parse_config(case["config"], "<golden>")
    rows = module.flatten_tree(copy.deepcopy(case["blockdevices"]), settings, columns)
    module.measure_columns(columns, rows)
    return settings, columns, rows


def render(module, chosen, rows, padding):
    if hasattr(module, "table_lines"):
        return "".join(line + "\n" for line in module.table_lines(chosen, rows, padding))
    # The archived pre-2.0 source used a printing-only helper.
    stream = io.StringIO()
    with contextlib.redirect_stdout(stream):
        module.output_table(chosen, rows, padding)
    return stream.getvalue()


def layout_signatures(module, case, original=False):
    settings, columns, rows = prepare(module, case, original)
    cache = {}
    for width in range(1, 10001):
        budget = max(1 if original else 0, width-settings.margin)
        chosen, _, _ = module.select_columns(columns, budget, settings.padding)
        key = tuple((c.field, c.width) for c in chosen)
        if key not in cache:
            table = render(module, chosen, rows, settings.padding)
            cache[key] = (digest(table), table)
        yield width, cache[key], [c.field for c in chosen]


def generate(source, config):
    original = load_module(source, "golden_original")
    data = {"format":1,"scope":"complete one-shot stdout table bytes, widths 1..10000; safe display data and existing config knobs",
            "original_source_sha256":digest(source.read_bytes()), "original_config_sha256":digest(config.read_bytes()),
            "python_generated":sys.version, "cases":fixtures(config.read_text(encoding="utf-8"))}
    for case in data["cases"]:
        case["expected_ranges"], case["previews"] = [], {}
        for width, (sha, table), fields in layout_signatures(original, case, True):
            ranges = case["expected_ranges"]
            if ranges and ranges[-1]["sha256"] == sha:
                ranges[-1]["last_width"] = width
            else:
                ranges.append(dict(first_width=width, last_width=width, sha256=sha, fields=fields))
            if width in (40,80,120,160,240):
                case["previews"][str(width)] = table
    GOLDEN.write_text(json.dumps(data, ensure_ascii=False, indent=2)+"\n", encoding="utf-8")
    print(json.dumps({"generated":str(GOLDEN),"cases":len(data["cases"]),"bytes":GOLDEN.stat().st_size,
                      "width_checks":len(data["cases"])*10000,"intervals":sum(len(c["expected_ranges"]) for c in data["cases"])}))


def check(target, result_path, oracle=GOLDEN):
    start = time.perf_counter()
    candidate = load_module(target, "golden_candidate")
    data = json.loads(oracle.read_text(encoding="utf-8"))
    reference_settings, reference_columns = candidate.parse_config(data["cases"][0]["config"], "<original-defaults>")
    field_attributes = ("field", "priority", "minimum", "maximum", "truncation", "alignment", "required", "position")
    settings_attributes = ("margin", "padding", "fallback_width", "tree", "merge")
    def definition(settings, columns):
        return ([getattr(settings, name) for name in settings_attributes],
                [[getattr(column, name) for name in field_attributes] for column in columns])
    original_definition = definition(reference_settings, reference_columns)
    defaults = {}
    for name, text in [("embedded", candidate.DEFAULT_CONFIG_TEXT),
                       ("sample_config", target.with_name("alsblk.example.conf").read_text(encoding="utf-8"))]:
        settings, columns = candidate.parse_config(text, name)
        defaults[name] = definition(settings, columns) == original_definition and (
            settings.header is True and settings.ellipsis == "…" and settings.mount_separator == " | "
            and settings.escape_format_controls is False)
    print(("PASS" if all(defaults.values()) else "FAIL")+": embedded and sample defaults preserve original column definitions and presentation settings")
    results = []
    for case in data["cases"]:
        ranges = iter(case["expected_ranges"])
        expected = next(ranges)
        failures = []
        checked = 0
        for width, (actual, table), fields in layout_signatures(candidate, case):
            while width > expected["last_width"]:
                expected = next(ranges)
            checked += 1
            if actual != expected["sha256"]:
                failures.append({"width":width,"expected_sha256":expected["sha256"],"actual_sha256":actual,
                                 "expected_fields":expected["fields"],"actual_fields":fields,"actual_table":table})
                break
        results.append({"name":case["name"],"widths_checked":checked,"passed":not failures,"failures":failures})
        print(("PASS" if not failures else "FAIL")+": "+case["name"]+f" ({checked} widths)")
    report = {"scope":data["scope"], "target_sha256":digest(target.read_bytes()),
              "golden_sha256":digest(oracle.read_bytes()), "original_source_sha256":data["original_source_sha256"],
              "python":sys.version,"elapsed_seconds":time.perf_counter()-start,
              "defaults_match_original":defaults,
              "cases_passed":sum(r["passed"] for r in results),"cases_total":len(results),
              "width_checks":sum(r["widths_checked"] for r in results),"results":results,
              "limits":"Synthetic fixtures and byte equality, not every possible inventory or terminal's visual Unicode behavior. A supplementary frozen oracle checks unusual Unicode controls; extra table escaping is opt-in and tested separately."}
    result_path.parent.mkdir(parents=True,exist_ok=True)
    result_path.write_text(json.dumps(report,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    print(f"{report['cases_passed']}/{report['cases_total']} fixture configurations passed; {report['width_checks']} widths compared")
    return 0 if all(defaults.values()) and all(r["passed"] for r in results) else 1


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--generate", type=Path)
    parser.add_argument("--baseline-config", type=Path)
    parser.add_argument("--target", type=Path, default=ROOT/"alsblk.py")
    parser.add_argument("--output", type=Path, default=Path("evidence/alsblk/independent_golden_results.json"))
    args = parser.parse_args()
    if args.generate:
        if not args.baseline_config:
            parser.error("--generate needs --baseline-config")
        generate(args.generate,args.baseline_config)
        return 0
    return check(args.target,args.output)


if __name__ == "__main__":
    raise SystemExit(main())
