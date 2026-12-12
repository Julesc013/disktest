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
