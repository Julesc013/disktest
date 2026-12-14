"""Disposable authored-package fixtures; no disk device or copied user record."""
from pathlib import Path
import shutil
import subprocess

ROOT = Path(__file__).resolve().parents[1]


def make_package(root):
    root = Path(root)
    package = root / "source/disktest"
    package.mkdir(parents=True)
    entry = ROOT / "run.py"
    shutil.copyfile(entry, root / "run.py")
    for name in ("__init__.py", "bootstrap.py", "provenance.py", "inventory_custody.py"):
        shutil.copyfile(ROOT / "source/disktest" / name, package / name)
    (package / "version.py").write_text('VERSION = "0.9.0-rc.3"\n')
    (package / "engine.py").write_text('''import json, os, sys
from .version import VERSION
SCENARIOS = {"synthetic": "Independent fixture"}
def main(argv=None):
    arguments = list(sys.argv[1:] if argv is None else argv)
    print(json.dumps({"argv": arguments, "version": VERSION,
                      "isolated": bool(sys.flags.isolated),
                      "site_disabled": bool(sys.flags.no_site)}))
    return 17 if "--fail" in arguments else 0
''')
    (root / "tools/build").mkdir(parents=True)
    for name in ("tools/build/disktest_build.py", "pyproject.toml"):
        shutil.copyfile(ROOT / name, root / name)
    (root / "README.md").write_text("# Synthetic DiskTest package fixture\n")
    shutil.copyfile(ROOT / "tools/disktest_launcher.py", root / "tools/disktest_launcher.py")
    return root


def commit_package(root):
    for arguments in (("init", "-q"), ("config", "user.name", "DiskTest fixture"),
                      ("config", "user.email", "fixture@example.invalid"), ("add", "."),
                      ("commit", "-qm", "Synthetic authored package")):
        subprocess.run(["git", "-C", str(root)] + list(arguments), check=True,
                       stdout=subprocess.PIPE, stderr=subprocess.PIPE)
