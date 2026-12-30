"""Entry points shared by the isolated launcher and Python packaging."""
import os
from pathlib import PurePosixPath
import pwd
import sys

from . import engine
from .drive_list import requested_device


def _restore_operator():
    """Discard elevation before the offline CLI can consult any operator files."""
    uid = os.geteuid()
    if uid != os.getuid():
        raise PermissionError("mixed account identities")
    env = os.environ
    keys = ("SUDO_UID", "SUDO_GID", "SUDO_USER")
    if uid or not any(key in env for key in keys):
        return
    user, group = int(env["SUDO_UID"]), int(env["SUDO_GID"])
    if user <= 0 or group <= 0:
        raise ValueError("an ordinary operator is required")
    entry = pwd.getpwuid(user)
    home = PurePosixPath(entry.pw_dir)
    if ((entry.pw_uid, entry.pw_gid, entry.pw_name) != (user, group, env["SUDO_USER"]) or
            (str(user), str(group)) != (env["SUDO_UID"], env["SUDO_GID"]) or
            home.anchor != "/" or not home.name or ".." in home.parts or not entry.pw_dir.isprintable()):
        raise ValueError("inconsistent login record")
    os.setgroups([])
    os.setresgid(group, group, group)
    os.setresuid(user, user, user)
    if os.getresuid() != (user,)*3 or os.getresgid() != (group,)*3 or os.getgroups():
        raise PermissionError("could not confirm new identity")
    for name in tuple(env):
        if name.startswith(("SUDO_", "XDG_")) or name in ("TMPDIR", "TMP", "TEMP"):
            del env[name]
    env.update(HOME=entry.pw_dir, USER=entry.pw_name, LOGNAME=entry.pw_name)


def _workshop(arguments,requested=None):
    """An exact, foreground-only request on an isolated system installation."""
    from .locations import _installation
    import termios
    from .terminal import write_message
    if arguments != ["--workshop"]:
        write_message(sys.stderr, "Use --workshop alone. Select and approve a drive in the terminal.\n")
        return 2
    try:
        if (not sys.flags.isolated or not sys.flags.no_site
                or os.getuid() != 0 or os.geteuid() != 0
                or not all(os.environ.get(k) for k in ("SUDO_USER", "SUDO_UID", "SUDO_GID"))
                or _installation()[0] != "system"):
            write_message(sys.stderr, "Workshop orders require a managed system installation and an "
                          "ordinary technician invoking its isolated command with sudo.\n")
            return 125
        from .workshop import supervised
        return supervised(dedicated=True,requested=requested) if requested else supervised(dedicated=True)
    except KeyboardInterrupt:
        write_message(sys.stderr, "Workshop interrupted. Check the session record before further work.\n")
        return 130
    except (OSError, EOFError, ValueError, OverflowError, RuntimeError, termios.error) as exc:
        reason = str(exc) or "operator input ended"
        reason = "".join(c if c.isprintable() else " " for c in reason)
        write_message(sys.stderr, "Workshop stopped. " + reason[:480] + "\n")
        return 3


def main(argv=None):
    args = list(sys.argv[1:] if argv is None else argv)
    # Dispatch before dropping privileges. Never substitute a fictional drive
    # when a station is unavailable or the technician lacks a system install.
    if not args:
        if os.geteuid() == 0:
            return _workshop(["--workshop"])
        from .terminal import write_message
        write_message(sys.stderr, "Physical drive selection requires a managed system installation. "
                      "From an ordinary terminal run sudo disktest. Use --inventory for metadata "
                      "or --demo for a fictional order.\n")
        return 2
    requested = requested_device(args)
    if requested:
        return _workshop(["--workshop"],requested)
    if args[0].split("=",1)[0]=="--device":
        print("Use --device sdb or /dev/sdb alone. No partitions or extra flags.",file=sys.stderr)
        return 2
    if any(arg.split("=",1)[0] == "--workshop" for arg in args):
        return _workshop(args)
    try:
        _restore_operator()
    except (KeyError, OSError, ValueError, OverflowError):
        print("DiskTest could not restore the invoking account. Run as an ordinary user.", file=sys.stderr)
        return 125
    return engine.main(args)


def console_main():
    """The wheel belongs to an ordinary isolated environment."""
    if os.geteuid() == 0 or os.geteuid() != os.getuid():
        print("DiskTest wheel requires an ordinary user. Use a trusted managed installation.",file=sys.stderr)
        return 125
    return main()
