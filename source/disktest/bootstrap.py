"""Entry points shared by the isolated launcher and Python packaging."""
import os
from pathlib import PurePosixPath
import pwd
import sys

from . import engine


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


def main(argv=None):
    try:
        _restore_operator()
    except (KeyError, OSError, ValueError, OverflowError):
        print("DiskTest could not restore the invoking account. Run as an ordinary user.", file=sys.stderr)
        return 125
    return engine.main(argv)


def console_main():
    """The wheel belongs to an ordinary isolated environment."""
    if os.geteuid() == 0 or os.geteuid() != os.getuid():
        print("DiskTest wheel requires an ordinary user. Use a trusted managed installation.",file=sys.stderr)
        return 125
    return main()
