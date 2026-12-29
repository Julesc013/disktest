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


def _installation():
    """Only managed trees have a version-relative marker. Never trust a cwd or env prefix."""
    version = Path(__file__).resolve().parents[2]
    if version.parent.parts[-3:] != ("share", "disktest", "versions"):
        return "user", None
    marker = version / "storage-scope"
    try:
        fd = os.open(marker, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    except FileNotFoundError:
        # An older installer could stage the new Python package without metadata.
        return "user", None
    with os.fdopen(fd, "rb") as source:
        if not stat.S_ISREG(os.fstat(fd).st_mode):
            raise ValueError("invalid installation marker")
        value = source.read(16)
    if value not in (b"user\n", b"portable\n", b"custom\n", b"system\n"):
        raise ValueError("invalid installation storage scope")
    return value.decode("ascii").strip(), version.parents[3]


def locations():
    scope, prefix = _installation()
    if scope == "portable":
        state = prefix / "state/disktest"
        return Locations(scope, prefix/"config/disktest", prefix/"logs", state/"logs",
                         prefix/"reports", state/"jobs")
    home = account_home()
    if os.geteuid() == 0:
        return Locations("administrator", home/".config/disktest", home,
                         Path("/var/log/disktest"), home, Path("/var/lib/disktest/jobs"))
    state = _base("XDG_STATE_HOME", home/".local/state") / "disktest"
    config = _base("XDG_CONFIG_HOME", home/".config") / "disktest"
    return Locations(scope, config, home, state/"logs", home, state/"jobs")


def open_output(directory, *, create=False, require_write=True):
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
        if require_write and stat.S_IMODE(info.st_mode) & 0o700 != 0o700:
            raise PermissionError("Home must allow owner access and file creation")
        return fd
    except BaseException:
        os.close(fd)
        raise


def check_selection(role, path):
    """Read-only feedback at edit time. The run still pins and checks its own descriptors."""
    path = Path(path)
    for component in (*reversed(path.parents), path):
        try:
            info = component.lstat()
        except FileNotFoundError:
            parent = component.parent
            if not os.access(parent, os.W_OK | os.X_OK, effective_ids=True):
                raise PermissionError("cannot create below " + str(parent))
            return
        if not stat.S_ISDIR(info.st_mode):
            raise ValueError("expected an ordinary directory at " + str(component))
    opener = open_output if role in ("log", "report") else _open_directory
    os.close(opener(path))
    if not os.access(path, os.W_OK | os.X_OK, effective_ids=True):
        raise PermissionError("not writable by this account")
