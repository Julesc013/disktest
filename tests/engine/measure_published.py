"""Rehearse the public entry verifier on private local builds only."""
from hashlib import sha256
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT/"tools"))
from build_formats import build_formats
from verify_published_release import PublicationError, smoke_entries


def measure():
    with TemporaryDirectory() as home:
        folder = Path(home)/"download"
        version = "0.9.0-rc.22"
        manifest = build_formats(ROOT, folder, version)
        def hashes():
            return {path.name:sha256(path.read_bytes()).hexdigest() for path in folder.iterdir()}
        before = hashes()
        entries = smoke_entries(folder, manifest, version, ROOT)
        if before != hashes():
            raise ValueError("changed the supplied files")
        formats = {"zip","pyz","source","wheel"}
        if {r["entry"] for r in entries if "entry" in r} != formats:
            raise ValueError("incomplete entry coverage")
        if {r["predecessor"] for r in entries if "predecessor" in r} != {"0.9.0-rc.4","0.9.0-rc.15","0.9.0-rc.16","0.9.0-rc.17","0.9.0-rc.18","0.9.0-rc.19"}:
            raise ValueError("missing predecessor rehearsal")
        rejected = []
        for key in ("installable", "pyz", "source_archive", "wheel"):
            path = folder/manifest["formats"][key]
            original = path.read_bytes()
            path.write_bytes(original+b"!")
            try:
                smoke_entries(folder, manifest, version, ROOT)
            except PublicationError:
                rejected.append(key)
            finally:
                path.write_bytes(original)
        if len(rejected) != 4 or before != hashes():
            raise ValueError("a changed distribution passed")
        return {"source":manifest["commit"], "version":version, "files":manifest["files"],
                "runtime_tree_sha256":manifest["runtime_tree_sha256"], "entries":entries, "rejected":rejected,
                "scope":"Private build. No downloads or physical testing."}


if __name__ == "__main__":
    print(json.dumps(measure(), sort_keys=True, indent=2))
