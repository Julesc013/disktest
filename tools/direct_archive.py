"""Build one application as a portable PYZ, runnable setup ZIP and standalone source ZIP."""
import argparse
import json
from pathlib import Path
import sys

BASE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BASE / "source"))
from disktest.setup.payload import FILES, pack, resolve_source


TEST_FILES = """
README.md __init__.py bench.py fixtures/assessment.json
fixtures/gpt_probe.py fixtures/intake.json fixtures/menu.json fixtures/order_cost.py
fixtures/packed_suite.py fixtures/parallel_probe.py guest/Dockerfile guest/boot.sh
guest/exercise.py guest/init.sh guest/pack.sh guest/trace_guard.py
test_activation.py test_assessment.py test_command.py test_device.py
test_filesystem.py test_fixtures.py test_health.py test_inline.py test_journey.py
test_media.py test_order_index.py test_output.py test_package.py
test_picker.py test_policy.py test_population.py test_procedure.py
test_receipt.py test_revalidation.py test_scaffold.py test_setup.py
test_start.py test_topology.py test_workshop_health.py test_workshop_journey.py
""".split()


def source_files():
    names = ["run.py", "README.md", "docs/INSTALLATION.md", "tools/direct_archive.py",
             "tools/setup_entry.py", "tools/order_index.py", "tests/__init__.py"]
    names.extend("source/" + name for name in FILES)
    # Local logs, untracked cases and the GitHub publication tests are never distributed.
    names.extend("tests/engine/" + name for name in TEST_FILES)
    for name in names:
        path = BASE / name
        if path.resolve() != path or not path.is_file():
            raise ValueError(f"Expected an ordinary source file — {name}")
        yield name, path.read_bytes()


def build(out):
    application = resolve_source(BASE)
    files = dict(source_files())
    stem = "DiskTest-" + application.info["version"]
    setup = {"__main__.py": files["tools/setup_entry.py"], "disktest.pyz": application.data,
             "manifest.json": json.dumps(application.info, sort_keys=True).encode(),
             "INSTALLATION.md": files["docs/INSTALLATION.md"]}
    out.mkdir(exist_ok=True, parents=True)
    for suffix, data in ((".pyz", application.data), ("-setup.zip", pack(setup)),
                         ("-source.zip", pack(files))):
        path = out / (stem + suffix)
        with path.open("xb") as stream:
            stream.write(data)
        if suffix == ".pyz":
            path.chmod(0o755)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("out", type=Path)
    build(parser.parse_args().out)
