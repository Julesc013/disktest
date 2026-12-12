"""Independent evidence destinations. Selection is never permission to write."""
import os
from pathlib import Path

from . import runtime_errors


DIRECTORIES = ("operator_log_dir", "internal_debug_dir", "recovery_state_dir", "qualification_report_dir")


def directory_selection(value):
    """One literal directory selection; an empty value retains the built-in default."""
    if type(value) is not str or len(value) > 4096:
        raise runtime_errors.CheckError("Evidence directory must be a bounded literal path")
    if value == "":
        return value
    if (not (value.startswith("/") or value.startswith("~/")) or
            any(not c.isprintable() or c in "$*?[]`" for c in value) or
            any(part in (".", "..") for part in value.split("/")) or
            value.startswith("//") or value in ("/", "~/")):
        raise runtime_errors.CheckError("Evidence directory requires a literal absolute path or ~/ subdirectory without traversal, variables or globs")
    return value


def resolve_directory(role, config, identity, *, simulated=False, environ=None):
    """Resolve against the verified account, ignoring untrusted root XDG hints.

    This is a proposal. Held-directory and physical backing checks remain at
    the actual open/admission boundary.
    """
    if role not in DIRECTORIES:
        raise runtime_errors.CheckError("Unknown evidence directory role")
    selected = directory_selection(getattr(config, role, "") if config is not None else "")
    if selected:
        return Path(identity["home"]) / selected[2:] if selected.startswith("~/") else Path(selected)
    home = Path(identity["home"])
    environment = os.environ if environ is None else environ
    direct_root = identity["route"] == "direct-root"
    xdg = environment.get("XDG_STATE_HOME", "") if identity["route"] == "ordinary-user" else ""
    if xdg and (not os.path.isabs(xdg) or xdg.startswith("//") or
                any(not c.isprintable() for c in xdg) or any(p in (".", "..") for p in xdg.split("/"))):
        raise runtime_errors.CheckError("XDG_STATE_HOME must be an absolute path without controls or traversal")
    state = (Path(xdg) if xdg else home / ".local" / "state") / "disktest"
    if role == "internal_debug_dir":
        return Path("/var/log/disktest") if direct_root else state / "logs"
    if role == "recovery_state_dir":
        return Path("/var/lib/disktest/jobs") if direct_root else state / "jobs"
    if simulated:
        return (Path("/var/lib/disktest") if direct_root else state) / ("operator-logs" if role == "operator_log_dir" else "reports")
    return home


def profile_path(identity, environ=None):
    """The one deliberately adopted profile for this account and machine."""
    env = os.environ if environ is None else environ
    xdg = env.get("XDG_CONFIG_HOME", "") if identity["route"] == "ordinary-user" else ""
    if xdg:
        if not xdg.startswith("/"):
            raise runtime_errors.CheckError("XDG_CONFIG_HOME must be an absolute literal directory")
        directory_selection(xdg)
    return (Path(xdg) if xdg else Path(identity["home"]) / ".config") / "disktest/preferences.json"


def _trusted_component(status, identity):
    # A shared sticky directory may occur above a private account directory.
    # Its root ownership and sticky bit prevent replacing another owner's entry.
    import stat
    return status.st_uid in (0, identity["uid"]) and (
        not stat.S_IMODE(status.st_mode) & 0o022 or
        status.st_uid == 0 and bool(status.st_mode & stat.S_ISVTX))


def open_verified_parent(path, identity):
    """Return an actual held no-follow parent; reject untrusted ancestors."""
    import stat
    if not path.is_absolute() or ".." in path.parts or path == Path("/"):
        raise runtime_errors.CheckError("Profile path must resolve to an absolute non-root entry")
    fd = os.open("/", os.O_RDONLY | os.O_DIRECTORY | os.O_CLOEXEC)
    try:
        for component in path.parts[1:-1]:
            new = os.open(component, os.O_RDONLY | os.O_DIRECTORY | os.O_CLOEXEC | os.O_NOFOLLOW, dir_fd=fd)
            os.close(fd)
            fd = new
            if not _trusted_component(os.fstat(fd), identity):
                raise runtime_errors.CheckError("Profile directory chain has untrusted ownership or write permissions")
        if os.readlink("/proc/self/fd/" + str(fd)) != str(path.parent):
            raise runtime_errors.CheckError("Profile directory changed during selection")
        return fd
    except BaseException:
        os.close(fd)
        raise


def read_prefs_descriptor(filename, identity, *, adopted=False):
    """Verify profile read-chain and identity before elevated data use."""
    import stat
    if not isinstance(filename, str) or not filename or len(filename) > 4096 or any(not c.isprintable() for c in filename):
        raise runtime_errors.CheckError("Preference filename requires bounded printable text")
    if filename.startswith("~/"):
        filename = str(Path(identity["home"]) / filename[2:])
    elif filename.startswith("~"):
        raise runtime_errors.CheckError("Use the verified operator home or an explicit path")
    if ".." in Path(filename).parts:
        raise runtime_errors.CheckError("Preference traversal is not accepted")
    path = Path(os.path.abspath(filename))
    parent = open_verified_parent(path, identity)
    try:
        fd = os.open(path.name, os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC | os.O_NONBLOCK, dir_fd=parent)
        try:
            info = os.fstat(fd)
            mode = stat.S_IMODE(info.st_mode)
            if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
                raise runtime_errors.CheckError("Preferences need a single-link regular file")
            if adopted:
                if info.st_uid != identity["uid"] or mode != 0o600:
                    raise runtime_errors.CheckError("Adopted preferences must be the verified account's private file (0600)")
            elif info.st_uid not in (0, identity["uid"]) or mode & 0o022:
                raise runtime_errors.CheckError("Explicit preferences need trusted ownership and no group/world writes")
            return str(path), fd
        except BaseException:
            os.close(fd)
            raise
    finally:
        os.close(parent)


def inspect_directory(path, identity, *, durable=False):
    """Read-only config validation for existing paths or their owned ancestors.

    The result proves target-free selection only. Qualification rechecks actual
    identity and off-target backing on the held opened destination.
    """
    import stat
    from . import log_backing
    fd = os.open("/", os.O_RDONLY | os.O_DIRECTORY | os.O_CLOEXEC)
    missing = False
    try:
        for part in path.parts[1:]:
            try:
                new = os.open(part, os.O_RDONLY | os.O_DIRECTORY | os.O_CLOEXEC | os.O_NOFOLLOW, dir_fd=fd)
            except FileNotFoundError:
                missing = True
                break
            os.close(fd)
            fd = new
            if not _trusted_component(os.fstat(fd), identity):
                raise runtime_errors.CheckError("Evidence path has an untrusted directory component")
        info = os.fstat(fd)
        forbidden = 0o022 if missing or path == Path(identity["home"]) else 0o077
        if info.st_uid != identity["uid"] or stat.S_IMODE(info.st_mode) & forbidden:
            raise runtime_errors.CheckError("Evidence destination or creation parent is not owned/private for the verified account")
        observation = log_backing.target_free_log_directory_guard(fd, info)
        if durable and observation.get("volatile"):
            raise runtime_errors.CheckError("Job-state destination is volatile, not persistent")
        return dict(observation, proposed_creation=missing, target_separation="requires live reviewed target")
    finally:
        os.close(fd)
