#!/usr/bin/env python3
"""Exercise the release formats in an identified Linux userspace, with synthetic targets only."""
import argparse
import base64
import hashlib
import io
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import stat
import sys
import tempfile
import zipfile
import zlib


# The container runs /qualify.py with -I -S. Load the exact read-only
# catalog mount by path when the normal host-side module import is unavailable.
try:
    from validation_lanes import LINUX_IMAGES as IMAGES, linux_images, REDUCED_FIO_LANES, REDUCED_EXT4_LANES
except ModuleNotFoundError as exc:
    if exc.name != "validation_lanes":
        raise
    import importlib.util
    spec = importlib.util.spec_from_file_location("validation_lanes",
                                                  Path(__file__).with_name("validation_lanes.py"))
    catalog = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(catalog)
    IMAGES, linux_images = catalog.LINUX_IMAGES, catalog.linux_images
    REDUCED_FIO_LANES, REDUCED_EXT4_LANES = catalog.REDUCED_FIO_LANES, catalog.REDUCED_EXT4_LANES
RESCUE_SHA256 = "b71b98ba6b92145524cb1a72206b9888a59861ad6fb05d127faf618ca0136891"


def command(argv):
    result = subprocess.run([str(value) for value in argv], stdin=subprocess.DEVNULL,
                            stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=120, text=True,
                            env={**os.environ, "LC_ALL": "C", "LANG": "C"})
    if result.returncode:
        raise ValueError("Command failed (%s): %s\n%s\n%s" %
                         (result.returncode, argv, result.stdout[-1200:], result.stderr[-1200:]))
    return result.stdout


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def verified_chunk(payload):
    """Independent bounded decoder for current and historical qualification inputs."""
    data = payload["data"]
    size = payload["bytes"]
    encoding = payload.get("encoding")
    if (type(size) is not int or not 0 <= size <= 65536 or not isinstance(data, str) or len(data) > 87384
            or encoding not in ("base64", "zlib+base64")):
        raise ValueError("Invalid native chunk envelope")
    raw = base64.b64decode(data, validate=True)
    if encoding == "zlib+base64":
        reader = zlib.decompressobj()
        try:
            raw = reader.decompress(raw, 65537)
        except zlib.error as exc:
            raise ValueError("Compressed native chunk is corrupt") from exc
        if reader.unused_data or reader.unconsumed_tail or not reader.eof:
            raise ValueError("Invalid compressed stream boundary")
    if len(raw) != size:
        raise ValueError("Incorrect native chunk length")
    return raw


def verify_journal(path):
    """Verify immutable event sequence and independently reconstruct observed streams."""
    rows = [json.loads(line) for line in path.read_text().splitlines()]
    if not rows or rows[-1]["kind"] != "journal.close":
        raise ValueError("Incomplete invocation journal")
    sequences = [row["sequence"] for row in rows]
    if sequences != list(range(sequences[0], sequences[0] + len(rows))):
        raise ValueError("Incomplete or duplicated journal sequence")
    streams = {}
    for row in rows:
        if row["kind"] == "command.start":
            for stream in ("stdout", "stderr"):
                streams[(row["command_id"], stream)] = (0, hashlib.sha256())
        elif row["kind"] == "command.output":
            payload = row["payload"]
            key = (row["command_id"], payload["stream"])
            count, digest = streams[key]
            data = verified_chunk(payload)
            if payload["offset"] != count or payload["bytes"] != len(data):
                raise ValueError("Native byte stream has a gap")
            digest.update(data)
            streams[key] = (count + len(data), digest)
        elif row["kind"] == "command.stream_close":
            payload = row["payload"]
            count, digest = streams.pop((row["command_id"], payload["stream"]))
            if not payload["observed_eof"] or payload["bytes"] != count or payload["sha256"] != digest.hexdigest():
                raise ValueError("Native stream closure is incomplete")
    if streams:
        raise ValueError("Unsettled native stream")
    return {"events": len(rows), "sha256": sha(path), "status": "passed"}


def native_file_smoke(source, root, lane=None):
    """Actual code-owned command builders, confined to one disposable regular file."""
    sys.path.insert(0, str(source / "source"))
    from disktest import command_builders, constants, models
    target = root / "native-check.img"
    size = 32 * 1024 * 1024
    target.write_bytes(b"\xa5" * size)

    def available(name):
        return shutil.which(name, path=constants.SAFE_PATH)
    def checked(argv):
        info = target.lstat()
        if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1 or target.parent != root:
            raise ValueError("Native test file is outside its owned disposable scope")
        executable = available(argv[0])
        if not executable:
            raise ValueError("Required regular-file utility is unavailable: " + argv[0])
        return subprocess.run([executable] + argv[1:], stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                              stderr=subprocess.PIPE, timeout=90, text=True,
                              env={**os.environ, "LC_ALL": "C", "LANG": "C"})

    zero = checked(command_builders.zero_command(str(target), size))
    if zero.returncode or target.stat().st_size != size or target.read_bytes() != b"\0" * size:
        raise ValueError("Exact regular-file zero write failed: " + zero.stderr[-1000:])
    result = {"zero": {"status": "passed", "bytes": size}}
    read = checked(command_builders.read_command(str(target), size))
    counts = re.findall(r"(\d+) bytes", read.stderr)
    if read.returncode or not counts or int(counts[-1]) != size:
        raise ValueError("Exact regular-file direct read failed: " + read.stderr[-1000:])
    result["read"] = {"status": "passed", "bytes": size}
    if available("fio"):
        version = command([available("fio"), "--version"]).strip()
        if not version.startswith("fio-"):
            raise ValueError("The fio executable is not the Flexible I/O Tester")
        device = models.Device(path=str(target), logical=512, physical=512, size=size)
        transferred = 0
        for argv, length in command_builders.fio_commands(device, str(target), 0, size, "read"):
            reply = checked(argv)
            if reply.returncode:
                raise ValueError("Regular-file fio sync read failed: " + reply.stderr[-1000:])
            transferred += command_builders.fio_coverage(json.loads(reply.stdout), length, "read")[0]
        if transferred != size:
            raise ValueError("The fio read did not cover the whole fixture")
        result["fio"] = {"status": "passed", "bytes": size, "version": version}
    else:
        result["fio"] = {"status": "unavailable", "reason": "fio absent from the extracted userspace"}
    # Use the same reviewed mkfs alternatives as the real procedure. A UBI
    # userspace may not redistribute either filesystem utility; preserve that
    # actual capability gap instead of crediting an unperformed native test.
    mkfs_backend = "mkfs.ext4" if available("mkfs.ext4") else "mke2fs" if available("mke2fs") else None
    missing = ([] if mkfs_backend else ["mkfs.ext4", "mke2fs"]) + [
        name for name in ("e2fsck", "wipefs") if not available(name)]
    if missing:
        if lane not in REDUCED_EXT4_LANES:
            raise ValueError("Required regular-file ext4 utilities unavailable: " + ", ".join(missing))
        from disktest import capabilities, command_runner, plan_model, simulation, terminal_ui
        # Actual installed tool availability; only version/capability queries,
        # on an in-memory synthetic device with no approval or real access.
        device = simulation.simulated_device("sata-hdd")
        config = models.Config(simulate="sata-hdd")
        runner = command_runner.Runner(terminal_ui.UI("never", io.StringIO()))
        capabilities.snapshot_tool_availability(config, device, runner)
        if any(config.tool_snapshot.get(name) is not False for name in missing):
            raise ValueError("Missing ext4 tool contradicts actual planner capability observation")
        policy = plan_model.derive_policy(device, config)
        plan = plan_model.build_plan(device, config, policy)
        unsafe = [step.key for step in plan if step.state == "ON" and
                  set(missing).intersection(plan_model.operation_tools(device, config, step.key))]
        if unsafe:
            raise ValueError("Planner enabled unavailable dependent operations: " + str(unsafe))
        result["ext4"] = {"status": "unavailable", "missing_tools": missing,
                          "reason": "Required ext4 utilities absent in prepared UBI userspace",
                          "synthetic_planner_negative": {"status": "passed", "enabled_missing_operations": unsafe,
                                                         "target_accessed": False}}
        target.unlink()
        return result
    # A force flag is needed only for this ordinary regular-file filesystem
    # fixture. This is not the appliance's block-device procedure.
    mkfs = command_builders.mkfs_command(str(target), models.Config(command_backends={"mkfs": mkfs_backend}))
    made = checked(mkfs[:1] + ["-F"] + mkfs[1:])
    fsck = checked(command_builders.fsck_command(str(target)))
    signature = checked(["wipefs", "--no-act", "--json", str(target)])
    if made.returncode or fsck.returncode or signature.returncode:
        raise ValueError("Regular-file ext4/signature verification failed")
    types = {row.get("type") for row in json.loads(signature.stdout).get("signatures", [])}
    if "ext4" not in types:
        raise ValueError("The created ext4 signature was not independently reported")
    result["ext4"] = {"status": "passed", "signature": "ext4", "fsck_status": fsck.returncode}
    target.unlink()
    return result


def qualify(assets, lane, image_id):
    manifest = json.loads((assets / "DELIVERY_MANIFEST.json").read_text())
    for name, info in manifest["files"].items():
        if Path(name).name != name or sha(assets / name) != info["sha256"]:
            raise ValueError("Delivery bytes differ: " + name)
    version = manifest["version"]
    # Extract to an owned directory, independent of the host bind mount's UID.
    with tempfile.TemporaryDirectory(prefix="disktest-linux-") as tmp:
        root = Path(tmp)
        with zipfile.ZipFile(assets / manifest["formats"]["installable" if manifest.get("schema", 1) == 2 else "source"]) as archive:
            archive.extractall(root)
        source = root / ("DiskTest-" + version + "-python")
        portable = root / "DiskTest.pyz"
        shutil.copyfile(assets / manifest["formats"]["pyz"], portable)
        python = [sys.executable, "-I", "-S", "-B"]
        prefix = root / "installed command"
        install = python + [source / "install.py", "--source", source, "--prefix", prefix]
        command(install)
        if prefix.exists():
            raise ValueError("The install preview wrote to its prefix")
        command(install + ["--apply"])
        routes = {}
        for route, entry in (("source", python + [source / "run.py"]),
                             ("pyz", python + [portable]), ("managed", [prefix / "bin/disktest"])):
            reported = command(entry + ["--version"]).strip()
            if reported != "disktest " + version:
                raise ValueError("Version mismatch for " + route + ": " + reported)
            inspection = command(entry + ["inspect", "--simulate", "sata-ssd", "--yes", "--no-log", "--color", "never"])
            if "No qualification workload was started" not in " ".join(inspection.split()):
                raise ValueError("Incomplete synthetic inspection for " + route)
            journal = root / (route + ".jsonl")
            command(entry + ["inspect", "--simulate", "sata-ssd", "--yes", "--color", "never",
                             "--log-level", "debug", "--log", journal])
            routes[route] = {"version": reported, "synthetic_inspection": "passed", "journal": verify_journal(journal)}
        doctor = json.loads(command(python + [portable, "--doctor-json", "--no-log"]))
        if doctor["target_accessed"] or doctor["hardware_qualification_performed"]:
            raise ValueError("Host inventory scope changed")
        with tempfile.TemporaryDirectory(prefix="disktest-volatile-", dir="/dev/shm") as volatile:
            real_log = Path(volatile) / "doctor.jsonl"
            logged_doctor = json.loads(command(python + [portable, "doctor", "--json", "--log-level", "debug", "--log", real_log]))
            if logged_doctor["target_accessed"] or logged_doctor["hardware_qualification_performed"]:
                raise ValueError("Target-free real log setup accessed a target")
            volatile_journal = verify_journal(real_log)
        native = native_file_smoke(source, root, lane)
        command(python + [source / "install.py", "uninstall", "--prefix", prefix, "--apply"])
        if (prefix / "bin/disktest").exists():
            raise ValueError("Uninstall retained the managed entry")
    return {"lane": lane, "image": IMAGES[lane], "image_identity": image_id,
            "commit": manifest["commit"], "runtime_tree_sha256": manifest["runtime_tree_sha256"],
            "version": version, "status": "passed", "routes": routes, "install_preview_apply_remove": True,
            "os_release": Path("/etc/os-release").read_text(), "doctor": doctor,
            "native_regular_files": native, "volatile_journal": volatile_journal,
            "scope": "Linux userspace under the runner kernel; no physical device or boot qualification"}


def verify(matrix, manifest):
    if set(matrix) != set(linux_images(manifest["version"])):
        raise ValueError("Incomplete named Linux environment evidence")
    for lane, row in matrix.items():
        identity = row.get("image_identity", "")
        routes = row.get("routes", {})
        doctor = row.get("doctor", {})
        native = row.get("native_regular_files", {})
        tool_status = {tool.get("name"): tool.get("status") for tool in doctor.get("tools", [])
                       if isinstance(tool, dict)}
        ext4 = native.get("ext4", {})
        ext4_ok = (ext4.get("status") == "passed" and ext4.get("signature") == "ext4" and
                   ext4.get("fsck_status") == 0 and ext4.get("backend", "mkfs.ext4") in ("mkfs.ext4", "mke2fs"))
        if not ext4_ok and lane in REDUCED_EXT4_LANES and ext4.get("status") == "unavailable":
            missing = ext4.get("missing_tools")
            negative = ext4.get("synthetic_planner_negative", {})
            ext4_ok = (isinstance(missing, list) and bool(missing) and
                       len(set(missing)) == len(missing) and
                       set(missing) <= {"mkfs.ext4", "mke2fs", "e2fsck", "wipefs"} and
                       ({"mkfs.ext4", "mke2fs"} <= set(missing) or
                        bool({"e2fsck", "wipefs"} & set(missing))) and
                       all(tool_status.get(tool) == "missing" for tool in missing) and bool(ext4.get("reason")) and
                       negative == {"status": "passed", "enabled_missing_operations": [], "target_accessed": False})
        def journal_bound(value):
            return (isinstance(value, dict) and value.get("status") == "passed"
                    and type(value.get("events")) is int and value["events"] > 0
                    and re.fullmatch(r"[0-9a-f]{64}", value.get("sha256", "")) is not None)
        required = (row.get("lane") == lane, row.get("image") == IMAGES[lane],
                    re.fullmatch(r"sha256:[0-9a-f]{64}", identity) is not None,
                    lane != "systemrescue" or identity == "sha256:" + RESCUE_SHA256,
                    all(row.get(key) == manifest[key] for key in ("commit", "runtime_tree_sha256", "version")),
                    row.get("status") == "passed", row.get("install_preview_apply_remove") is True,
                    bool(row.get("os_release")), set(routes) == {"source", "pyz", "managed"},
                    all(x.get("version") == "disktest " + manifest["version"] and
                        x.get("synthetic_inspection") == "passed" and journal_bound(x.get("journal"))
                        for x in routes.values()), journal_bound(row.get("volatile_journal")),
                    set(native) == {"zero", "read", "fio", "ext4"},
                    all(native.get(key, {}).get("status") == "passed" and
                        native[key].get("bytes") == 32 * 1024 * 1024 for key in ("zero", "read")),
                    ext4_ok,
                    (native.get("fio", {}).get("status") == "passed" and
                     native["fio"].get("bytes") == 32 * 1024 * 1024 and str(native["fio"].get("version", "")).startswith("fio-")
                     or lane in REDUCED_FIO_LANES and native.get("fio", {}).get("status") == "unavailable" and bool(native["fio"].get("reason"))),
                    doctor.get("target_accessed") is False,
                    doctor.get("hardware_qualification_performed") is False,
                    doctor.get("operation_authorization") is False, bool(doctor.get("tools")))
        if not all(required):
            raise ValueError("Unbound or incomplete Linux environment evidence: " + lane)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--assets", type=Path, required=True)
    parser.add_argument("--lane", choices=sorted(IMAGES), required=True)
    parser.add_argument("--image-identity", required=True)
    args = parser.parse_args()
    print(json.dumps(qualify(args.assets, args.lane, args.image_identity), sort_keys=True, indent=2))
