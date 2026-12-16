"""Shared host model fixtures. Test cases own the expected outcomes."""
import copy
import io
import json
from disktest import command_builders
from disktest import command_runner
from disktest import constants
from disktest import execution_flow
from disktest import models
from disktest import runtime_errors
from disktest import terminal_ui


def disk(**changes):
    fields = dict(path="/dev/FAKE-DO-NOT-OPEN", kname="FAKE-DO-NOT-OPEN", major_minor="240:0",
                  sys_path="/sys/FAKE-NONEXISTENT", vendor="TEST", model="Model A", serial="SNA",
                  wwn="5000000000000001", protocol="ata", transport="sata", media="hdd",
                  logical=512, physical=4096, size=64 * constants.MIB + 4096, diskseq="7", smart_type="ata",
                  selftest_supported=False,  # Host-I/O model intentionally has no firmware-test backend.
                  health={"passed": True, "attributes": {"5": 0, "197": 0, "198": 0, "199": 0}})
    fields.update(changes)
    return models.Device(**fields)

class ModelRunner(command_runner.Runner):
    simulated = True

    def __init__(self, device, fault=""):
        super().__init__(terminal_ui.UI("never", io.StringIO()))
        self.device = device
        self.fault = fault
        self.available_tools = None

    def available(self, name):
        return self.available_tools is None or name in self.available_tools

    def run(self, argv, timeout=0, display=True, announce=True):
        argv = list(argv)
        self.history.append(argv)
        provenance = self.command_started(argv)
        output, error, status = "", "", 0
        command = argv[0]
        if command == "fio" and "--version" in argv:
            output = "fio-3.39\n"
        elif command == "fio":
            args = dict(item[2:].split("=", 1) for item in argv[1:] if item.startswith("--") and "=" in item)
            length = int(args["size"])
            read_bytes = length
            write_bytes = length if args["rw"] == "write" else 0
            job = {"error": 0, "read": {"io_bytes": read_bytes}, "write": {"io_bytes": write_bytes}}
            if self.fault == "short-fio":
                job["read"]["io_bytes"] -= self.device.logical
            elif self.fault == "missing-fio-counter":
                del job["read"]["io_bytes"]
            elif self.fault == "error-with-zero-exit":
                job["error"] = 84
            elif self.fault == "float-fio-counter":
                job["read"]["io_bytes"] = float(length) + 0.5
            elif self.fault == "zero-write-counter":
                job["write"]["io_bytes"] = 0
            elif self.fault == "boolean-fio-zero":
                job["write"]["io_bytes"] = False
            output = json.dumps({"jobs": [job]})
        elif command == "dd":
            length = int(next(arg.split("=", 1)[1] for arg in argv if arg.startswith("count=")))
            if self.fault == "short-dd":
                length -= self.device.logical
            if self.fault != "missing-dd-count":
                error = "%s bytes (synthetic) copied, 1 s, synthetic-rate\n" % length
        elif command == "parted" and "mkpart" in argv:
            start = int(argv[-2][:-1])
            length = int(argv[-1][:-1]) - start + 1
            if self.fault == "wrong-partition-range":
                length -= self.device.logical
            self.device.children = [models.Child(self.device.path + "1", "240:1", start, length)]
        elif command == "parted" and self.fault == "partition-write-fault":
            status, error = 1, "Partition label may be partially updated; I/O error\n"
        elif command == "lsblk":
            d = self.device
            output = json.dumps({"blockdevices": [{"name": d.path, "maj:min": d.major_minor,
                "type": "disk", "size": d.size, "log-sec": d.logical, "phy-sec": d.physical,
                "children": [{"name": child.path, "maj:min": child.major_minor,
                              "type": "part", "size": child.size,
                              "start": child.start // 512} for child in d.children]}]})
        elif command == "wipefs" and "--all" in argv and argv[-1] == self.device.path:
            if self.fault != "lingering-partition":
                self.device.children = []
        elif command == "wipefs" and "--json" in argv:
            output = json.dumps({"signatures": [{"type": "gpt"}] if self.fault == "lingering-signature" else []})
        elif command == "e2fsck" and self.fault == "filesystem-fault":
            status, error = 4, "Filesystem errors remain uncorrected.\n"
        elif command == "blkdiscard" and self.fault == "discard-fault":
            status, error = 1, "Operation not supported\n"
        elif command == "hdparm" and self.fault == "diagnostic-fault":
            status, error = 1, "transport command failed\n"
        result = models.CommandResult(argv, status, output, error, 0.001)
        if command == "dd" and self.fault == "interrupted-dd":
            result.interrupted = True
        if command == "fio" and self.fault == "truncated-fio" and "--version" not in argv:
            result.truncated = True
        return self.command_finished(result, provenance)

class ModelProbe:
    def __init__(self, device, runner):
        self.device, self.runner = device, runner
        self.last_smart = {}
        self.last_smart_recovered = []
        self.checks = 0
        self.smart_issues = []
        self.smart_object = {
            "device": {"protocol": device.protocol.upper()},
            "serial_number": device.serial, "model_name": device.model,
            "smart_status": {"passed": True},
            "ata_smart_attributes": {"table": [
                {"id": int(number), "raw": {"value": value}}
                for number, value in device.health.get("attributes", {}).items()]},
            "ata_smart_data": {"self_test": {"status": {"value": 0}}},
        }

    def revalidate(self, expected):
        self.checks += 1
        if self.runner.fault == "identity-change" and self.checks > 2:
            raise runtime_errors.CheckError("Physical identity changed during run")
        # Match native revalidation: topology is not proof of fresh health.
        self.capture_smart(self.smart_object)
        return self.device

    def discover(self, reference, verbose=True):
        # Discovery performs a distinct health read before the final sample.
        self.capture_smart(self.smart_object)
        return self.device

    def smart(self, device, announce=True):
        return self.capture_smart(self.smart_object)

    def capture_smart(self, value, issues=None):
        # Explicit synthetic command provenance keeps this independent model
        # on the same evidence boundary as native and demonstration runners.
        obj = copy.deepcopy(value)
        argv = command_builders.smart_command(self.device)
        self.runner.history.append(argv)
        self.runner.set_target_context(self.device)
        previous, self.runner.simulated = self.runner.simulated, True
        try:
            start = self.runner.command_started(argv)
            self.last_smart_result = self.runner.command_finished(
                models.CommandResult(argv, 0, json.dumps(obj), elapsed=0.001), start)
        finally:
            self.runner.simulated = previous
        obj["_disktest_observation"] = self.runner.observation_record(self.last_smart_result)
        self.last_smart = obj
        self.last_smart_issues = self.smart_issues[:] if issues is None else list(issues)
        return obj, self.last_smart_issues

    def capture_device(self, current):
        """Represent a revalidation fixture's fresh thermal SMART observation."""
        obj = copy.deepcopy(self.smart_object)
        obj["temperature"] = {"current": current.health.get("temperature")}
        obj["smart_status"] = {"passed": current.health.get("passed")}
        self.capture_smart(obj)
        return current

def execution(profile="read", fault="", device=None, **settings):
    device = device or disk()
    runner = ModelRunner(device, fault)
    probe = ModelProbe(device, runner)
    config = models.Config(platform="generic-linux", profile=profile, job_check="yes", simulate="independent-unit-model", self_test="none",
                       allow_destructive=True, yes=True, scratch_bytes=32 * constants.MIB, sample_bytes=constants.MIB,
                       **settings)
    return execution_flow.Execution(device, config, runner, probe), runner, probe


def comparison_execution(size, fault=""):
    """Run the simulated zero and both barriers before testing readback."""
    from unittest.mock import patch
    flow, runner, _ = execution("hdd", fault, disk(size=size), full_compare=True)
    stages = {step.key: step for step in flow.plan}
    flow.active_step = stages["zero"]
    flow.evidence.begin_obligation("zero", flow.range_scope(), 0, size)
    # Use one synthetic extent even for the >2**53 counter fixture. The
    # runner still owns the receipts and the ledger validates their scope.
    with patch.object(flow, "surface_checkpoints", return_value=((0, size),)):
        flow.zero()
    flow.active_step = stages["compare"]
    flow.evidence.begin_obligation("compare", flow.range_scope(), 0, size)
    return flow, runner
