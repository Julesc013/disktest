"""Deterministic DiskTwin release assets. No Git, network, package hooks or device calls."""
import hashlib
import importlib.util
import json
from pathlib import Path
import sys
import zipfile

ROOT = Path(__file__).resolve().parents[2]
APP = "source/disktwin/disktwin.py"
SETUP = "source/disktwin/setup.py"
ENTRY = "tools/disktwin/zip_entry.py"
FILES = (APP, SETUP, ENTRY, "tools/disktwin/build.py", "tests/disktwin.py",
         "docs/disktwin/README.md", "docs/disktwin/NOTICE.md")


def digest(data):
    return hashlib.sha256(data).hexdigest()


def main(out):
    spec = importlib.util.spec_from_file_location("collector", ROOT/APP)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    version = module.VERSION
    tests = sorted(str(p.relative_to(ROOT)) for p in (ROOT/"tests/delivery/disktwin").glob("test_*.py"))
    if not tests:
        raise ValueError("Missing delivery tests")
    src = {name: (ROOT/name).read_bytes() for name in (*FILES, *tests)}
    payload = module.assemble(src[APP].decode(), src[SETUP].decode()).encode()
    compile(payload, "disktwin.py", "exec")
    setup = {"disktwin.py": payload, "__main__.py": src[ENTRY], "README.md": src["docs/disktwin/README.md"]}
    src["README.md"] = setup["README.md"]
    out.mkdir(exist_ok=True, parents=True)
    portable = out/"disktwin.py"
    portable.write_bytes(payload)
    portable.chmod(0o755)
    assets = [portable]
    for kind, files in (("setup", setup), ("source", src)):
        manifest = dict(product="DiskTwin", version=version, setup_version=version, kind=kind, schema=1,
                        reader=1, protocol=1, payload_sha256=digest(payload),
                        files={n: dict(bytes=len(v), sha256=digest(v)) for n, v in files.items()})
        files["manifest.json"] = (json.dumps(manifest, indent=2, sort_keys=True)+"\n").encode()
        name = out/f"DiskTwin-{version}-{kind}.zip"
        with zipfile.ZipFile(name, "w") as z:
            for path, data in sorted(files.items()):
                info = zipfile.ZipInfo(path, (2020, 1, 1, 0, 0, 0))
                info.create_system = 3
                info.external_attr = (0o100755 if path in (APP, "disktwin.py") else 0o100644) << 16
                z.writestr(info, data)
        assets.append(name)
    (out/"SHA256SUMS").write_text("".join(digest(p.read_bytes())+"  "+p.name+"\n" for p in assets))
    for path in assets:
        print(path.name, path.stat().st_size, digest(path.read_bytes()))


if __name__ == "__main__":
    main(Path(sys.argv[1]) if len(sys.argv) == 2 else ROOT/"dist/disktwin")
