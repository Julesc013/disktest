"""Build one application as a portable PYZ, runnable setup ZIP and standalone source ZIP."""
import argparse
import json
from pathlib import Path
import sys

BASE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BASE / "source"))
from disktest_setup.payload import FILES, pack, resolve_source


def source_files():
    names = ["run.py", "README.md", "docs/INSTALLATION.md", "tools/direct_archive.py",
             "tools/setup_entry.py", "tools/order_index.py", "tests/__init__.py"]
    names.extend("source/" + name for name in FILES)
    tests = BASE / "tests/engine"
    for folder in (tests, tests / "fixtures", tests / "guest"):
        for path in sorted(folder.iterdir()):
            if path.name == "test_publication.py":
                continue  # The GitHub release transaction is repository-only.
            if path.suffix in (".py", ".json", ".sh", ".md") or path.name == "Dockerfile":
                names.append(path.relative_to(BASE).as_posix())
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
