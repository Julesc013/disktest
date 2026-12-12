"""Deliberate target-free profile adoption and reset."""
import json
import os
import stat

from . import destinations, journal_setup, log_backing, runtime_errors


def change_profile(config, preferences, explicit, runner, *, reset=False, apply=False):
    from . import settings
    identity = journal_setup.log_operator_identity()
    path = destinations.profile_path(identity)
    if reset:
        document = {"schema_version": 4, "preferences": {}}
    else:
        document = settings.preference_template(config, preferences, explicit)
        # Adopt deliberately selected input, preserving release defaults for
        # unspecified preferences. --no-log affects this invocation only.
        selected = set(preferences) | set(explicit)
        if "inventory_argv" in selected:
            selected.add("inventory_mode")
        document["preferences"] = {name: value for name, value in document["preferences"].items()
                                   if name in selected}
    raw = (json.dumps(document, indent=2, sort_keys=True, allow_nan=False) + "\n").encode("utf-8")
    if len(raw) > 65536:
        raise runtime_errors.CheckError("Adopted preference document exceeds 64KiB")
    requested = {"schema_version": 1, "report_type": "operator_profile_change",
                 "action": "reset" if reset else "save", "path": str(path),
                 "document": document, "status": "preview", "target_accessed": False,
                 "operation_authorization": False}
    # Validate all proposed explicit role directories without creating them.
    for role in destinations.DIRECTORIES:
        if role in document["preferences"] and document["preferences"][role]:
            directory = destinations.resolve_directory(role, config, identity)
            runner.local_io("Check proposed " + role, lambda directory=directory, role=role:
                destinations.inspect_directory(directory, identity, durable=(role == "recovery_state_dir")))
    if not apply:
        return requested
    if reset and not os.path.lexists(path):
        requested["status"] = "already-default"
        return requested
    journal_setup.prepare_default_log_directory(path, identity, runner, target_free=True)

    def update():
        # All profile writes belong to the actual account, not root authority.
        if os.geteuid() == 0 and identity["uid"] != 0:
            os.setgroups([])
            os.setgid(identity["gid"])
            os.setuid(identity["uid"])
        parent = destinations.open_verified_parent(path, identity)
        temp = ".disktest-profile-" + os.urandom(16).hex() + ".tmp"
        inode = None
        try:
            info = os.fstat(parent)
            if info.st_uid != identity["uid"] or stat.S_IMODE(info.st_mode) & 0o077:
                raise runtime_errors.CheckError("Adopted profile directory must be private and account owned")
            log_backing.target_free_log_directory_guard(parent, info)
            def current():
                try:
                    old = os.stat(path.name, dir_fd=parent, follow_symlinks=False)
                except FileNotFoundError:
                    return None
                if (not stat.S_ISREG(old.st_mode) or old.st_uid != identity["uid"] or
                        old.st_nlink != 1 or stat.S_IMODE(old.st_mode) != 0o600):
                    raise runtime_errors.CheckError("Refusing to replace another or nonprivate preference entry")
                return (old.st_dev, old.st_ino, old.st_size, old.st_mtime_ns, old.st_ctime_ns)
            previous = current()
            fd = os.open(temp, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW | os.O_CLOEXEC,
                         0o600, dir_fd=parent)
            try:
                os.fchmod(fd, 0o600)
                info = os.fstat(fd)
                inode = (info.st_dev, info.st_ino)
                offset = 0
                while offset < len(raw):
                    progress = os.write(fd, raw[offset:])
                    if progress <= 0:
                        raise runtime_errors.CheckError("Preference write made no progress")
                    offset += progress
                os.fsync(fd)
            finally:
                os.close(fd)
            if current() != previous or os.readlink("/proc/self/fd/" + str(parent)) != str(path.parent):
                raise runtime_errors.CheckError("Adopted profile changed before the update")
            if previous is None:
                # Atomic, no overwrite. A concurrent new file is never replaced.
                os.link(temp, path.name, src_dir_fd=parent, dst_dir_fd=parent, follow_symlinks=False)
                os.unlink(temp, dir_fd=parent)
            else:
                os.replace(temp, path.name, src_dir_fd=parent, dst_dir_fd=parent)
            saved = os.stat(path.name, dir_fd=parent, follow_symlinks=False)
            if (saved.st_dev, saved.st_ino) != inode or saved.st_nlink != 1:
                raise runtime_errors.CheckError("Adopted profile did not retain its verified replacement")
            os.fsync(parent)
            return True
        finally:
            if inode is not None:
                try:
                    remaining = os.stat(temp, dir_fd=parent, follow_symlinks=False)
                    if (remaining.st_dev, remaining.st_ino) == inode:
                        os.unlink(temp, dir_fd=parent)
                except FileNotFoundError:
                    pass
            os.close(parent)
    runner.local_io("Persist explicit preference update", update)
    requested["status"] = "reset" if reset else "saved"
    return requested
