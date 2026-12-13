#!/usr/bin/env python3
"""Supplementary original-output oracle for unusual Unicode metadata.

Run: python3 tests/independent_unicode.py
Generate explicitly from the original only:
  python3 tests/independent_unicode.py --generate ORIGINAL.py --baseline-config ORIGINAL.conf

This fixture is separate from the established 16-case frozen oracle. It checks
unchanged defaults; optional format-control escaping is tested by the process suite.
"""
import argparse
import json
from pathlib import Path
import sys

import independent_golden as golden

ORACLE = Path(__file__).resolve().parents[2] / "tests/fixtures/alsblk/independent_unicode.json"


def generate(source, config):
    original = golden.load_module(source, "unicode_original")
    defaults = config.read_text(encoding="utf-8")
    directional = "A\u061cB\u200eC\u200fD\u202aE\u202bF\u202cG\u202dH\u202eI\u2066J\u2067K\u2068L\u2069M"
    nodes = [
        {"name": "sda\u202e", "type": "disk", "size": "1T", "model": directional,
         "label": "before\u2028middle\u2029after", "serial": "S\u202eR\u202c",
         "mountpoints": ["/a\u2028b", "/c\u2029d", "/left\u200eright"],
         "children": [{"name": "sda1\u2066x\u2069", "type": "part", "size": "1T",
                       "label": "L\u202dR\u202c", "mountpoints": ["/child\u2028mount"]}]},
        {"name": "sdb\u2028q\u2029r", "type": "disk", "size": "2T", "model": "X\u2028Y\u2029Z",
         "serial": directional, "mountpoints": "/legacy\u2028scalar\u2029value"},
    ]
    cases = [
        {"name": "default_format_controls", "config": defaults, "blockdevices": nodes},
        {"name": "format_controls_with_existing_truncation", "blockdevices": nodes,
         "config": "MARGIN 0\nPADDING 2\nNAME 1000 0 10 middle left yes\n"
                   "MODEL 800 0 8 end left no\nSERIAL 700 0 8 start right no\n"
                   "MOUNTPOINTS 600 0 16 middle left no\n"},
    ]
    data = {"format": 1, "scope": "supplementary complete table bytes for original bidi and U+2028/U+2029 behavior, widths 1..10000",
            "original_source_sha256": golden.digest(source.read_bytes()),
            "original_config_sha256": golden.digest(config.read_bytes()),
            "python_generated": sys.version, "cases": cases}
    for case in cases:
        case["expected_ranges"], case["previews"] = [], {}
        for width, (sha, table), fields in golden.layout_signatures(original, case, True):
            ranges = case["expected_ranges"]
            if ranges and ranges[-1]["sha256"] == sha:
                ranges[-1]["last_width"] = width
            else:
                ranges.append(dict(first_width=width, last_width=width, sha256=sha, fields=fields))
            if width in (40, 80, 120, 160, 240):
                case["previews"][str(width)] = table
    ORACLE.write_text(json.dumps(data, ensure_ascii=True, indent=2) + "\n", encoding="utf-8")
    print("Generated supplementary original oracle:", ORACLE)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--generate", type=Path)
    parser.add_argument("--baseline-config", type=Path)
    parser.add_argument("--target", type=Path, default=golden.ROOT / "lsblk-auto.py")
    parser.add_argument("--output", type=Path, default=Path("evidence/alsblk/independent_unicode_results.json"))
    args = parser.parse_args()
    if args.generate:
        if not args.baseline_config:
            parser.error("--generate needs --baseline-config")
        generate(args.generate, args.baseline_config)
        return 0
    return golden.check(args.target, args.output, oracle=ORACLE)


if __name__ == "__main__":
    raise SystemExit(main())
