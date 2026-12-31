"""Run only when the operator starts the setup ZIP or its extracted entry."""
import argparse
import hashlib
import io
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import zipfile


def main():
    p = argparse.ArgumentParser(add_help=False, allow_abbrev=False)
    p.add_argument("--scratch")
    options, args = p.parse_known_args()
    entry = Path(sys.argv[0]).resolve()
    if entry.name == "__main__.py":
        cmd = entry.with_name("disktwin.py")
        return subprocess.call([sys.executable, "-IBS", cmd, "setup", *args])
    with tempfile.TemporaryDirectory(dir=options.scratch, prefix="dt-setup-") as work:
        root = Path(work)
        limit = 16*1024*1024
        if entry.stat().st_size > limit:
            raise ValueError("Unexpected setup size")
        raw = entry.read_bytes()
        with zipfile.ZipFile(io.BytesIO(raw)) as z:
            names = ["README.md", "__main__.py", "disktwin.py", "manifest.json"]
            if sorted(z.namelist()) != names or sum(i.file_size for i in z.infolist()) > limit:
                raise ValueError("Unexpected setup inventory")
            m = json.loads(z.read("manifest.json"))
            if (m["product"], m["kind"], m["schema"]) != ("DiskTwin", "setup", 1):
                raise ValueError("Wrong setup package")
            for name in names[:-1]:
                data = z.read(name)
                if m["files"][name] != dict(bytes=len(data), sha256=hashlib.sha256(data).hexdigest()):
                    raise ValueError("Damaged "+name)
            cmd = root/"disktwin.py"
            cmd.write_bytes(z.read("disktwin.py"))
            if hashlib.sha256(cmd.read_bytes()).hexdigest() != m["payload_sha256"]:
                raise ValueError("Portable hash mismatch")
        archive = root/entry.name
        archive.write_bytes(raw)
        checks = entry.with_name("SHA256SUMS")
        if checks.is_file() and not checks.is_symlink() and checks.stat().st_size < limit:
            (root/"SHA256SUMS").write_bytes(checks.read_bytes())
        return subprocess.call([sys.executable, "-IBS", cmd, "setup", "--source", archive, *args])


if __name__ == "__main__":
    try:
        sys.exit(main())
    except KeyboardInterrupt:
        sys.exit(130)
    except (OSError, KeyError, ValueError, TypeError, RuntimeError, zipfile.BadZipFile) as exc:
        print("DiskTwin setup:", exc, file=sys.stderr)
        sys.exit(3)
