"""Resolve installation defaults separately from saved overrides and target checks."""
from dataclasses import dataclass
import os
from pathlib import Path
import pwd
import stat

from .evidence import _open_directory

DIRECTORIES = ("log", "debug", "report", "state")


@dataclass(frozen=True)
class Locations:
    scope: str
    config: Path
    log: Path
    debug: Path
    report: Path
    state: Path

    @property
    def settings(self):
        return self.config / "preferences.json"


def account_home():
    # Never follow an inherited HOME into an operator account as root.
    if os.geteuid() == 0:
        return Path(pwd.getpwuid(0).pw_dir)
    return Path.home()


def _base(name, fallback):
    path = Path(os.environ.get(name, ""))
    if path.is_absolute() and ".." not in path.parts and str(path).isprintable():
        return path
    return fallback


def locations():
    home = account_home()
    if os.geteuid() == 0:
        return Locations("administrator", home/".config/disktest", home,
                         Path("/var/log/disktest"), home, Path("/var/lib/disktest/jobs"))
    state = _base("XDG_STATE_HOME", home/".local/state") / "disktest"
    config = _base("XDG_CONFIG_HOME", home/".config") / "disktest"
    return Locations("user", config, home, state/"logs", home, state/"jobs")


def open_output(directory, *, create=False):
    """Allow owner-controlled home for elective text files only, never private state."""
    path = Path(directory).absolute()
    if path != account_home():
        if create:
            path.mkdir(mode=0o700, parents=True, exist_ok=True)
        return _open_directory(path)
    fd = os.open(path, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        info = os.fstat(fd)
        if info.st_uid != os.geteuid() or stat.S_IMODE(info.st_mode) & 0o022:
            raise PermissionError("Home must belong to this user and forbid group and other writes")
        return fd
    except BaseException:
        os.close(fd)
        raise
