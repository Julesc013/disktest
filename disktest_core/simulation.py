"""Synthetic device and command backend for software validation."""
import copy
import datetime
import json
import shlex
from pathlib import Path

from . import admission
from . import admission_codes
from . import command_contracts
from . import command_output
from . import command_runner
from . import constants
from . import control_state
from . import disk_health
from . import linux_discovery
from . import models
from . import operation_catalog
from . import runtime_errors
from . import security as security_module
from . import usage as usage_module


SCENARIOS = {
    "sata-hdd": "512e ATA/SATA HDD; metadata, sample, one full zero write",
    "sas-hdd": "512-byte native SCSI/SAS HDD; native SCSI diagnostics and tests",
    "sata-ssd": "512e SATA SSD; front/tail compare samples and full read",
    "nvme-ssd": "512-byte NVMe namespace, explicit controller/NSID",
    "nvme-4kn": "4096-byte NVMe namespace with exact final-sector coverage",
    "nvme-legacy-dell": "Synthetic Intel-model/Dell-label NVMe SSD; blank vendor, explicit unsupported self-tests",
    "nvme-permission-denied": "Synthetic transcript-shaped NVMe access failure; stop before workload setup",
    "hpe-hdd": "Known HPE OEM model MM2000JEFRC; common sample/metadata checks and full read by default",
    "hpe-ssd": "Healthy HPE SSD using the common verified samples, metadata and full-read procedure",
    "missing-host-tools": "Host transfer tools absent; approved supported extended self-test still runs, without host coverage credit",
    "read-backend-unavailable": "Host read rejected before transfer; retain missing host evidence and run the already reviewed long fallback",
    "emc-520": "EMC/DGC 520-byte generic SCSI endpoint; inventory only",
    "sun-disk": "Embedded SUN OEM model marker; inventory only",
    "usb-limited": "USB bridge with unavailable passthrough; inventory only",
    "medium-error": "Medium error during full-range read/compare; stop and diagnose",
    "crc-error": "ATA interface CRC count increases; review instead of clean PASS",
    "unsupported-selftest": "Drive explicitly lacks self-tests; supported procedure tests remain available",
    "identity-change": "Target instance changes after workload; binding invalidated",
    "discard-error": "Optional SSD discard fails after read; explicit failed stage",
    "cancel": "Interrupted full read/comparison; incomplete, no automatic mutation retry",
    "sata-hdd-1k": "Synthetic Linux-exposed 1024-byte logical HDD",
    "sata-hdd-2k": "Synthetic Linux-exposed 2048-byte logical HDD",
    "sata-8k-physical": "Synthetic ATA HDD with 512-byte logical and 8192-byte physical sectors",
    "nvme-8k": "Synthetic kernel exposes 8192-byte logical NVMe; metadata backend may be unavailable",
    "sas-4kn-pi2": "Synthetic native SCSI 4096-byte data plus separate type-2 protection",
    "scsi-8k-native": "Native 8192-byte SCSI capacity without an ordinary Linux block route",
    "ata-pending": "Unchanged pending sectors are an unacceptable current condition",
    "nvme-worn": "NVMe endurance consumed; useful tests continue but deployment is held",
    "scsi-history": "Unchanged SCSI defect/error history needs acceptance review",
    "async-fallback": "Read-only async initialization rejected; equivalent synchronous read",
    "flush-error": "Full write accepted, persistence barrier fails; no durable-write pass",
    "unknown-media": "Verified synthetic target with unknown rotation/media class; useful read-only fallback",
    "encrypted-layout": "Inactive LUKS container preserved; no metadata/payload/discard, permitted full read",
    "inactive-member": "Inactive non-encrypted RAID metadata; read by default, scoped erasure exception available",
    "sed-locked": "ATA security enabled and locked; never unlock, erase or change keys",
    "missing-metadata-tools": "Partition tool absent; independent full coverage remains available, missing requirement stays open",
    "hpe-unknown-defects": "SCSI SSD optional defect-list query has unknown element count; preserve the evidence gap under common operation gates",
    "other-disk-events": "Other disk UNMAP errors and kernel help text do not become target faults",
    "hot-hdd": "Synthetic HDD at 65C; default observation-only mode completes the full zero write",
    "hot-ssd": "Synthetic SSD at 85C; default observation-only mode completes the full read",
    "nvme-temperature": "Synthetic NVMe with temperature-only critical flag; off mode completes testing but unresolved final health is held",
    "diagnostic-gap": "Synthetic SCSI health assessment unavailable; independent identity, geometry and current idle allow a full read, with scoped host-work exception available",
    "diagnostic-command-gap": "Synthetic unresolved SMART status 4 with independently bound identity and current idle; scoped host-work exception available, final health stays incomplete",
}


def simulated_device(scenario):
    if scenario not in SCENARIOS:
        raise runtime_errors.CheckError("Unknown synthetic scenario: " + scenario)
    nvme = scenario in ("nvme-ssd", "nvme-4kn", "nvme-legacy-dell", "nvme-permission-denied", "nvme-8k", "nvme-worn", "async-fallback", "nvme-temperature")
    scsi = scenario in ("sas-hdd", "emc-520", "sun-disk", "sas-4kn-pi2", "scsi-8k-native", "scsi-history", "hpe-unknown-defects", "hpe-ssd",
                        "diagnostic-gap", "diagnostic-command-gap")
    ssd = nvme or scenario in ("sata-ssd", "discard-error", "medium-error", "cancel", "encrypted-layout", "sed-locked", "hpe-unknown-defects", "hpe-ssd", "read-backend-unavailable", "other-disk-events", "hot-ssd")
    logical = {"nvme-4kn": 4096, "sas-4kn-pi2": 4096, "emc-520": 520, "sata-hdd-1k": 1024,
               "sata-hdd-2k": 2048, "nvme-8k": 8192, "scsi-8k-native": 8192}.get(scenario, 512)
    path = "/dev/nvme7n1" if nvme else "/dev/sg77" if scenario == "emc-520" else "/dev/sdz"
    dev = models.Device(path=path, kname=Path(path).name, major_minor="259:77" if nvme else "8:240",
                 sys_path="/sys/devices/SYNTHETIC/0000:00:07.0/" + Path(path).name,
                 vendor="SIMVENDOR", model="SIMULATED WORKSHOP " + ("SSD" if ssd else "HDD"),
                 serial="SIM-" + scenario.upper(), wwn="sim-wwn-" + scenario,
                 firmware="SIM1", protocol="nvme" if nvme else "scsi" if scsi else "ata",
                 transport="pcie" if nvme else "sas" if scsi else "sata", media="ssd" if ssd else "hdd",
                 rpm=0 if ssd else 7200, logical=logical, physical=max(4096, logical) if not scsi else logical,
                 size=(2 * constants.GIB // logical + 1) * logical,
                 controller="/dev/nvme7" if nvme else "", nsid=1 if nvme else 0,
                 sg="" if nvme else "/dev/sg77", diskseq="7701", selftest_supported=True,
                 usage_checked=True, signature_probe_complete=True)
    if scenario == "hpe-hdd":
        dev.vendor, dev.model = "ATA", "MM2000JEFRC"
    if scenario == "sata-8k-physical":
        dev.physical = 8192
    if scenario in ("hpe-unknown-defects", "hpe-ssd"):
        dev.vendor, dev.model = "HPE", "VO000960JWZJF"
    if scenario == "hpe-unknown-defects":
        dev.telemetry_limitations = ["Optional grown-defect list has an unknown number of elements; no zero count inferred"]
    if scenario == "unknown-media":
        dev.media, dev.rpm = "unknown", None
    if scenario == "encrypted-layout":
        dev.storage_signatures = [{"type": "crypto_LUKS", "path": dev.path, "source": "SYNTHETIC inactive container"}]
    if scenario == "inactive-member":
        dev.storage_signatures = [{"type": "linux_raid_member", "path": dev.path, "source": "SYNTHETIC inactive array member"}]
    if scenario == "sed-locked":
        dev.security = security_module.security_observation({"ata_security": {"state": 7, "enabled": True, "locked": True, "string": "ENABLED, **LOCKED** [SEC4]"}})
        dev.admission_findings = [models.AdmissionFinding("H-SECURITY-LOCKED", "security", "ATA security is enabled and locked; no automatic unlock or erasure", operation_catalog.ACTIVE_OPERATIONS)]
    if scenario == "emc-520":
        dev.vendor, dev.model, dev.peripheral = "DGC", "EMC VNX SIMULATION", "generic"
        dev.reasons.append("Synthetic generic endpoint has no established ordinary block-data target")
    if scenario == "scsi-8k-native":
        dev.path, dev.kname, dev.sg, dev.peripheral = "/dev/sg77", "sg77", "/dev/sg77", "generic"
        dev.reasons.append("Native capacity is not exposed by this simulated Linux SCSI block route")
    if scenario == "sas-4kn-pi2":
        dev.protection = disk_health.protection_observation({"scsi_protection_type": 2, "scsi_protection_interval_bytes_per_lb": 8})
    if scenario == "sun-disk":
        dev.vendor, dev.model = "SEAGATE", "ST330055SSUN300G"
    if scenario == "usb-limited":
        dev.transport, dev.protocol, dev.serial, dev.wwn = "usb", "unknown", "", ""
        dev.reasons.append("USB bridge does not expose authoritative identity/health passthrough")
        dev.selftest_supported = None
    if scenario == "unsupported-selftest":
        dev.selftest_supported = False
    if scenario in ("nvme-legacy-dell", "nvme-permission-denied"):
        dev.vendor, dev.model, dev.serial = "", "INTEL MOCK NVME SSD", "MOCK-DELL-NVME-0001"
        dev.size, dev.logical, dev.physical = 2000000000000, 512, 512
        dev.selftest_supported = False
        dev.selftest_source = "Synthetic identity-matched OACS=0x0006, bit 4=0"
    if scenario == "nvme-permission-denied":
        dev.usage_checked = False
        dev.usage_evidence.append(usage_module.UsageEvidence("namespace-unavailable", "unknown", "Cannot inspect a visible process mount namespace", "SYNTHETIC"))
        dev.selftest_supported = None
        dev.selftest_source = "Unknown: controller access denied in this fixture"
        dev.reasons.append("Cannot inspect a visible process mount namespace")
        admission_codes.add(dev, "H-HEALTH-EVIDENCE", "Current health assessment is unavailable or malformed", "SYNTHETIC")
        admission_codes.add(dev, "H-DIAGNOSTIC-COMMAND", "One or more health/identity commands failed; inspect before active qualification", "SYNTHETIC")
    if dev.peripheral == "disk":
        dev.block_geometry = {"logical": dev.logical, "physical": dev.physical, "size": dev.size,
                              "ioctl_verified": True, "source": "SYNTHETIC Linux block geometry",
                              "discard_max_bytes": constants.GIB if ssd else 0, "discard_granularity": dev.logical, "discard_alignment": 0}
    return dev


class SimRunner(command_runner.Runner):
    """Synthetic command backend. This class never calls subprocess or opens a device."""
    simulated = True

    def __init__(self, scenario, ui=None, heartbeat=15):
        super().__init__(ui, heartbeat)
        self.simulated = True
        self.scenario = scenario
        self.device = simulated_device(scenario)
        self.history = []
        self.full_read = False
        self.payload_mutations = 0
        self.selftest_kind = 1
        self.selftest_active = False
        self.selftest_polls = 0
        self.selftest_sequence = 10
        self.signatures = False
        self.medium_failed = False
        self.bulk_written = False
        self.async_failed = False
        self.device.health = disk_health.decode_health(self.telemetry(False))

    def available(self, name):
        if self.scenario == "missing-metadata-tools" and name in ("parted", "partprobe"):
            return False
        if self.scenario == "missing-host-tools" and name in ("dd", "fio"):
            return False
        return True

    def telemetry(self, advance=True):
        dev = self.device
        if self.selftest_active and advance:
            self.selftest_polls += 1
            if self.selftest_polls >= 2:
                self.selftest_active = False
                self.selftest_sequence += 1
        active = self.selftest_active
        lines = ["smartctl 7.4 [SYNTHETIC FIXTURE; NO HARDWARE QUERIED]",
                 "=== START OF INFORMATION SECTION ===", "Device Model: " + dev.model,
                 "Serial Number: " + dev.serial, "Firmware Version: " + dev.firmware,
                 "User Capacity: %s bytes" % format(dev.size, ","),
                 "Sector Sizes: %s bytes logical, %s bytes physical" % (dev.logical, dev.physical),
                 "Rotation Rate: %s" % ("Solid State Device" if dev.media == "ssd" else "%s rpm" % dev.rpm),
                 "SMART overall-health self-assessment test result: PASSED"]
        if self.scenario == "usb-limited":
            return {"smartctl": {"output": lines[:4] + ["Bridge passthrough unavailable; identity/health unverified"]},
                    "model_name": dev.model}
        if self.scenario == "nvme-permission-denied":
            message = "Read NVMe SMART/Health Information failed: NVME_IOCTL_ADMIN_CMD: Permission denied"
            return {"smartctl": {"output": lines[:8] + [message],
                                "messages": [{"string": message, "severity": "error"}]},
                    "model_name": dev.model, "serial_number": dev.serial}
        obj = {"smartctl": {"output": lines}, "device": {"protocol": dev.protocol.upper()},
               "model_name": dev.model, "serial_number": dev.serial, "firmware_version": dev.firmware,
               "smart_status": {"passed": True}, "user_capacity": {"bytes": dev.size},
               "logical_block_size": dev.logical, "physical_block_size": dev.physical,
               "rotation_rate": dev.rpm, "temperature": {"current": 32}}
        if dev.protocol == "ata":
            if self.scenario == "sed-locked":
                obj["ata_security"] = {"state": 7, "enabled": True, "locked": True, "string": "ENABLED, **LOCKED** [SEC4]"}
                lines.append("ATA Security: enabled, locked [SYNTHETIC; no unlock attempted]")
            crc = 1 if self.scenario == "crc-error" and (self.full_read or self.bulk_written) else 0
            values = [(5, "Reallocated_Sector_Ct", 0), (187, "Reported_Uncorrect", int(self.medium_failed)),
                      (197, "Current_Pending_Sector", 4 if self.scenario == "ata-pending" else int(self.medium_failed)), (198, "Offline_Uncorrectable", 0),
                      (199, "UDMA_CRC_Error_Count", crc)]
            obj["ata_smart_attributes"] = {"table": [{"id": ident, "name": name, "raw": {"value": value}}
                                                        for ident, name, value in values]}
            obj["ata_smart_data"] = {"capabilities": {"self_tests_supported": dev.selftest_supported},
                                     "self_test": {"status": {"value": 249 if active else 0, "remaining_percent": 90 if active else 0}}}
            obj["ata_smart_self_test_log"] = {"standard": {"table": [
                {"num": 1, "type": {"value": self.selftest_kind, "string": "Short offline" if self.selftest_kind == 1 else "Extended offline"},
                 "status": {"value": 0, "string": "Completed without error"},
                 "lifetime_hours": 1000 + self.selftest_sequence, "remaining_percent": 0}]}}
            lines += ["ID# ATTRIBUTE_NAME          RAW_VALUE"]
            lines += ["%3d %-23s %d" % item for item in values]
        elif dev.protocol == "scsi":
            obj["scsi_grown_defect_list"] = 3 if self.scenario == "scsi-history" else 0
            obj["scsi_error_counter_log"] = {key: {"total_uncorrected_errors": 2 if self.scenario == "scsi-history" and key == "read" else 0} for key in ("read", "write", "verify")}
            if dev.protection.get("type") is not None:
                obj.update(scsi_protection_type=dev.protection["type"], scsi_protection_interval_bytes_per_lb=dev.protection["bytes_per_logical_block"])
            obj["scsi_self_test_0"] = {"code": {"value": self.selftest_kind},
                                      "result": {"value": 0, "string": "Completed"},
                                      "power_on_time": {"hours": 1000 + self.selftest_sequence}}
            if active:
                lines.append("Self-test execution status:\t\t90% of test remaining")
            lines += ["Elements in grown defect list: %s" % obj["scsi_grown_defect_list"],
                      "Read/write/verify total uncorrected errors: %s/0/0" % obj["scsi_error_counter_log"]["read"]["total_uncorrected_errors"]]
            if self.scenario == "hpe-unknown-defects":
                obj.pop("scsi_grown_defect_list")
                obj["scsi_percentage_used_endurance_indicator"] = 1
                obj["scsi_pending_defects"] = {"count": 0}
                lines[-2] = "Grown defect list length=1 bytes [unknown number of elements]"
                lines += ["Percentage used endurance indicator: 1%", "Non-medium error count: 518"]
        else:
            obj["nvme_optional_admin_commands"] = {"self_test": dev.selftest_supported}
            obj["nvme_smart_health_information_log"] = {"critical_warning": 0, "media_errors": 0,
                                                        "num_err_log_entries": 0, "percentage_used": 120 if self.scenario == "nvme-worn" else 1,
                                                        "available_spare": 100, "available_spare_threshold": 10}
            obj["nvme_self_test_log"] = {"current_self_test_operation": {"value": self.selftest_kind if active else 0},
                                          "current_self_test_completion_percent": 10 if active else 0,
                                          "table": [{"self_test_result": {"value": 0, "string": "Completed without error"},
                                                     "self_test_code": {"value": self.selftest_kind},
                                                     "power_on_hours": 1000 + self.selftest_sequence}]}
            if dev.selftest_supported is False:
                obj.pop("nvme_self_test_log")
            lines += ["Critical Warning: 0x00", "Available Spare: 100%", "Percentage Used: %s%%" % obj["nvme_smart_health_information_log"]["percentage_used"],
                      "Media and Data Integrity Errors: 0", "Error Information Log Entries: 0"]
        lines.append("Self-test %s; newest completed result sequence %s" %
                     ("in progress" if active else "idle", self.selftest_sequence))
        if self.scenario in ("hot-hdd", "hot-ssd", "nvme-temperature"):
            obj["temperature"]["current"] = {"hot-hdd": 65, "hot-ssd": 85, "nvme-temperature": 88}[self.scenario]
            lines.append("Temperature: %s Celsius [SYNTHETIC]" % obj["temperature"]["current"])
        if self.scenario == "nvme-temperature":
            obj["smart_status"]["passed"] = False
            obj["nvme_smart_health_information_log"]["critical_warning"] = 2
            lines[:] = [line.replace("Critical Warning: 0x00", "Critical Warning: 0x02 (temperature)")
                        .replace("test result: PASSED", "test result: FAILED! (temperature critical warning)") for line in lines]
        if self.scenario == "diagnostic-gap":
            obj.pop("smart_status", None)
            lines[:] = [line for line in lines if "test result:" not in line]
            lines.append("Overall health assessment unavailable [SYNTHETIC]")
        if self.scenario == "diagnostic-command-gap":
            lines.append("Extended health log unavailable [SYNTHETIC]")
        return obj

    def _run(self, argv, timeout=0, display=True, announce=True):
        control_state._raise_if_session_stopped(self)
        if getattr(self, "blocked_reason", "") or self.ui.output_failed:
            raise runtime_errors.CheckError("Synthetic commands disabled after audit/supervision failure")
        requested_display = display
        display = self.display_native(argv, display)
        announce = announce or self.audit_output in ("debug", "full")
        argv = [str(x) for x in argv]
        command_contracts.validate_command_contract(argv)
        provenance = self.command_started(argv)
        self.dispatch_entered(argv, provenance.command_id)
        self.history.append(list(argv))
        if announce:
            self.ui.say("CMD [SYNTHETIC] " + shlex.join(argv), "STEP")
        else:
            self.ui.record(self.ui._stamp() + " CMD [SYNTHETIC] " + shlex.join(argv) + "\n", "debug")
        name = Path(argv[0]).name
        result = models.CommandResult(argv, 0, elapsed=0.001)
        opts = {part.split("=", 1)[0].lstrip("-"): part.split("=", 1)[1] for part in argv[1:] if "=" in part}
        if name == "smartctl" and "--json=o" in argv:
            if self.scenario in ("usb-limited", "nvme-permission-denied", "diagnostic-command-gap"):
                result.returncode = 4
            if self.scenario == "nvme-temperature":
                result.returncode = 8  # smartctl's current-health bit; no command error.
            obj = self.telemetry()
            obj.setdefault("smartctl", {})["exit_status"] = result.returncode
            result.stdout = json.dumps(obj, indent=2) + "\n"
        elif name == "sg_requests":
            # Native-shaped data-in fixture, not a private preauthorized witness.
            data = [0x70, 0, 2 if self.selftest_active else 0, 0, 0, 0, 0, 10, 0, 0, 0, 0,
                    4 if self.selftest_active else 0, 9 if self.selftest_active else 0, 0, 0, 0, 0]
            result.stdout = " 00     " + " ".join("%02x" % value for value in data[:16]) + "\n 10     00 00\n"
        elif (name == "smartctl" and "-t" in argv) or (name == "nvme" and "device-self-test" in argv):
            self.selftest_kind = (1 if argv[argv.index("-t") + 1] == "short" else 2) if name == "smartctl" else int(argv[argv.index("-s") + 1])
            self.selftest_active, self.selftest_polls = True, 0
            result.stdout = "[SYNTHETIC] Device self-test command accepted; completion requires a fresh result.\n"
        elif name == "fio" and "--version" in argv:
            result.stdout = "fio-3.38\n"
        elif name == "fio" and argv[1:] == ["--cmdhelp=thread"]:
            result.stdout = "thread: Use threads instead of processes\n  type: empty or boolean value ([0|1])\n"
        elif name == "fio":
            length = int(opts["size"])
            sample = opts.get("rw") == "write"
            if sample:
                self.payload_mutations += 1
            if self.scenario == "medium-error" and not sample:
                self.medium_failed = True
                result.returncode = 1
                result.stderr = "fio: io_u error on file %s: Input/output error: read offset=1073741824\n" % opts["filename"]
                length //= 2
            if self.scenario == "cancel" and not sample:
                result.returncode, result.interrupted = -2, True
                result.stderr = "[SYNTHETIC] SIGINT delivered during full-disk comparison; child actually exited before ownership release.\n"
                length = length // (4 * self.device.logical) * self.device.logical
            data = {"fio version": "fio-3.38", "jobs": [{"jobname": "disktest", "error": 5 if result.returncode else 0,
                    "read": {"io_bytes": length, "total_ios": length // int(opts["bs"])},
                    "write": {"io_bytes": length if sample else 0}, "synthetic": True}]}
            result.stdout = json.dumps(data, indent=2) + "\n"
            if self.scenario == "async-fallback" and not sample and opts.get("ioengine") != "psync" and not self.async_failed:
                self.async_failed = True
                result.returncode = 1
                result.stdout = ""
                result.stderr = "fio: libaio: io_setup failed: Function not implemented [SYNTHETIC]\n"
            if self.scenario == "read-backend-unavailable" and not sample:
                result.returncode, result.stdout = 1, ""
                result.stderr = "fio: unrecognized option '--direct=1' [SYNTHETIC; no transfer started]\n"
            if not sample and result.returncode == 0:
                self.full_read = True
        elif name == "dd":
            size = int(opts["count"])
            writing = opts.get("if") == "/dev/zero"
            whole = size == self.device.size and not writing
            if writing:
                self.payload_mutations += 1
            amount = size
            if self.scenario == "medium-error" and whole:
                self.medium_failed = True
                result.returncode = 1
                result.stderr = "dd: error reading '%s': Input/output error\n" % opts.get("if")
                amount = size // (2 * self.device.logical) * self.device.logical
            if self.scenario == "cancel" and whole:
                result.returncode, result.interrupted = -2, True
                result.stderr = "[SYNTHETIC] SIGINT delivered; child actually exited before ownership release.\n"
                amount = size // (4 * self.device.logical) * self.device.logical
            if self.scenario == "read-backend-unavailable" and not writing:
                result.returncode, amount = 1, 0
                result.stderr = "dd: unrecognized option 'iflag=direct' [SYNTHETIC; no transfer started]\n"
            result.stderr += "%s+%s records in\n%s+%s records out\n%d bytes (synthetic) copied, 10.000 s, 215 MB/s\n" % (
                amount // (4 * constants.MIB), int(bool(amount % (4 * constants.MIB))), amount // (4 * constants.MIB), int(bool(amount % (4 * constants.MIB))), amount)
            if whole and result.returncode == 0:
                self.full_read = True
            if writing and result.returncode == 0 and size == self.device.size:
                self.bulk_written = True
        elif name == "parted":
            self.payload_mutations += 1
            if "mklabel" in argv:
                self.device.children = []
                self.signatures = True
            if "mkpart" in argv:
                start, end = int(argv[-2][:-1]), int(argv[-1][:-1])
                path = self.device.path + ("p1" if self.device.protocol == "nvme" else "1")
                self.device.children = [models.Child(path, "259:78" if self.device.protocol == "nvme" else "8:241", start, end - start + 1)]
            result.stdout = "[SYNTHETIC] Partition table updated.\n"
        elif name == "wipefs" and "--all" in argv:
            self.payload_mutations += 1
            result.stdout = "%s: synthetic signatures erased\n" % argv[-1]
            if argv[-1] == self.device.path:
                self.device.children, self.signatures = [], False
        elif name == "wipefs":
            result.stdout = json.dumps({"signatures": []}) + "\n"
        elif name == "mkfs.ext4":
            self.payload_mutations += 1
            result.stdout = "mke2fs 1.47.0 [SYNTHETIC]\nCreating filesystem; discard disabled; lazy inode/journal initialization selected.\nWriting superblocks and filesystem accounting information: done\n"
        elif name == "e2fsck":
            result.stdout = "e2fsck 1.47.0 [SYNTHETIC]\nPass 1: Checking inodes, blocks, and sizes\nPass 2: Checking directory structure\nPass 3: Checking directory connectivity\nPass 4: Checking reference counts\nPass 5: Checking group summary information\nSynthetic filesystem: clean; no modifications requested.\n"
        elif name == "blkdiscard":
            if self.scenario == "discard-error":
                result.returncode = 1
                result.stderr = "blkdiscard: discard ioctl failed: Operation not supported [SYNTHETIC]\n"
            else:
                result.stdout = "%s: Discarded %s bytes from offset 0 [SYNTHETIC]\n" % (self.device.path, self.device.size)
        elif name in ("sg_sync", "hdparm", "nvme") and self.scenario == "flush-error" and self.bulk_written:
            result.returncode = 1
            result.stderr = "Device cache synchronization failed: Input/output error [SYNTHETIC]\n"
        elif name == "hdparm" and "-I" in argv:
            result.stdout = "\n%s [SYNTHETIC]:\nATA device, with non-removable media\n\tModel Number: %s\n\tSerial Number: %s\n\tLogical sector size: %s bytes\n\tPhysical sector size: %s bytes\n\tSMART feature set\n\tFLUSH_CACHE_EXT\n" % (self.device.path, self.device.model, self.device.serial, self.device.logical, self.device.physical)
        elif name == "sg_inq":
            result.stdout = "[SYNTHETIC] standard/VPD inquiry\n  Vendor identification: %s\n  Product identification: %s\n  Unit serial number: %s\n  Device identifier: %s\n" % (self.device.vendor, self.device.model, self.device.serial, self.device.wwn)
        elif name == "sg_readcap":
            result.stdout = "Read Capacity results [SYNTHETIC]:\n  Last logical block address=%s\n  Logical block length=%s bytes\n  Exposed capacity=%s bytes\n" % (self.device.size // self.device.logical - 1, self.device.logical, self.device.size)
        elif name == "sg_logs":
            result.stdout = "[SYNTHETIC] Supported log pages: read/write/verify error counters, temperature, self-test\n  Total uncorrected read errors: %d\n  Temperature: 32 C\n" % int(self.medium_failed)
        elif name in ("journalctl", "dmesg") and self.scenario == "other-disk-events":
            stamp = datetime.datetime.now().astimezone().isoformat(timespec="seconds")
            result.stdout = (stamp + " fixture kernel: sd 3:0:0:0: [sdf] tag#1 FAILED Result: hostbyte=DID_OK driverbyte=DRIVER_OK\n" +
                             stamp + " fixture kernel: sd 3:0:0:0: [sdf] Add. Sense: Logical block address out of range\n" +
                             stamp + ' fixture kernel: "echo 0 > /proc/sys/kernel/hung_task_timeout_secs" disables this message.\n')
        elif name == "nvme":
            result.stdout = "NVMe %s [SYNTHETIC]\n  Controller: %s; NSID: %s\n  Model: %s\n  Serial: %s\n  Critical warning: 0; media errors: 0\n" % (argv[1], self.device.controller, self.device.nsid, self.device.model, self.device.serial)
        else:
            result.stdout = "[SYNTHETIC] %s completed; no hardware operation was performed.\n" % name
        machine = any(x.startswith("--json") or x == "--output-format=json" for x in argv)
        for stream, text in (("stdout", result.stdout), ("stderr", result.stderr)):
            if text:
                if display:
                    self.ui.raw(text, log=False)
        presented = self.present_native_result(result, requested_display)
        self.report_suppressed_error(result, display or presented)
        if name == "dd":
            self.ui.transfer(amount, size, 10.0, label=command_output.transfer_work_label(argv) + " [SYNTHETIC]", final=True)
            if not display and self.ui.show_native:
                self.ui.native_report(command_output.dd_completion_text(result.stderr), log=False)
        if announce:
            self.ui.say("EXIT [SYNTHETIC] status=%s elapsed=%.3fs%s" %
                        (result.returncode, result.elapsed, " interrupted" if result.interrupted else ""),
                        "INFO" if result.returncode == 0 else "WARN")
        else:
            self.ui.record(self.ui._stamp() + " EXIT [SYNTHETIC] status=%s elapsed=%.3fs\n" % (result.returncode, result.elapsed), "debug")
        return self.command_finished(result, provenance)


class SimProbe(linux_discovery.Probe):
    """In-memory synthetic topology; live Probe is independently tested with sysfs fixtures."""
    def discover(self, reference, verbose=True):
        return super().discover(reference, verbose=verbose)

    def _discover(self, reference, verbose=True):
        if reference and reference not in (self.runner.device.path, Path(self.runner.device.path).name):
            raise runtime_errors.CheckError("Simulation accepts only its fixture device reference: " + self.runner.device.path)
        current = copy.deepcopy(self.runner.device)
        current.kernel_identity = {key: getattr(current, key) for key in ("serial", "model", "vendor", "wwn")}
        if self.runner.scenario in ("diagnostic-gap", "diagnostic-command-gap"):
            # Exercise the actual first-enrichment route: Linux topology does
            # not establish whether a SAS-facing disk speaks ATA or SCSI.
            current.protocol, current.smart_type, current.sys_path = "unknown", "", ""
            self._enrich(current, verbose)
            admission.normalize_admission_findings(current)
        else:
            obj, issues = self.smart(current, announce=verbose)
            current.health = disk_health.decode_health(obj)
            current.selftest_active = disk_health.selftest_state(obj, current.protocol)[0]
            admission.record_diagnostic_admission(current, obj, issues, self.last_smart_query)
        if verbose:
            self.ui.say("SYNTHETIC topology: %s, diskseq=%s, children=%s, no mounts/holders/process users" %
                        (current.path, current.diskseq, len(current.children)))
        return current

    def revalidate(self, expected):
        with self.ui.inspection():
            return self._revalidate(expected)

    def _revalidate(self, expected):
        if self.runner.scenario == "identity-change" and (self.runner.payload_mutations or self.runner.full_read):
            self.runner.device.diskseq = "7702"
            self.runner.device.serial = "SIM-REPLACEMENT-DO-NOT-USE"
        current = self.discover(expected.path, verbose=False)
        if current.identity() != expected.identity():
            raise runtime_errors.IdentityConflict("Synthetic target identity/instance changed; binding invalidated before next operation")
        if current.mounts or current.holders or current.reasons:
            raise runtime_errors.TargetStateStop("consumer-conflict", "Synthetic target has unresolved ownership/eligibility")
        return current
