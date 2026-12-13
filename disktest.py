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
if __name__ == "__main__":
    raise SystemExit(main())
