#!/usr/bin/env python3
"""Check natural wrapping of maintained public Markdown, not archived evidence.

CommonMark soft breaks inside prose are replaced by spaces, while authored
semantic breaks, structure, fenced/indented code and historical receipts stay
untouched. Release bodies start with substantive prose rather than a title.
"""
import argparse
from pathlib import Path
import re

CURRENT = (
    "README.md", "AGENTS.md", "CONTRIBUTING.md", "CHANGELOG.md", "TODO.md",
    "docs/README.md", "docs/ARCHITECTURE.md", "docs/DIAGNOSTICS_AND_LIMITS.md", "docs/INSTALLATION.md",
    "docs/LAUNCHER.md", "docs/PERFORMANCE.md", "docs/PHYSICAL_QUALIFICATION.md",
    "docs/QUALIFICATION_REPORT.md", "docs/QUICKSTART.md", "docs/RECOVERY.md",
    "docs/ROADMAP.md", "docs/RUN_RECOVERY.md", "docs/SETTINGS_AND_POLICY.md",
    "docs/SUPPORT_MATRIX.md", "docs/TERMINAL_GALLERY.md", "docs/WORKSHOP_PROCEDURE.md",
    "docs/0.9.0/QUALIFICATION-STATUS.md", "docs/0.9.0/RECOVERY-CONTRACT.md",
    "docs/0.9.0/STABLE-ACCEPTANCE.md",
)
FENCE = re.compile(r"^ {0,3}(`{3,}|~{3,})")
LIST = re.compile(r"^ {0,3}(?:[-+*]|\d+[.)])\s+")
STRUCTURE = re.compile(r"^\s*(?:#{1,6}(?:\s|$)|[>|<]|\[[^\]]+\]:\s|(?:[-*_]\s*){3,}$|=+$)")


def normalize(text):
    lines, fence, previous_prose = [], None, False
    for line in text.splitlines():
        stripped = line.strip()
        marker = FENCE.match(line)
        if fence:
            lines.append(line)
            if marker and marker[1][0] == fence[0] and len(marker[1]) >= len(fence):
                fence = None
            previous_prose = False
            continue
        if marker:
            fence = marker[1]
            lines.append(line)
            previous_prose = False
            continue
        listed = bool(LIST.match(line))
        structured = (not stripped or bool(STRUCTURE.match(line))
                      or line.startswith(("    ", "\t")) and not listed)
        if (previous_prose and not structured and not listed and lines
                and not lines[-1].endswith(("  ", "\\"))):
            lines[-1] += " " + stripped
        else:
            lines.append(line)
        previous_prose = not structured
    return "\n".join(lines) + ("\n" if text.endswith("\n") else "")


def check(root, version, fix=False):
    current = tuple(CURRENT) + ("docs/RELEASE_" + version + ".md",)
    issues = []
    for item in current:
        path = root / item
        if not path.is_file():
            issues.append(item + ": missing maintained document")
            continue
        text = path.read_text(encoding="utf-8")
        normalized = normalize(text)
        if text != normalized:
            if fix:
                path.write_text(normalized, encoding="utf-8")
            else:
                issues.append(item + ": unnecessary source newlines in prose; keep natural browser wrapping")
        if item.startswith("docs/RELEASE_") and re.match(r"^\s*#{1,6}\s+", normalized):
            issues.append(item + ": release body must start with substantive prose, not a repeated title")
    return issues


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path(__file__).resolve().parents[1])
    parser.add_argument("--version", required=True)
    parser.add_argument("--fix", action="store_true", help="Normalize only maintained documents; review the resulting diff")
    args = parser.parse_args()
    issues = check(args.root, args.version, args.fix)
    if issues:
        print("\n".join(issues))
        raise SystemExit(1)
    print("Maintained public Markdown and release body use natural wrapping.")


if __name__ == "__main__":
    main()
