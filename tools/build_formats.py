#!/usr/bin/env python3
"""Build source ZIP, pyz, wheel and minimal sdist from the same committed bytes."""
import argparse
import importlib.util
import json
from pathlib import Path
import sys
import tempfile
import zipfile

from build_release import build_release, atomic_write, checksum_text, digest, clean_snapshot, PackageError


def build_formats(root, output, expected_version=None):
    root, output = Path(root).resolve(), Path(output).resolve()
    archive, source = build_release(root, output, expected_version)
    prefix = "DiskTest-" + source["version"] + "-python/"
    with zipfile.ZipFile(archive) as bundle:
        payload = {name[len(prefix):]: bundle.read(name) for name in bundle.namelist()}
    modules = {name: value for name, value in payload.items() if name.startswith("disktest_core/")}
    if "disktest_core/engine.py" not in modules:
        raise PackageError("Portable formats require the complete ordinary application package")
    inputs = {"disktest.py": digest(payload["disktest.py"])}
    inputs.update({name: digest(value) for name, value in sorted(modules.items())})
    binding = {"schema": 1, "files": inputs}
    provenance = {"schema": 1, "version": source["version"], "commit": source["commit"],
                  "tree": source["tree"], "runtime_source_hashes": inputs,
                  "runtime_tree_sha256": digest(json.dumps(binding, sort_keys=True, separators=(",", ":")).encode()),
                  "scope": "Declared committed authored source; qualification is separate"}
    modules["disktest_core/_build.json"] = (json.dumps(provenance, sort_keys=True, indent=2) + "\n").encode()
    with tempfile.TemporaryDirectory(prefix="disktest-format-source-") as temporary:
        stage = Path(temporary)
        for name, value in dict(modules, **{key: payload[key] for key in
                ("disktest.py", "disktest_build.py", "pyproject.toml", "README.md")}).items():
            path = stage / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(value)
        spec = importlib.util.spec_from_file_location("disktest_committed_builder", stage / "disktest_build.py")
        backend = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(backend)
        wheel = output / backend.build_wheel(str(output))
        sdist = output / backend.build_sdist(str(output))
        portable = output / ("DiskTest-" + source["version"] + ".pyz")
        pyz = dict(modules)
        pyz["__main__.py"] = payload["disktest.py"]
        atomic_write(portable, b"#!/usr/bin/env python3\n" + backend.zip_bytes(pyz))
    files = {path.name: {"sha256": digest(path.read_bytes()), "bytes": path.stat().st_size}
             for path in (archive, portable, wheel, sdist)}
    manifest = {"schema": 1, "version": source["version"], "commit": source["commit"],
                "tree": source["tree"], "runtime_tree_sha256": provenance["runtime_tree_sha256"],
                "runtime_source_hashes": inputs, "files": files,
                "formats": {"source": archive.name, "pyz": portable.name, "wheel": wheel.name, "sdist": sdist.name},
                "privileged_routes": ["administrator-owned source or pyz with initial Python -I -S",
                                      "administrator-owned managed system installation"],
                "wheel_scope": "ordinary unprivileged environment; root console refuses",
                "physical_qualification": False}
    manifest_path = output / "DELIVERY_MANIFEST.json"
    atomic_write(manifest_path, (json.dumps(manifest, indent=2, sort_keys=True) + "\n").encode())
    checksummed = {name: (output / name).read_bytes() for name in files}
    checksummed[manifest_path.name] = manifest_path.read_bytes()
    atomic_write(output / "SHA256SUMS", checksum_text(checksummed))
    clean_snapshot(root, source["commit"])
    return manifest


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path(__file__).resolve().parents[1])
    parser.add_argument("--output-dir", type=Path, default=Path("dist"))
    parser.add_argument("--expect-version")
    args = parser.parse_args()
    try:
        result = build_formats(args.root, args.output_dir, args.expect_version)
    except (OSError, ValueError, KeyError, PackageError) as error:
        print("build_formats: " + str(error), file=sys.stderr)
        return 1
    print(json.dumps(result, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
