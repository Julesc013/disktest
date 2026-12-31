"""Entry in the runnable DiskTest setup ZIP. Only stage the known nested file."""
import hashlib
import json
from pathlib import Path
import sys
import tempfile
import zipfile


def main():
    here = Path(__file__).parent
    limits = {"manifest.json": 4096, "disktest.pyz": 16 * 1024 * 1024}
    if here.is_file():
        with zipfile.ZipFile(here) as archive:
            if (len(archive.infolist()) != 4 or
                    set(archive.namelist()) != {*limits, "__main__.py", "INSTALLATION.md"}):
                raise ValueError("Unexpected setup members")
            files = {key: archive.read(key) for key, limit in limits.items()
                     if archive.getinfo(key).file_size <= limit}
    else:
        files = {key: (here / key).read_bytes() for key, limit in limits.items()
                 if (here / key).stat().st_size <= limit and not (here / key).is_symlink()}
    manifest = json.loads(files["manifest.json"])
    program = files["disktest.pyz"]
    if manifest["product"] != "disktest" or hashlib.sha256(program).hexdigest() != manifest["payload"]:
        raise ValueError("Setup contents disagree with manifest")
    with tempfile.TemporaryDirectory(prefix="disktest-setup-") as temp:
        path = Path(temp) / "disktest.pyz"
        path.write_bytes(program)
        sys.path.insert(0, str(path))
        from disktest_setup.cli import maintenance
        return maintenance(["setup", *sys.argv[1:]], default_source=here if here.is_file() else path)


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except KeyboardInterrupt:
        raise SystemExit(130)
    except (ValueError, OSError, LookupError, TypeError, zipfile.BadZipFile) as exc:
        print(f"Cannot start setup — {exc}", file=sys.stderr)
        raise SystemExit(3)
