"""Independent Linux filesystem and target backing proofs."""
import os
import re
import stat
from pathlib import Path

from . import runtime_errors
from . import recording


# Linux log-destination verification. Reads procfs/sysfs only; never opens a
# block device. The caller supplies the already-held parent directory FD.


def _log_read_kernel(path, limit=65536):
    try:
        with open(str(path), "r", encoding="utf-8", errors="surrogateescape") as stream:
            value = stream.read(limit + 1)
    except (OSError, ValueError) as exc:
        raise runtime_errors.CheckError("Cannot establish log backing from %s: %s" % (path, exc))
    if len(value) > limit:
        raise runtime_errors.CheckError("Log backing evidence exceeds its bounded input limit: %s" % path)
    return value


def _log_optional_kernel(path):
    try:
        os.stat(str(path))
    except FileNotFoundError:
        return None
    except OSError as exc:
        raise runtime_errors.CheckError("Cannot inspect log backing evidence %s: %s" % (path, exc))
    return _log_read_kernel(path, 4096).strip()


def _log_entries(path, limit=4096):
    try:
        result = []
        with os.scandir(str(path)) as entries:
            for entry in entries:
                if len(result) >= limit:
                    raise runtime_errors.CheckError("Log backing topology exceeds its inspection limit: %s" % path)
                result.append(entry.name)
        return sorted(result)
    except OSError as exc:
        raise runtime_errors.CheckError("Cannot enumerate log backing topology %s: %s" % (path, exc))


def _log_unescape_mount(value):
    """Decode exactly the four escapes emitted for proc mount path fields."""
    escapes = {"040": " ", "011": "\t", "012": "\n", "134": "\\"}
    if re.search(r"\\(?!040|011|012|134)", value):
        raise runtime_errors.CheckError("Unrecognized escape in log mount evidence")
    return re.sub(r"\\(040|011|012|134)", lambda match: escapes[match.group(1)], value)


def _log_mount_records(text):
    records = {}
    for line in text.splitlines():
        fields = line.split()
        try:
            separator = fields.index("-")
        except ValueError:
            raise runtime_errors.CheckError("Malformed mountinfo while checking log destination")
        if (separator < 6 or len(fields) != separator + 4
                or not re.fullmatch(r"[0-9]+", fields[0])
                or not re.fullmatch(r"[0-9]+", fields[1])
                or not re.fullmatch(r"[0-9]+:[0-9]+", fields[2])):
            raise runtime_errors.CheckError("Malformed mountinfo while checking log destination")
        mount_id = int(fields[0])
        root, point = (_log_unescape_mount(fields[index]) for index in (3, 4))
        if (mount_id <= 0 or mount_id in records or not root.startswith("/")
                or not point.startswith("/") or "\0" in root + point
                or os.path.normpath(point) != point):
            raise runtime_errors.CheckError("Ambiguous mountinfo while checking log destination")
        records[mount_id] = {
            "mount_id": mount_id, "major_minor": fields[2], "root": root,
            "mountpoint": point, "fstype": fields[separator + 1],
            "options": fields[5].split(",") + fields[separator + 3].split(","),
        }
    return records


def _log_fd_mount(parent_fd, parent_stat, proc_root):
    base = Path(proc_root) / "self"
    info = _log_read_kernel(base / "fdinfo" / str(parent_fd))
    ids = re.findall(r"^mnt_id:\s*([0-9]+)\s*$", info, re.MULTILINE)
    if len(ids) != 1:
        raise runtime_errors.CheckError("Held log directory has no unique kernel mount ID")
    mount_id = int(ids[0])
    records = _log_mount_records(_log_read_kernel(base / "mountinfo", 16 * 1024 * 1024))
    if mount_id not in records:
        raise runtime_errors.CheckError("Held log directory mount is absent or changed; select another destination")
    record = records[mount_id]
    major_minor = "%s:%s" % (os.major(parent_stat.st_dev), os.minor(parent_stat.st_dev))
    if record["major_minor"] != major_minor:
        raise runtime_errors.CheckError("Held log directory and mount backing disagree")
    try:
        actual = os.readlink(str(base / "fd" / str(parent_fd)))
    except OSError as exc:
        raise runtime_errors.CheckError("Cannot resolve the held log directory: %s" % exc)
    if (not actual.startswith("/") or actual.endswith(" (deleted)")
            or os.path.normpath(actual) != actual
            or os.path.commonpath((actual, record["mountpoint"])) != record["mountpoint"]):
        raise runtime_errors.CheckError("Held log directory path cannot be matched to its mount")
    if "ro" in record["options"]:
        raise runtime_errors.CheckError("Log destination filesystem is read-only")
    return record


def _log_block_node(major_minor, sys_root):
    if not isinstance(major_minor, str) or not re.fullmatch(r"[0-9]{1,10}:[0-9]{1,10}", major_minor):
        raise runtime_errors.CheckError("No valid kernel block identity for log backing comparison")
    root = Path(sys_root).resolve()
    try:
        node = (root / "dev" / "block" / major_minor).resolve(strict=True)
        node.relative_to(root / "devices")
        subsystem = (node / "subsystem").resolve(strict=True).name
    except (OSError, RuntimeError, ValueError) as exc:
        raise runtime_errors.CheckError("Unresolved block backing %s: %s" % (major_minor, exc))
    if subsystem != "block" or _log_read_kernel(node / "dev", 4096).strip() != major_minor:
        raise runtime_errors.CheckError("Kernel block identity changed while checking log destination")
    return node


def _log_block_backing(major_minor, sys_root="/sys"):
    """Physical identities exposed by Linux, including partitions and dm/md.

    Unknown virtual leaves (loop, network block, etc.) are not independent disks.
    WWIDs catch visible aliases; NVMe namespaces share a controller identity.
    Hardware-hidden sharing cannot be proved from Linux and remains a boundary.
    """
    root = Path(sys_root).resolve()
    cache, visiting = {}, set()

    def walk(number):
        if number in cache:
            return cache[number]
        if number in visiting or len(visiting) >= 64 or len(cache) >= 4096:
            raise runtime_errors.CheckError("Cyclic or excessive log backing dependencies")
        visiting.add(number)
        node = _log_block_node(number, root)
        partition = _log_optional_kernel(node / "partition")
        if partition is not None:
            if not re.fullmatch(r"[1-9][0-9]*", partition):
                raise runtime_errors.CheckError("Invalid partition identity in log backing topology")
            parent_number = None
            for ancestor in node.parents:
                if ancestor == root / "devices" or ancestor == root:
                    break
                subsystem = ancestor / "subsystem"
                if (subsystem.is_symlink() and subsystem.resolve().name == "block"
                        and (ancestor / "dev").is_file()):
                    parent_number = _log_read_kernel(ancestor / "dev", 4096).strip()
                    if _log_block_node(parent_number, root) != ancestor:
                        raise runtime_errors.CheckError("Partition parent changed during log safety check")
                    break
            if not parent_number:
                raise runtime_errors.CheckError("Partition has no proven whole-disk parent for log safety")
            result = walk(parent_number)
        else:
            slave_names = _log_entries(node / "slaves")
            virtual = (root / "devices" / "virtual") in node.parents
            if virtual and not re.fullmatch(r"(?:dm-[0-9]+|md[0-9]+)", node.name):
                raise runtime_errors.CheckError("Unresolved virtual block backing for log destination: " + node.name)
            if slave_names:
                result = set()
                for name in slave_names:
                    child = (node / "slaves" / name).resolve(strict=True)
                    child_number = _log_read_kernel(child / "dev", 4096).strip()
                    if child != _log_block_node(child_number, root):
                        raise runtime_errors.CheckError("Block slave changed during log safety check")
                    result.update(walk(child_number))
            else:
                if virtual:
                    raise runtime_errors.CheckError("Virtual block device has no proven physical slaves: " + node.name)
                result = {"block:" + number, "path:" + str(node)}
                for attribute in (node / "wwid", node / "device" / "wwid"):
                    wwid = _log_optional_kernel(attribute)
                    if wwid:
                        result.add("wwid:" + wwid.lower())
                if re.fullmatch(r"nvme[0-9]+(?:c[0-9]+)?n[0-9]+", node.name):
                    controllers = []
                    for ancestor in node.parents:
                        if ancestor == root / "devices" or ancestor == root:
                            break
                        subsystem = ancestor / "subsystem"
                        if (re.fullmatch(r"nvme[0-9]+", ancestor.name)
                                and subsystem.is_symlink() and subsystem.resolve().name == "nvme"):
                            controllers.append(ancestor)
                    if len(controllers) != 1:
                        raise runtime_errors.CheckError("NVMe physical-controller backing cannot be established for log safety")
                    result.add("nvme-controller:" + str(controllers[0]))
        visiting.remove(number)
        cache[number] = set(result)
        return cache[number]

    try:
        return walk(major_minor)
    except (OSError, RuntimeError, ValueError) as exc:
        raise runtime_errors.CheckError("Cannot complete log block backing inspection: %s" % exc)


def _log_target_backing(device, sys_root):
    generic = (getattr(device, "peripheral", "disk") == "generic"
               or bool(getattr(device, "sg", "")) and device.sg == device.path)
    if not generic:
        node = _log_block_node(getattr(device, "major_minor", ""), sys_root)
        if getattr(device, "sys_path", "") and node != Path(device.sys_path).resolve():
            raise runtime_errors.CheckError("Selected disk identity changed before log creation")
        return _log_block_backing(device.major_minor, sys_root)
    root = Path(sys_root).resolve()
    number = getattr(device, "major_minor", "")
    if not re.fullmatch(r"[0-9]{1,10}:[0-9]{1,10}", number):
        raise runtime_errors.CheckError("Generic disk has no valid character-device mapping for log safety")
    try:
        endpoint = (root / "dev" / "char" / number).resolve(strict=True)
        endpoint.relative_to(root / "devices")
        if _log_read_kernel(endpoint / "dev", 4096).strip() != number:
            raise runtime_errors.CheckError("Generic disk identity changed before log creation")
        scsi = (endpoint / "device").resolve(strict=True)
        scsi.relative_to(root / "devices")
        if not getattr(device, "sys_path", "") or scsi != Path(device.sys_path).resolve():
            raise runtime_errors.CheckError("Generic disk SCSI mapping changed before log creation")
        children = _log_entries(scsi / "block")
        if not children:
            raise runtime_errors.CheckError("Generic disk has no exposed block endpoint; disk-backed log independence is unproved")
        result = set()
        for name in children:
            node = (scsi / "block" / name).resolve(strict=True)
            child_number = _log_read_kernel(node / "dev", 4096).strip()
            if node != _log_block_node(child_number, root):
                raise runtime_errors.CheckError("Generic-to-block mapping changed before log creation")
            result.update(_log_block_backing(child_number, root))
        return result
    except (OSError, RuntimeError, ValueError) as exc:
        raise runtime_errors.CheckError("Generic disk backing cannot be proved for this log destination: %s" % exc)


def _log_ext_journal_backing(filesystem_number, sys_root, proc_root):
    """Conservatively include every visible JBD2 journal, including externals.

    ext4 mountinfo omits the external-journal device. A named internal journal
    can be mapped through its '-<inode>' suffix; an external journal uses only
    the device name. Unknown/ambiguous entries are a hold, never ignored.
    """
    root = Path(sys_root).resolve()
    filesystem_node = _log_block_node(filesystem_number, root)
    task = _log_optional_kernel(root / "fs" / "ext4" / filesystem_node.name / "journal_task")
    if task == "<none>":
        return set()
    if task is not None and not re.fullmatch(r"[1-9][0-9]*", task):
        raise runtime_errors.CheckError("Log filesystem journal status is not established")
    directory = Path(proc_root) / "fs" / "jbd2"

    def snapshot():
        journals = _log_entries(directory)
        if not journals:
            raise runtime_errors.CheckError("No visible JBD2 journal evidence for the log filesystem")
        # Resolve only the exact external names and possible internal
        # <disk>-<inode> owners. A neighbour may vanish between readdir and
        # readlink. Never use a vanished name as proof of a journal owner.
        names = set(journals)
        for journal in journals:
            name, dash, suffix = journal.rpartition("-")
            if dash and suffix.isdigit():
                names.add(name)
        owners = {}
        for number in _log_entries(root / "dev" / "block"):
            try:
                name = Path(os.readlink(root / "dev" / "block" / number)).name
            except FileNotFoundError:
                continue
            except OSError as exc:
                raise runtime_errors.CheckError("Cannot resolve journal device link: %s" % exc) from exc
            if name in names:
                node = _log_block_node(number, root)
                if node.name != name or name in owners:
                    raise runtime_errors.CheckError("Ambiguous journal backing identity: " + name)
                owners[name] = number
        result = {}
        for journal in journals:
            name, dash, suffix = journal.rpartition("-")
            candidates = [owners[journal]] if journal in owners else []
            if dash and suffix.isdigit() and name in owners:
                candidates.append(owners[name])
            if len(candidates) != 1:
                raise runtime_errors.CheckError("JBD2 journal backing is unresolved or ambiguous: " + journal)
            owner = candidates[0]
            result[journal] = (owner, _log_block_backing(owner, root))
        return result

    # Require a stable pair. A changed pair can settle on the next sample,
    # including an external journal that has just appeared on the target.
    before = snapshot()
    for _ in range(2):
        after = snapshot()
        if (before == after and sorted(after) == _log_entries(directory)
                and _log_block_node(filesystem_number, root) == filesystem_node
                and _log_optional_kernel(root / "fs" / "ext4" / filesystem_node.name / "journal_task") == task):
            return set().union(*(physical for _, physical in after.values()))
        before = after
    raise runtime_errors.CheckError("JBD2 journal backing changed during verification")


def visible_host_use(device, sys_root="/sys", proc_root="/proc"):
    """Bounded independent mount explanation; deeper admission remains mandatory."""
    result = []
    try:
        target = _log_target_backing(device, sys_root)
        mounts = _log_mount_records(_log_read_kernel(Path(proc_root) / "self/mountinfo", 4 * 1024 * 1024))
    except (runtime_errors.CheckError, OSError, ValueError):
        return ()
    for record in mounts.values():
        try:
            if not record["major_minor"].startswith("0:") and target.intersection(
                    _log_block_backing(record["major_minor"], sys_root)):
                result.append(record["mountpoint"])
        except (runtime_errors.CheckError, OSError, ValueError):
            continue  # Unknown is still checked by the independent admission owner.
    try:
        lines = _log_read_kernel(Path(proc_root) / "swaps", 1024 * 1024).splitlines()
        for line in lines[1:]:
            fields = line.split()
            if len(fields) != 5:
                continue
            path = _log_unescape_mount(fields[0])
            info = os.stat(path)
            number = info.st_rdev if stat.S_ISBLK(info.st_mode) else info.st_dev
            if target.intersection(_log_block_backing("%d:%d" % (os.major(number), os.minor(number)), sys_root)):
                result.append("active swap")
    except (runtime_errors.CheckError, OSError, ValueError):
        pass
    return tuple(sorted(set(result), key=lambda p: (p not in ("/", "/boot", "/boot/efi", "active swap"), p)))


def host_use_explanation(roles):
    if not roles:
        return ""
    system = any(role in ("/", "/boot", "/boot/efi") for role in roles)
    return ("Protected system disk" if system else "Active host storage") + " — " + ", ".join(roles) + (
        ". Moving the log cannot make this disk eligible for destructive work.")


def log_directory_guard(parent_fd, parent_stat, device, simulated=False,
                        sys_root="/sys", proc_root="/proc"):
    """Reject a log destination that can write to the selected physical disk.

    Call before file creation and again before preflight/target reselection.
    The held FD and its mount ID establish the actual filesystem, including bind
    mounts. Unresolved backing is a hold. Simulations only bypass real topology.
    Results describe the checked mount; tmpfs/ramfs logs are volatile.
    """
    try:
        actual = os.fstat(parent_fd)
    except OSError as exc:
        raise runtime_errors.CheckError("Cannot inspect held log directory: %s" % exc)
    if (not stat.S_ISDIR(actual.st_mode) or not stat.S_ISDIR(parent_stat.st_mode)
            or (actual.st_dev, actual.st_ino) != (parent_stat.st_dev, parent_stat.st_ino)):
        raise runtime_errors.CheckError("Held log destination is not the verified directory")
    if simulated:
        return {"fstype": "simulation", "volatile": False, "backing": ()}
    record = _log_fd_mount(parent_fd, actual, proc_root)
    fs = record["fstype"]
    if os.major(actual.st_dev) == 0:
        if fs not in ("tmpfs", "ramfs"):
            raise runtime_errors.CheckError("Log filesystem %s has unresolved backing; use an independent local disk or tmpfs" % fs)
        return {"fstype": fs, "volatile": True, "backing": (), "mount_id": record["mount_id"]}
    if fs not in ("ext2", "ext3", "ext4", "xfs", "vfat", "msdos", "exfat", "ntfs3"):
        raise runtime_errors.CheckError("Log filesystem %s is not supported by the backing safety check" % fs)
    external_keys = {"logdev", "rtdev", "journal_dev", "journal_path"}
    if any(option.split("=", 1)[0] in external_keys for option in record["options"]):
        raise runtime_errors.CheckError("Log filesystem declares an external journal/log/realtime device; select another destination")
    target = _log_target_backing(device, sys_root) if device is not None else set()
    backing = _log_block_backing(record["major_minor"], sys_root)
    if fs in ("ext3", "ext4"):
        backing.update(_log_ext_journal_backing(record["major_minor"], sys_root, proc_root))
    if not backing or device is not None and not target:
        raise runtime_errors.CheckError("Physical backing of the log destination and selected disk was not established")
    if target.intersection(backing):
        roles = visible_host_use(device, sys_root, proc_root)
        explanation = host_use_explanation(roles)
        raise runtime_errors.CheckError((explanation + " " if explanation else "") +
            "Log destination shares physical backing with the selected test disk; choose another disk")
    # Re-read mount association after topology inspection. An unmount/overmount
    # must not turn a previous successful lookup into permission to create.
    again = _log_fd_mount(parent_fd, os.fstat(parent_fd), proc_root)
    if again != record:
        raise runtime_errors.CheckError("Log mount changed during its safety check")
    return {"fstype": fs, "volatile": False, "backing": tuple(sorted(backing)),
            "mount_id": record["mount_id"], "protected_before_target": device is None}


def target_free_log_directory_guard(parent_fd, parent_stat, *, proc_root="/proc"):
    """Authenticate an ordinary log destination for an immutable target-free route.

    A doctor/catalog/config command cannot select a disk or enter a procedure.
    Its destination still uses held no-follow descriptors, verified account,
    private permissions and sync. Unlike a later target-capable session, no
    physical target/backing comparison exists or can be credited.
    """
    actual = os.fstat(parent_fd)
    if (not stat.S_ISDIR(actual.st_mode) or not stat.S_ISDIR(parent_stat.st_mode) or
            (actual.st_dev, actual.st_ino) != (parent_stat.st_dev, parent_stat.st_ino)):
        raise runtime_errors.CheckError("Target-free log directory is not the verified held directory")
    record = _log_fd_mount(parent_fd, actual, proc_root)
    return {"fstype": record["fstype"], "volatile": record["fstype"] in ("tmpfs", "ramfs"),
            "mount_id": record["mount_id"], "target_free": True, "backing": None,
            "protected_before_target": False,
            "scope": "target-free invocation; no physical-target separation claimed"}



def describe_checked_backing(observation):
    """Summarize the actual scope of a successful backing observation."""
    filesystem = observation.get("fstype", "unknown")
    if filesystem == "simulation":
        return "Synthetic target only; no physical backing comparison"
    if observation.get("target_free"):
        return filesystem + "; target-free, no physical target comparison"
    if observation.get("volatile"):
        return filesystem + "; volatile memory, no persistent backing"
    if observation.get("protected_before_target"):
        return filesystem + "; local backing established; selected-target comparison pending"
    if observation.get("backing"):
        return filesystem + "; checked physical backing separate from the selected target"
    return filesystem + "; no additional physical backing claim"

def verified_log_owner(parent_stat, environ=None, euid=None, pwd_lookup=None):
    """Return a strictly verified sudo caller owner; otherwise retain EUID owner.

    This does not grant permission or validate a directory path. EvidenceLog
    applies the result only to its newly and exclusively created regular file.
    """
    if euid is None:
        euid = os.geteuid()
    if euid != 0:
        return None
    environ = os.environ if environ is None else environ
    uid_text, gid_text, user = (environ.get(key, "") for key in ("SUDO_UID", "SUDO_GID", "SUDO_USER"))
    if (not isinstance(uid_text, str) or not isinstance(gid_text, str)
            or not re.fullmatch(r"[0-9]{1,10}", uid_text)
            or not re.fullmatch(r"[0-9]{1,10}", gid_text)
            or not isinstance(user, str) or not user):
        return None
    uid, gid = int(uid_text), int(gid_text)
    if not (0 < uid < 2 ** 32 - 1 and 0 < gid < 2 ** 32 - 1) or parent_stat.st_uid != uid:
        return None
    if pwd_lookup is None:
        import pwd
        pwd_lookup = pwd.getpwuid
    try:
        account = pwd_lookup(uid)
    except (KeyError, OSError, OverflowError, ValueError):
        return None
    if account.pw_uid != uid or account.pw_gid != gid or account.pw_name != user:
        return None
    return uid, gid


def verify_selected_log_backing(ui, device, simulated=False):
    """Selection can be rejected while a healthy invocation journal stays open."""
    internal = getattr(ui, 'internal_log', None)
    if internal is not None and (not internal.active or internal.failed):
        raise runtime_errors.CheckError('Required internal Debug journal is not available before target selection')
    for log in recording.active(ui):
        log.validate_location(lambda fd, info: log_directory_guard(fd, info, device, simulated=simulated), selecting=True)


def checkpoint_log(ui, device=None, runner=None):
    try:
        internal = getattr(ui, 'internal_log', None)
        if recording.failed(ui) or internal is not None and not internal.active:
            raise runtime_errors.CheckError('An attached required evidence destination is unavailable')
        for log in recording.active(ui):
            if device is not None:
                if runner is not None and runner.simulated is True:
                    log.verify_simulated_location()
                else:
                    # Current physical topology requires the live device
                    # binding. A long-lived writer cannot supply this.
                    log.validate_location(lambda fd, st: log_directory_guard(fd, st, device, simulated=False))
            log.checkpoint()
    except (runtime_errors.CheckError, OSError, ValueError) as exc:
        ui.log_failed = True
        ui.output_failed = True
        ui._fallback("AUDIT LOG FAILED: " + str(exc) + "; no later native command is permitted.\n")
        raise runtime_errors.CheckError("Evidence log checkpoint/location failed: " + str(exc)) from exc
