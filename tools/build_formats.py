#!/usr/bin/env python3
"""Build source ZIP, pyz, wheel and minimal sdist from the same committed bytes."""
import argparse
import importlib.util
import json
from pathlib import Path
import re
import sys
import subprocess
import tempfile
import zipfile
from delivery_formats import BACKEND, format_schema, payload_names, compress_source

from build_release import (build_release, atomic_write, checksum_text, digest,
                           clean_snapshot, git, release_version, PackageError)


def check_output_paths(root, output):
    """Reject every known output collision before creating any artifact.

    The source builder checks its own two outputs. The other distributions
    must be checked first too: discovering a tracked pyz or manifest only at
    the final clean-snapshot check would already have overwritten that file.
    """
    commit = clean_snapshot(root)
    version = release_version(git(root, "show", commit + ":source/disktest/version.py"))
    names = tuple(payload_names(version).values()) + ("DELIVERY_MANIFEST.json", "SHA256SUMS")
    tracked = set(git(root, "ls-tree", "-rz", "--name-only", commit).split(b"\0"))
    for name in names:
        try:
            relative = (output / name).relative_to(root).as_posix()
        except ValueError:
            continue
        if relative.encode("utf-8") in tracked:
            raise PackageError("Package output would replace a tracked file: " + relative)
    return commit


def build_formats(root, output, expected_version=None):
    root, output = Path(root).resolve(), Path(output).resolve()
    commit = check_output_paths(root, output)
    archive, source = build_release(root, output, expected_version)
    clean_snapshot(root, commit)
    prefix = "DiskTest-" + source["version"] + "-python/"
    required = ("run.py", BACKEND, "pyproject.toml", "README.md", "install.py",
                "tools/disktest_launcher.py", "tools/inventory_custody.py")
    with zipfile.ZipFile(archive) as bundle:
        station = {"station/"+name: bundle.read(prefix+name) for name in
                   ("install.py", "tools/disktest_launcher.py", "tools/inventory_custody.py",
                    "RELEASE_MANIFEST.json", "SHA256SUMS")}
        # Installable source retains guides, tests, harnesses and review receipts.
        # Runtime formats need only authored modules and their build inputs;
        # avoid reading the entire evidence archive back into another dict.
        payload = {name[len(prefix):]: bundle.read(name) for name in bundle.namelist()
                   if name.startswith(prefix) and (name[len(prefix):] in required or
                                                  name[len(prefix):].startswith("source/disktest/"))}
    modules = {name: value for name, value in payload.items() if name.startswith("source/disktest/")}
    if "source/disktest/engine.py" not in modules:
        raise PackageError("Portable formats require the complete ordinary application package")
    inputs = {"run.py": digest(payload["run.py"])}
    inputs.update({name: digest(value) for name, value in sorted(modules.items())})
    binding = {"schema": 1, "files": inputs}
    provenance = {"schema": 1, "version": source["version"], "commit": source["commit"],
                  "tree": source["tree"], "runtime_source_hashes": inputs,
                  "runtime_tree_sha256": digest(json.dumps(binding, sort_keys=True, separators=(",", ":")).encode()),
                  "scope": "Declared committed authored source; qualification is separate"}
    modules["source/disktest/_build.json"] = (json.dumps(provenance, sort_keys=True, indent=2) + "\n").encode()
    with tempfile.TemporaryDirectory(prefix="disktest-format-source-") as temporary:
        stage = Path(temporary)
        if not set(required).issubset(payload):
            raise PackageError("Committed source lacks required packaging inputs")
        for name, value in {**modules, **{key: payload[key] for key in required}}.items():
            path = stage / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(value)
        spec = importlib.util.spec_from_file_location("disktest_committed_builder", stage / BACKEND)
        backend = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(backend)
        wheel = output / backend.build_wheel(str(output))
        schema = format_schema(source["version"])
        formats = payload_names(source["version"])
        if schema == 2:
            sdist = output / formats["source_archive"]
            compressed, encoder = compress_source(backend.source_tar())
            atomic_write(sdist, compressed)
        else:
            sdist = output / backend.build_sdist(str(output))
        portable = output / ("DiskTest-" + source["version"] + ".pyz")
        pyz = {name[len("source/"):]: data for name, data in modules.items()}
        pyz["__main__.py"] = payload["run.py"]
        pyz.update(station)
        atomic_write(portable, b"#!/usr/bin/env python3\n" + backend.zip_bytes(pyz))
    files = {path.name: {"sha256": digest(path.read_bytes()), "bytes": path.stat().st_size}
             for path in (archive, portable, wheel, sdist)}
    manifest = {"schema": schema, "version": source["version"], "commit": source["commit"],
                "tree": source["tree"], "runtime_tree_sha256": provenance["runtime_tree_sha256"],
                "runtime_source_hashes": inputs, "files": files,
                "installation_hashes": {**inputs, **{
                    name[8:]: digest(data) for name, data in station.items() if name.endswith(".py")}},
                "formats": formats,
                "privileged_routes": ["administrator-owned source or pyz with initial Python -I -S",
                                      "administrator-owned managed system installation"],
                "wheel_scope": "ordinary unprivileged environment; root console refuses",
                "physical_qualification": False}
    if schema == 2:
        manifest["source_encoder"] = encoder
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
    except (OSError, ValueError, KeyError, PackageError, subprocess.SubprocessError) as error:
        print("build_formats: " + str(error), file=sys.stderr)
        return 1
    print(json.dumps(result, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
