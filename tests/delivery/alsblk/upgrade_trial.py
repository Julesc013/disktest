"""Cross-release trial. Supply the two published setup ZIPs, never a host installation."""
import argparse
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import threading
import zipfile

ROOT = Path(__file__).resolve().parents[3]
PROGRAM = ROOT / "source/alsblk/alsblk.py"
spec = importlib.util.spec_from_file_location("trial_builder", ROOT / "tools/alsblk/build.py")
builder = importlib.util.module_from_spec(spec)
spec.loader.exec_module(builder)


def checked_media(folder, version, record):
    path = folder / ("alsblk-setup-v%s.zip" % version)
    expected = record["sha256"]
    if record["version"] != version or hashlib.sha256(path.read_bytes()).hexdigest() != expected[path.name]:
        raise ValueError("Wrong archive: " + str(path))
    with zipfile.ZipFile(path) as z:
        data = z.read("alsblk.py")
        if hashlib.sha256(data).hexdigest() != expected["alsblk.py"]:
            raise ValueError("Wrong old program")
        return data, z.read("setup.sh")


def run(folder, fixtures=None, rc1=None, rc2=None):
    if os.geteuid() == 0 or not __debug__:
        raise RuntimeError("Use an ordinary account and enable assertions")
    version, artifacts = builder.payloads()
    inputs = [(folder, old, json.loads((ROOT / "docs/alsblk" / receipt).read_text()))
              for old, receipt in (("2.1.0", "validation.json"), ("2.2.0", "validation-2.2.0.json"))]
    if rc1:
        # Rebuilt from 2101d8892e2f17dd6fb77d736c164c3e443169d0. Never download an unpublished tag.
        inputs.append((rc1, "2.3.0-rc.1", dict(version="2.3.0-rc.1", sha256={
            "alsblk.py": "fda0890cf8d6ee212838ea28adf8aa8bbb0f31aba34aad8ca184676657ebf836",
            "alsblk-setup-v2.3.0-rc.1.zip": "1fa76a5afaf7f5b358cc1bee5ca02eb545f3a2a823dba44696ed13d2a7f7fc53",
        })))
    if rc2:
        # Reviewed at f7dfd556686f82ea7065d43be8d141d0047f1f26.
        inputs.append((rc2, "2.3.0-rc.2", dict(version="2.3.0-rc.2", sha256={
            "alsblk.py": "b69efe2cd7fb5f4b56a9c728a8c2de6e9273a0bc2e69da3517581b0041da5a30",
            "alsblk-setup-v2.3.0-rc.2.zip": "2e73b33c695c6c157872d8182d30cb9aeff761823f74a04b4f7f71a30d229c0c",
        })))
    for source, old, record in inputs:
        data, shell = checked_media(source, old, record)
        if fixtures:
            dest = fixtures / old
            dest.mkdir(parents=True)
            (dest / "alsblk.py").write_bytes(data)
            (dest / "setup.sh").write_bytes(shell)
        for kind in ("file", "zip", "shell"):
            with tempfile.TemporaryDirectory() as temp:
                root = Path(temp)
                home = root / "trial ü"
                home.mkdir()
                env = dict(HOME=str(home), PATH="/usr/bin:/bin", LC_ALL="C.UTF-8",
                           ALSBLK_REAL="/missing/backend")
                command = home / ".local/bin/alsblk"
                store = home / ".local/share/alsblk"
                (root / "alsblk.py").write_bytes(data)
                (root / "setup.sh").write_bytes(shell)
                archive = root / ("alsblk-setup-v%s.zip" % version)
                archive.write_bytes(artifacts[archive.name])
                package = root / "new"
                with zipfile.ZipFile(archive) as z:
                    for name in ("setup.sh", "alsblk.py"):
                        z.extract(name, package)
                profile = home / ".profile"
                profile.write_text("inert\n")
                executable = [sys.executable, "-IBS", str(PROGRAM), "--setup"]

                def call(*args, rc=0):
                    proc = subprocess.run(args, cwd=root, env=env, stdin=subprocess.DEVNULL,
                                          capture_output=True, timeout=12)
                    assert proc.returncode == rc, (args, proc.returncode, proc.stdout, proc.stderr)
                    return proc.stdout

                call("/bin/sh", "setup.sh", "install", "--user")
                original = command.resolve()
                assert command.read_bytes() == data
                if old == "2.1.0":
                    call(*executable, "install", "--user", "--apply", rc=3)
                    call(*executable, "upgrade", "--apply", rc=3)
                    original.chmod(0o644)
                    call(*executable, "upgrade", "--user", "--apply", rc=3)
                    original.chmod(0o755)
                original.write_bytes(data + b"\n# local edit\n")
                call(*executable, "upgrade", "--user", "--apply", rc=3)
                assert command.read_bytes() != data
                original.write_bytes(data)
                before = {f: f.lstat().st_mtime_ns for f in home.rglob("*")}
                preview = json.loads(call(*executable, "upgrade", "--user", "--json"))
                assert preview["outcome"] == "preview" and preview["active"]["version"] == old
                assert preview["rollback"]["version"] == old
                assert before == {f: f.lstat().st_mtime_ns for f in home.rglob("*")}
                assert command.resolve() == original
                stop = threading.Event()
                errors = []
                observed = set()

                def watch():
                    while not stop.is_set():
                        try:
                            # The directory entry must never disappear.
                            observed.add(os.readlink(command))
                        except OSError as exc:
                            errors.append(exc)
                            return
                        stop.wait(0.0005)

                thread = threading.Thread(target=watch)
                thread.start()
                try:
                    if kind == "shell":
                        call("/bin/sh", str(package / "setup.sh"), "upgrade", "--user")
                    else:
                        entry = executable if kind == "file" else [sys.executable, "-IBS", str(archive)]
                        result = json.loads(call(*entry, "upgrade", "--user", "--json", "--apply"))
                        assert result["outcome"] == "applied" and result["before"]["version"] == old
                    assert command.read_bytes() == PROGRAM.read_bytes()
                    call(str(command), "--setup", "verify", "--user")
                    assert json.loads(call(*executable, "upgrade", "--user", "--apply",
                                           "--json"))["outcome"] == "unchanged"
                    call(*executable, "rollback", "--user", "--apply")
                    assert command.read_bytes() == data
                    assert call(str(command), "--auto-version").splitlines()[0].decode() == "alsblk " + old
                    # An older program need not implement the current CLI. Use the saved media.
                    call(*executable, "rollback", "--user", "--apply")
                finally:
                    stop.set()
                    thread.join()
                assert not errors and len(observed) >= 2, (errors, observed)
                assert command.read_bytes() == PROGRAM.read_bytes()
                assert not (store / "pending.json").exists()
                assert len(list(store.glob("versions/*/alsblk.py"))) == 2
                # The predecessor may have no repair command at all. Use new
                # setup code with only the recorded older bytes as data.
                old_payload = store / "versions" / hashlib.sha256(data).hexdigest() / "alsblk.py"
                old_payload.unlink()
                call(*executable, "verify", "--user", rc=3)
                call(*executable, "repair", "--user", "--source", str(root / "alsblk.py"), "--apply")
                assert old_payload.read_bytes() == data and command.read_bytes() == PROGRAM.read_bytes()
                call(*executable, "verify", "--user")
                call(*executable, "uninstall", "--user", "--apply")
                assert not command.is_symlink() and not original.exists()
                assert not list(store.rglob("*.py")) and profile.read_text() == "inert\n"
                print("PASS", old, "to", version, kind, "preview, upgrade, swap twice, repair and remove")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("prior", type=Path)
    parser.add_argument("fixtures", type=Path, nargs="?")
    parser.add_argument("--rc1", type=Path, help="Include the first candidate rebuilt from its frozen commit")
    parser.add_argument("--rc2", type=Path, help="Include the reviewed second candidate rebuilt from its frozen commit")
    args = parser.parse_args()
    run(args.prior, args.fixtures, args.rc1, args.rc2)
