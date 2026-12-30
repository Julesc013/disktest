#!/usr/bin/env python3
"""Run the complete DiskTest source folder or portable archive, without installing."""
import sys
sys.dont_write_bytecode = True
if sys.version_info < (3, 8) or sys.platform != "linux":
    print("DiskTest requires Linux and Python 3.8 or newer.", file=sys.stderr)
    raise SystemExit(125)
import os
import stat


def _trusted(path):
    for candidate in (os.path.abspath(path), os.path.realpath(path)):
        first = True
        while True:
            try:
                info = os.lstat(candidate)
            except OSError:
                return False
            if info.st_uid != 0:
                return False
            if not stat.S_ISLNK(info.st_mode) and info.st_mode & 0o022:
                if first or not (stat.S_ISDIR(info.st_mode) and info.st_mode & stat.S_ISVTX):
                    return False
            parent = os.path.dirname(candidate)
            if parent == candidate:
                break
            candidate, first = parent, False
    return True


_entry = os.path.abspath(__file__)
_base = os.path.dirname(_entry)
_archive = os.path.isfile(_base)
_source = _base if _archive else os.path.join(_base, "source")
if not _archive and os.path.islink(_source):
    print("DiskTest refuses linked source directories.", file=sys.stderr)
    raise SystemExit(125)
if not _archive and not all(os.path.isfile(os.path.join(_source, "disktest", _name))
                            for _name in ("__init__.py", "bootstrap.py", "engine.py", "version.py")):
    print("DiskTest source is incomplete: extract the entire source bundle.", file=sys.stderr)
    raise SystemExit(125)
if os.geteuid() == 0:
    if not (sys.flags.isolated and sys.flags.no_site):
        print("Elevated DiskTest requires isolated initial startup: use a trusted Python "
              "with -I -S, or the administrator-owned installed disktest command.", file=sys.stderr)
        raise SystemExit(125)
    _paths = [_base] if _archive else [_entry]
    if not _archive:
        _package = os.path.join(_source, "disktest")
        if not os.path.isdir(_package) or os.path.islink(_package):
            print("DiskTest source is incomplete: extract the entire source bundle.", file=sys.stderr)
            raise SystemExit(125)
        for _directory, _dirs, _files in os.walk(_package, followlinks=False):
            _dirs[:] = [item for item in _dirs if item != "__pycache__"]
            if any(os.path.islink(os.path.join(_directory, item)) for item in _dirs):
                print("Elevated DiskTest refuses linked package directories.", file=sys.stderr)
                raise SystemExit(125)
            _paths.extend(os.path.join(_directory, item) for item in _files
                          if not item.endswith((".pyc", ".pyo")))
    if not all(_trusted(_path) for _path in _paths + [sys.executable]):
        print("Elevated DiskTest requires administrator-owned source/archive, interpreter "
              "and nonreplaceable parent directories. Use a managed system installation.", file=sys.stderr)
        raise SystemExit(125)
if not _archive:
    from importlib.machinery import PathFinder, SourceFileLoader

    class _AuthoredSourceLoader(SourceFileLoader):
        def get_code(self, fullname):
            path = self.get_filename(fullname)
            return self.source_to_code(self.get_data(path), path)

    class _AuthoredSourceFinder:
        @staticmethod
        def find_spec(fullname, path=None, target=None):
            if fullname != "disktest" and not fullname.startswith("disktest."):
                return None
            spec = PathFinder.find_spec(fullname, path)
            if spec is None or not isinstance(spec.loader, SourceFileLoader):
                raise ImportError("DiskTest requires its authored application source: " + fullname)
            spec.loader = _AuthoredSourceLoader(fullname, spec.origin)
            return spec

    # Only application imports require fresh authored bytes. The isolated
    # interpreter keeps its ordinary standard-library bytecode cache.
    sys.meta_path.insert(0, _AuthoredSourceFinder)
sys.path.insert(0, _source)
try:
    from disktest.bootstrap import main
except ModuleNotFoundError as _error:
    print("DiskTest source is incomplete: extract the entire source bundle. " + str(_error), file=sys.stderr)
    raise SystemExit(125)


from disktest.version import VERSION


def _station_files():
    """Take only the declared application and its three setup inputs."""
    from pathlib import Path
    import zipfile
    extras = ("install.py", "tools/disktest_launcher.py", "tools/inventory_custody.py")
    if _archive:
        with zipfile.ZipFile(_base) as bundle:
            files = {"run.py": bundle.read("__main__.py")}
            files.update({key: bundle.read("station/"+key) for key in extras})
            files.update({"source/"+key: bundle.read(key) for key in bundle.namelist()
                          if key.startswith("disktest/") and key != "disktest/_build.json"})
            return files
    root = Path(_base)
    paths = {key:root/key for key in ("run.py", *extras)}
    if _managed:
        paths["tools/disktest_launcher.py"] = root/"launcher.py"
        paths["tools/inventory_custody.py"] = root/"inventory_custody.py"
    for path in (root/"source/disktest").rglob("*"):
        if path.is_file() and "__pycache__" not in path.parts and path.name != "_build.json":
            paths[path.relative_to(root).as_posix()] = path
    if any(path.is_symlink() or not path.is_file() or path.stat().st_size > 8*1024*1024
           for path in paths.values()):
        raise ValueError("Expected a complete release of regular files")
    return {key: path.read_bytes() for key, path in paths.items()}


def _frame(files):
    return b"".join(len(data).to_bytes(8, "big")+data for _,data in sorted(files.items()))


# The privileged interpreter imports only the standard library. No paths or
# Python modules from a writable download enter its search path. Only exact
# published station bytes may reach setup. Input never includes target choices.
_HANDOFF = r"""
import hashlib, json, os, re, signal, stat, subprocess, sys, tempfile, urllib.request
from pathlib import Path
version, mode, payload, *device = sys.argv[1:]
if device and (mode!="workshop" or len(device)!=1 or not re.fullmatch(r"/dev/(?:(?:sd|hd|vd|xvd)[a-z]+|nvme[0-9]+n[0-9]+|mmcblk[0-9]+)",device[0])):
    sys.exit("Invalid device nomination.")
if not re.fullmatch(r"[0-9]+\.[0-9]+\.[0-9]+(?:-rc\.[0-9]+)?",version) or mode not in ("workshop","setup"):
    sys.exit("Expected a published DiskTest version and an explicit operation.")
url = "https://github.com/Julesc013/disktest/releases/download/v"+version+"/DELIVERY_MANIFEST.json"
try:
    with urllib.request.urlopen(url,timeout=30) as response:
        record = json.loads(response.read(1024*1024))
    hashes = record["installation_hashes"]
    if record["version"] != version or not isinstance(hashes,dict) or not 4 <= len(hashes) <= 512:
        raise ValueError("Unexpected release identity")
    with tempfile.TemporaryDirectory(prefix="disktest-session-",dir="/tmp") as folder:
        target = Path(folder)/"source"
        target.mkdir(mode=0o700)
        # Pin an ordinary, privately held input before opening it for data.
        # The original terminal descriptors must survive sudo unchanged.
        fd = os.open(payload,os.O_PATH | os.O_NOFOLLOW)
        try:
            info = os.fstat(fd)
            if (not stat.S_ISREG(info.st_mode) or info.st_uid != int(os.environ["SUDO_UID"]) or
                    info.st_mode & 0o077 or info.st_size > 128*1024*1024):
                raise ValueError("Expected a private release snapshot")
            stream = Path("/proc/self/fd",str(fd)).open("rb")
        finally:
            os.close(fd)
        with stream:
            for key, expected in sorted(hashes.items()):
                if (not re.fullmatch(r"[A-Za-z0-9_./-]+",key) or ".." in Path(key).parts or
                        Path(key).is_absolute() or str(Path(key)) != key):
                    raise ValueError("Unexpected release path")
                size = int.from_bytes(stream.read(8),"big")
                if size > 8*1024*1024:
                    raise ValueError("Invalid input size")
                data = stream.read(size)
                if len(data)!=size or hashlib.sha256(data).hexdigest()!=expected:
                    raise ValueError("The selected copy differs from the official release")
                path = target/key
                path.parent.mkdir(parents=True,exist_ok=True)
                path.write_bytes(data)
            if stream.read(1):
                raise ValueError("Unexpected additional input")
        prefix = Path(folder)/"station"
        command = [sys.executable,"-IBS",str(target/"install.py"),"setup","--scope","system"]
        if mode=="workshop":
            command.extend(["--prefix",str(prefix),"--apply"])
        # Let the foreground child settle commands, interruptions and exit.
        # Caught dispositions reset on exec, unlike inherited SIG_IGN.
        for sig in (signal.SIGINT, signal.SIGHUP, signal.SIGTERM):
            signal.signal(sig,lambda *_: None)
        code = subprocess.call(command,stdout=subprocess.DEVNULL if mode=="workshop" else None)
        if code and mode=="workshop":
            print("Temporary setup failed. Check that /tmp permits execution or use system setup.",file=sys.stderr)
        if code==0 and mode=="workshop":
            # The operator child returns to the technician account before
            # loading settings. Only the public application needs traversal.
            versions = prefix/"share/disktest/versions"
            active, = versions.iterdir()
            for parent in (prefix,prefix/"share",versions.parent,versions,active):
                parent.chmod(0o711)
            for directory,_,_ in os.walk(active/"source"):
                Path(directory).chmod(0o711)
            Path(folder).chmod(0o711)
            code = subprocess.call([str(prefix/"bin/disktest"),*(device or ["--workshop"])])
        sys.exit(code)
except (OSError, KeyError, ValueError, TypeError) as error:
    sys.exit("DiskTest could not verify or start this release. Check the connection and the official download. "+str(error))
"""


def _system(mode, requested=None):
    import subprocess
    if not (sys.stdin.isatty() and sys.stdout.isatty()):
        print("Use a technician terminal for system setup and physical orders.",file=sys.stderr)
        return 125
    action = ("start a temporary station for physical selection" if mode=="workshop"
              else "review system installation in /usr/local")
    print("DiskTest will verify "+VERSION+" online and use sudo to "+action+".")
    if input("Continue [y/N]? ").strip().lower() not in ("y","yes"):
        return 0
    import signal
    import tempfile
    with tempfile.NamedTemporaryFile(prefix="disktest-input-",dir="/tmp") as snapshot:
        snapshot.write(_frame(_station_files()))
        snapshot.flush()
        command = ["/usr/bin/sudo","--","/usr/bin/python3","-IBS","-c",_HANDOFF,VERSION,mode,snapshot.name]
        if requested:
            command.append(requested)
        previous = {}
        try:
            for sig in (signal.SIGINT, signal.SIGHUP, signal.SIGTERM):
                previous[sig] = signal.signal(sig,lambda *_: None)
            return subprocess.run(command).returncode
        finally:
            for sig, handler in previous.items():
                signal.signal(sig,handler)


def _setup(args):
    from pathlib import Path
    import runpy
    import tempfile
    import zipfile
    # Never discard a selected source, destination or unattended option.
    interactive = _system if args in (["setup"], ["update"]) else None
    if not _archive:
        script = os.path.join(_base, "install.py")
        if os.geteuid()==0 and not _trusted(script):
            raise ValueError("Use an administrator-controlled installer")
        return runpy.run_path(script)["main"](args, system_setup=interactive)
    with tempfile.TemporaryDirectory(prefix="disktest-setup-") as folder:
        script = Path(folder)/"install.py"
        with zipfile.ZipFile(_base) as bundle:
            script.write_bytes(bundle.read("station/install.py"))
        return runpy.run_path(str(script))["main"](args, default_source=Path(_base), system_setup=interactive)


_managed = os.path.dirname(_base).endswith("/share/disktest/versions")


def _dispatch(args):
    if not args and os.geteuid()!=0 and sys.stdin.isatty() and sys.stdout.isatty():
        print("\nDiskTest "+VERSION+"\n"
              "  1  Physical drives (requires sudo, can erase data)\n"
              "  2  Fictional drive demo\n  3  Inventory\n  4  Settings\n"
              "  5  Install or update for this user\n  6  Install or update system-wide\n"
              "  Q  Quit")
        choice = input("Choose [Q] ").strip().lower()
        if choice in ("","q"):
            return 0
        args = {"1":["--workshop"],"2":["--demo"],"3":["--inventory"],"4":["--settings"],
                "5":["setup","--scope","user"],"6":["setup","--scope","system"]}.get(choice)
        if not args:
            print("Unknown choice. No action taken.",file=sys.stderr)
            return 2
    if os.geteuid()!=0:
        from disktest.drive_list import requested_device
        requested = requested_device(args)
        if requested:
            return _system("workshop",requested)
        if args == ["--workshop"]:
            return _system("workshop")
        if args and args[0] in ("setup","update") and args[1:] in (["--scope","system"],["--scope=system"]):
            return _system("setup")
    if args and args[0] in ("setup","install","update","upgrade","reinstall","repair","reset","status",
                            "doctor","cleanup","uninstall","remove","recover","rollback","purge"):
        return _setup(args)
    return main(args)


if __name__ == "__main__":
    try:
        raise SystemExit(_dispatch(sys.argv[1:]))
    except (EOFError, KeyboardInterrupt):
        raise SystemExit(130)
    except (OSError, KeyError, ValueError) as error:
        print("DiskTest could not start. "+str(error), file=sys.stderr)
        raise SystemExit(125)
