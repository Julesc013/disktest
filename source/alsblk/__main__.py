"""The setup ZIP uses the same checked program bytes for execution and installation."""
import hashlib
import json
from pathlib import Path
import stat
import sys
import types
import zipfile

MEMBERS = {"__main__.py", "alsblk.py", "alsblk.example.conf", "README.md", "setup.sh"}


def checked_program(path):
    if path.stat().st_size > 2**21:
        raise ValueError("Setup ZIP too large")
    with zipfile.ZipFile(path) as archive:
        entries = archive.infolist()
        if len(entries) != len(MEMBERS) + 1 or set(archive.namelist()) != MEMBERS | {"manifest.json"}:
            raise ValueError("Unexpected or duplicate ZIP member")
        for info in entries:
            if (info.orig_filename != info.filename or not stat.S_ISREG(info.external_attr >> 16)
                    or info.compress_type != zipfile.ZIP_STORED or info.flag_bits & 1
                    or info.file_size != info.compress_size or info.file_size > 2**20):
                raise ValueError("Invalid member in setup ZIP")
        files = {name: archive.read(name) for name in MEMBERS}
        expected = {key: dict(size=len(data), sha256=hashlib.sha256(data).hexdigest())
                    for key, data in files.items()}
        if json.loads(archive.read("manifest.json")) != dict(product="alsblk", schema=1, files=expected):
            raise ValueError("Setup ZIP does not match its manifest")
        return files["alsblk.py"]


def main():
    path = Path(sys.argv[0]).resolve()
    try:
        program = checked_program(path)
    except (OSError, ValueError, RuntimeError, zipfile.BadZipFile) as exc:
        message = "Invalid alsblk setup archive: " + str(exc)
        if "--json" in sys.argv[1:]:
            print(json.dumps(dict(schema=1, action=sys.argv[1], outcome="blocked", scope="",
                                  active=None, proposed=None, integrity="failed", origin="zip",
                                  changes=[], retained=[], blockers=[message], next="Verify your download.")))
        else:
            print(message, file=sys.stderr)
        return 3
    # Do not import a sibling from PATH or reopen the ZIP to execute another copy.
    module = types.ModuleType("alsblk")
    module.__file__ = str(path) + "/alsblk.py"
    sys.modules[module.__name__] = module
    exec(compile(program, module.__file__, "exec"), module.__dict__)
    if module.os.environ.get("LSBLK_AUTO_ACTIVE") == module.GUARD:
        print("Recursive backend invocation", file=sys.stderr)
        return 1
    return module.maintenance(sys.argv[1:], program, path)


if __name__ == "__main__":
    sys.exit(main())
