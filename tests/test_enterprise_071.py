"""Independent adversarial target-observation tests using disposable proc/sys trees.

No test enumerates or opens a host block device. Block descriptors and swap
backing-device numbers are explicitly synthetic stat records. Namespace files,
mount tables, sysfs geometry and normal directory races use real temporary files.
"""
import contextlib
import builtins
import io
import json
import os
import select
import stat
import subprocess
import sys
import tempfile
import unittest
from runner_fixtures import fixture_runner
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from disktest_core import constants
from disktest_core import execution_flow
from disktest_core import linux_discovery
from disktest_core import models
from disktest_core import ownership_locks
from disktest_core import runtime_errors
from disktest_core import storage_state
from disktest_core import terminal_ui

from test_probe import LinuxFixture
from test_workflow import disk


class TargetTree:
    def __init__(self):
        self.temporary = tempfile.TemporaryDirectory(prefix="disktest-target-state-")
        self.root = Path(self.temporary.name)
        self.proc = self.root / "proc"
        self.sys = self.root / "sys"
        self.node = self.sys / "devices/fake/block/TEST"
        self.node.mkdir(parents=True)
        self.proc.mkdir()
        self.device = disk(sys_path=str(self.node), path=str(self.root / "target"))
        self.put(self.node / "dev", self.device.major_minor)
        self.put(self.node / "diskseq", self.device.diskseq)
        self.put(self.node / "size", self.device.size // 512)
        self.put(self.node / "queue/logical_block_size", self.device.logical)
        self.put(self.node / "queue/physical_block_size", self.device.physical)
        (self.sys / "dev/block" / self.device.major_minor / "holders").mkdir(parents=True)
        self.put(self.proc / "swaps", "Filename\tType\tSize\tUsed\tPriority\n")

    @staticmethod
    def put(path, text):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(str(text), encoding="utf-8")
        return path

    def child(self, number="240:1", name="TEST1"):
        path = self.node / name
        self.put(path / "partition", "1")
        self.put(path / "dev", number)
        (self.sys / "dev/block" / number / "holders").mkdir(parents=True)
        return path

    def process(self, pid=41001, mounts=None, namespace=None):
        path = self.proc / str(pid)
        (path / "fd").mkdir(parents=True)
        (path / "ns").mkdir()
        if namespace is None:
            self.put(path / "ns/mnt", "synthetic mount namespace")
        else:
            os.link(str(namespace), str(path / "ns/mnt"))
        self.put(path / "mountinfo", mounts if mounts is not None else self.mount("0:1", "/"))
        return path

    @staticmethod
    def mount(number, mountpoint="/mnt/target"):
        return "35 27 %s / %s rw,relatime - ext4 /dev/SYNTHETIC rw\n" % (number, mountpoint)

    def observe(self, **kwargs):
        return storage_state.collect_target_state(self.device, proc_root=str(self.proc), sys_root=str(self.sys), **kwargs)

    def close(self):
        self.temporary.cleanup()


@contextlib.contextmanager
def synthetic_path_stats(records):
    """Override only explicitly named fake records; real files retain real stat."""
    original = Path.stat
    def observe(path, *args, **kwargs):
        value = records.get(str(path))
        if isinstance(value, BaseException):
            raise value
        if value is not None:
            return value
        return original(path, *args, **kwargs)
    with mock.patch.object(Path, "stat", observe):
        yield


def block_record(number="240:0"):
    major, minor = map(int, number.split(":"))
    return SimpleNamespace(st_mode=stat.S_IFBLK | 0o600, st_rdev=os.makedev(major, minor))


def char_record(number="21:7"):
    major, minor = map(int, number.split(":"))
    return SimpleNamespace(st_mode=stat.S_IFCHR | 0o600, st_rdev=os.makedev(major, minor))


@contextlib.contextmanager
def synthetic_os_stats(records):
    original = os.stat
    original_path = Path.stat
    def observe(path, *args, **kwargs):
        value = records.get(str(path))
        if isinstance(value, BaseException):
            raise value
        if value is not None:
            return value
        return original(path, *args, **kwargs)
    def observe_path(path, *args, **kwargs):
        # Python 3.8 Path.stat uses a cached accessor rather than os.stat;
        # patch both public entry points so the fixture models the same facts.
        value = records.get(str(path))
        if isinstance(value, BaseException):
            raise value
        if value is not None:
            return value
        return original_path(path, *args, **kwargs)
    with mock.patch.object(os, "stat", observe), mock.patch.object(Path, "stat", observe_path):
        yield


class LiveTargetObservationTests(unittest.TestCase):
    def setUp(self):
        self.tree = TargetTree()
        self.addCleanup(self.tree.close)

    def assert_blocked(self, pattern, **kwargs):
        with self.assertRaisesRegex(runtime_errors.CheckError, pattern):
            self.tree.observe(**kwargs)

    def test_idle_target_returns_exact_observation_without_hardware_access(self):
        self.assertEqual(self.tree.observe(), {"device_numbers": ["240:0"], "namespaces_checked": 0,
                                               "processes_observed": 0, "temperatures": []})

    def test_number_reuse_is_blocked_even_if_geometry_still_matches(self):
        self.tree.put(self.tree.node / "dev", "240:2")
        self.assert_blocked("device number changed")

    def test_hotplug_replacement_with_same_device_number_is_blocked_by_diskseq(self):
        self.tree.put(self.tree.node / "diskseq", "8")
        self.assert_blocked("instance changed")

    def test_disappearing_target_is_not_an_unrelated_process_race(self):
        (self.tree.node / "dev").unlink()
        self.assert_blocked("current target state")

    def test_geometry_changes_are_blocked_independently(self):
        for relative, original, changed in (("size", self.tree.device.size // 512, "8"),
                                             ("queue/logical_block_size", 512, "4096"),
                                             ("queue/physical_block_size", 4096, "8192")):
            with self.subTest(field=relative):
                self.tree.put(self.tree.node / relative, changed)
                self.assert_blocked("geometry changed")
                self.tree.put(self.tree.node / relative, original)

    def test_geometry_nonnumeric_and_oversized_evidence_is_blocked(self):
        for content in ("512.0", "-512", "unknown", "1" * (4 * constants.MIB + 1)):
            with self.subTest(length=len(content)):
                self.tree.put(self.tree.node / "queue/logical_block_size", content)
                self.assert_blocked("geometry changed|bounded input")

    def test_target_holder_stops_observation(self):
        self.tree.put(self.tree.sys / "dev/block/240:0/holders/dm-test", "")
        self.assert_blocked("storage holder")

    def test_new_child_is_checked_even_if_missing_from_original_snapshot(self):
        self.assertEqual(self.tree.device.children, [])
        self.tree.child()
        self.tree.process(mounts=self.tree.mount("240:1"))
        self.assert_blocked("mounted")

    def test_current_child_holder_is_checked(self):
        self.tree.child()
        self.tree.put(self.tree.sys / "dev/block/240:1/holders/md-test", "")
        self.assert_blocked("storage holder")

    def test_unrelated_new_disk_holder_and_mount_do_not_stop_target(self):
        self.tree.put(self.tree.sys / "dev/block/241:0/holders/dm-other", "")
        self.tree.process(mounts=self.tree.mount("241:0"))
        self.assertEqual(self.tree.observe()["device_numbers"], ["240:0"])

    def test_current_children_are_returned_without_crediting_any_io(self):
        self.tree.child()
        self.assertEqual(self.tree.observe()["device_numbers"], ["240:0", "240:1"])

    def test_child_malformed_device_number_cannot_avoid_consumer_checks(self):
        child = self.tree.child()
        self.tree.put(child / "dev", "not-a-number")
        self.assert_blocked("child device identity is malformed")

    def test_missing_target_holder_evidence_blocks_instead_of_guessing_idle(self):
        (self.tree.sys / "dev/block/240:0/holders").rmdir()
        self.assert_blocked("holder state is unavailable")

    def test_target_mount_is_detected_in_any_process_namespace(self):
        self.tree.process(41001)
        self.tree.process(41002, self.tree.mount("240:0", "/private\\040mount"))
        self.assert_blocked("mounted")

    def test_owned_pid_exemption_never_hides_a_target_mount(self):
        self.tree.process(41001, self.tree.mount("240:0"))
        self.assert_blocked("mounted", owned_pids=(41001,))

    def test_shared_mount_namespace_is_read_once(self):
        first = self.tree.process(41001)
        second = self.tree.process(41002, namespace=first / "ns/mnt")
        original = builtins.open
        reads = []
        def observed_open(path, *args, **kwargs):
            if str(path) in (str(first / "mountinfo"), str(second / "mountinfo")):
                reads.append(str(path))
            return original(path, *args, **kwargs)
        with mock.patch.object(builtins, "open", observed_open):
            result = self.tree.observe()
        self.assertEqual(result["namespaces_checked"], 1)
        self.assertEqual(result["processes_observed"], 2)
        self.assertEqual(len(reads), 1)

    def test_malformed_mount_records_block_instead_of_looking_unrelated(self):
        process = self.tree.process()
        for content in ("truncated\n", "35 27 bad-device / / rw - ext4 /dev/x rw\n",
                        "35 27 240:0 / / rw -\n", "- 35 27 241:0 / / rw ext4 /dev/x rw\n"):
            with self.subTest(record=content):
                self.tree.put(process / "mountinfo", content)
                self.assert_blocked("malformed|mounted")

    def test_oversized_mount_table_is_a_hold_not_silent_truncation(self):
        self.tree.process(mounts=" " * (4 * constants.MIB + 1))
        self.assert_blocked("Mount namespace inventory exceeds")

    def test_unrelated_process_vanishing_before_namespace_stat_is_benign(self):
        process = self.tree.process()
        (process / "ns/mnt").unlink()
        self.assertEqual(self.tree.observe()["processes_observed"], 1)

    def test_unrelated_process_vanishing_between_namespace_and_mount_read_is_benign(self):
        process = self.tree.process()
        (process / "mountinfo").unlink()
        self.assertEqual(self.tree.observe()["namespaces_checked"], 0)

    def test_persistent_namespace_permission_denial_is_explicit_hold(self):
        process = self.tree.process()
        with synthetic_path_stats({str(process / "ns/mnt"): PermissionError("synthetic denied")}):
            self.assert_blocked("consumer ownership")

    def test_foreign_direct_target_opener_is_blocked(self):
        process = self.tree.process()
        descriptor = self.tree.put(process / "fd/7", "synthetic descriptor")
        with synthetic_path_stats({str(descriptor): block_record()}):
            self.assert_blocked("Another process opened.*41001")

    def test_foreign_child_opener_is_blocked(self):
        self.tree.child()
        process = self.tree.process()
        descriptor = self.tree.put(process / "fd/7", "synthetic descriptor")
        with synthetic_path_stats({str(descriptor): block_record("240:1")}):
            self.assert_blocked("Another process opened")

    def test_unrelated_block_opener_is_allowed(self):
        process = self.tree.process()
        descriptor = self.tree.put(process / "fd/7", "synthetic descriptor")
        with synthetic_path_stats({str(descriptor): block_record("241:0")}):
            self.assertEqual(self.tree.observe()["processes_observed"], 1)

    def test_owned_controller_and_helper_descriptors_do_not_self_conflict(self):
        process = self.tree.process()
        descriptor = self.tree.put(process / "fd/7", "synthetic descriptor")
        with synthetic_path_stats({str(descriptor): block_record()}):
            self.assertEqual(self.tree.observe(owned_pids=(41001,))["processes_observed"], 1)

    def test_only_active_owned_process_group_is_exempt(self):
        process = self.tree.process()
        descriptor = self.tree.put(process / "fd/7", "synthetic descriptor")
        with synthetic_path_stats({str(descriptor): block_record()}):
            with mock.patch.object(os, "getpgid", return_value=41010):
                self.tree.observe(owned_pgid=41010)
            with mock.patch.object(os, "getpgid", return_value=41011):
                self.assert_blocked("Another process opened", owned_pgid=41010)

    def test_unrelated_process_group_lookup_race_is_benign(self):
        self.tree.process()
        with mock.patch.object(os, "getpgid", side_effect=ProcessLookupError("exited")):
            self.tree.observe(owned_pgid=41010)

    def test_unrelated_fd_closing_between_directory_list_and_stat_is_benign(self):
        process = self.tree.process()
        descriptor = self.tree.put(process / "fd/7", "synthetic descriptor")
        with synthetic_path_stats({str(descriptor): FileNotFoundError("closed")}):
            self.tree.observe()

    def test_fd_permission_denial_cannot_be_treated_as_idle(self):
        process = self.tree.process()
        descriptor = self.tree.put(process / "fd/7", "synthetic descriptor")
        with synthetic_path_stats({str(descriptor): PermissionError("denied")}):
            self.assert_blocked("consumer ownership")

    def test_foreign_management_endpoint_opener_is_blocked_for_scsi_and_nvme(self):
        process = self.tree.process()
        descriptor = self.tree.put(process / "fd/7", "synthetic management descriptor")
        endpoint = str(self.tree.root / "management-character-endpoint")
        for field in ("sg", "controller"):
            with self.subTest(endpoint=field):
                setattr(self.tree.device, field, endpoint)
                with synthetic_os_stats({endpoint: char_record(), str(descriptor): char_record()}):
                    self.assert_blocked("Another process opened")
                setattr(self.tree.device, field, "")

    def test_owned_management_opener_is_exempt(self):
        process = self.tree.process()
        descriptor = self.tree.put(process / "fd/7", "synthetic management descriptor")
        self.tree.device.sg = str(self.tree.root / "sg")
        with synthetic_os_stats({self.tree.device.sg: char_record(), str(descriptor): char_record()}):
            self.tree.observe(owned_pids=(41001,))

    def test_unrelated_character_device_is_not_confused_with_equal_block_numbers(self):
        process = self.tree.process()
        descriptor = self.tree.put(process / "fd/7", "synthetic terminal descriptor")
        with synthetic_os_stats({str(descriptor): char_record("240:0")}):
            self.tree.observe()

    def test_unrelated_block_device_is_not_confused_with_equal_management_numbers(self):
        process = self.tree.process()
        descriptor = self.tree.put(process / "fd/7", "synthetic unrelated block descriptor")
        self.tree.device.sg = str(self.tree.root / "sg")
        with synthetic_os_stats({self.tree.device.sg: char_record(), str(descriptor): block_record("21:7")}):
            self.tree.observe()

    def test_management_endpoint_disappearance_is_a_hold(self):
        self.tree.device.sg = str(self.tree.root / "missing-management-node")
        self.assert_blocked("management endpoint became unavailable")

    def test_management_endpoint_cannot_be_replaced_by_regular_file(self):
        self.tree.device.controller = str(self.tree.put(self.tree.root / "fake-controller", "regular"))
        self.assert_blocked("no longer a character device")

    def test_active_swap_on_target_or_child_is_blocked(self):
        self.tree.child()
        fake_swap = self.tree.root / "not-a-device"
        original = os.stat
        for number in ("240:0", "240:1"):
            with self.subTest(device_number=number):
                self.tree.put(self.tree.proc / "swaps", "Filename\tType\tSize\tUsed\tPriority\n%s partition 1024 0 -2\n" % fake_swap)
                def observe(path, *args, **kwargs):
                    return block_record(number) if str(path) == str(fake_swap) else original(path, *args, **kwargs)
                with mock.patch.object(os, "stat", observe):
                    self.assert_blocked("backs active swap")

    def test_swapfile_on_child_filesystem_is_blocked(self):
        self.tree.child()
        fake_swap = self.tree.root / "swap file"
        encoded = str(fake_swap).replace(" ", "\\040")
        self.tree.put(self.tree.proc / "swaps", "Filename Type Size Used Priority\n%s file 1024 0 -2\n" % encoded)
        original = os.stat
        def observe(path, *args, **kwargs):
            if str(path) == str(fake_swap):
                return SimpleNamespace(st_mode=stat.S_IFREG | 0o600, st_dev=os.makedev(240, 1))
            return original(path, *args, **kwargs)
        with mock.patch.object(os, "stat", observe):
            self.assert_blocked("backs active swap")

    def test_malformed_swap_evidence_cannot_claim_idle(self):
        for content in ("unavailable", "Filename is not a complete header\n",
                        "Filename Type Size Used Priority\ninvalid-record\n"):
            with self.subTest(content=content):
                self.tree.put(self.tree.proc / "swaps", content)
                self.assert_blocked("swap.*malformed|malformed.*swap")

    def test_temperature_values_are_preserved_without_changing_thresholds(self):
        paths = [self.tree.put(self.tree.root / "temp1_input", "43500"),
                 self.tree.put(self.tree.root / "temp2_input", "50000")]
        self.assertEqual(self.tree.observe(sensor_paths=paths)["temperatures"], [43.5, 50.0])

    def test_malformed_or_implausible_live_temperature_is_not_silently_ignored(self):
        sensor = self.tree.root / "temp1_input"
        for content in ("NaN", "42.5", "200001", "-80001"):
            with self.subTest(content=content):
                self.tree.put(sensor, content)
                self.assert_blocked("sensor", sensor_paths=(sensor,))

    def test_disappearing_live_temperature_sensor_is_a_hold(self):
        self.assert_blocked("current target state", sensor_paths=(self.tree.root / "missing-sensor",))

    def test_pinned_descriptor_must_still_bind_same_block_device(self):
        fake_path = str(self.tree.root / "pinned-target")
        with (self.tree.root / "ordinary-file").open("w+b") as handle:
            descriptor = handle.fileno()
            original = os.stat
            def named(path, *args, **kwargs):
                return block_record("240:2") if str(path) == fake_path else original(path, *args, **kwargs)
            with mock.patch.object(os, "fstat", return_value=block_record()), mock.patch.object(os, "stat", named):
                self.assert_blocked("descriptor binding", pins={fake_path: "/proc/self/fd/%s" % descriptor})

    def test_regular_file_cannot_satisfy_a_pinned_block_descriptor(self):
        target = self.tree.root / "ordinary-file"
        with target.open("w+b") as handle:
            self.assert_blocked("descriptor binding", pins={str(target): "/proc/self/fd/%s" % handle.fileno()})


class CumulativeOwnershipTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory(prefix="disktest-enterprise-lock-")
        self.addCleanup(self.temporary.cleanup)
        self.directory = str(Path(self.temporary.name) / "locks")
        self.groups = []
        self.addCleanup(self.close_groups)

    def close_groups(self):
        for group in self.groups:
            group.close()

    def group(self):
        runner = SimpleNamespace(pass_fds=[])
        group = ownership_locks.OwnershipSet(runner, self.directory, require_root=False)
        self.groups.append(group)
        return group

    @staticmethod
    def target(number="240:0", unit="5000000000000001", node="0:0:0:0", **changes):
        values = dict(major_minor=number, wwn=unit, sys_path="/SYNTHETIC/host0/target0:0:0/%s/block/disk" % node)
        values.update(changes)
        return disk(**values)

    def test_same_kernel_endpoint_conflicts_before_smart_identity_exists(self):
        first, second = self.group(), self.group()
        initial = self.target(wwn="", serial="", model="")
        first.claim(initial)
        with self.assertRaisesRegex(runtime_errors.CheckError, "Another job"):
            second.claim(initial)
        self.assertEqual(second.runner.pass_fds, [])

    def test_aliases_with_normalized_wwn_contend_despite_distinct_device_numbers(self):
        first, second = self.group(), self.group()
        first.claim(self.target(unit="0x50000000000000AB"), stable=True)
        with self.assertRaisesRegex(runtime_errors.CheckError, "Another job"):
            second.claim(self.target("240:16", "50000000000000ab", "1:0:0:0"), stable=True)
        self.assertFalse(second.locks)
        self.assertEqual(second.runner.pass_fds, [])

    def test_distinct_devices_on_shared_host_can_run_concurrently(self):
        first, second = self.group(), self.group()
        first.claim(self.target(), stable=True)
        second.claim(self.target("240:16", "5000000000000002", "0:0:1:0", serial="SNB"), stable=True)
        self.assertTrue(first.locks)
        self.assertTrue(second.locks)
        self.assertFalse(set(first.locks) & set(second.locks))

    def test_nvme_namespaces_share_controller_ownership(self):
        first, second = self.group(), self.group()
        first.claim(self.target(controller="/SYNTHETIC/nvme0", protocol="nvme", nsid=1), stable=True)
        with self.assertRaisesRegex(runtime_errors.CheckError, "Another job"):
            second.claim(self.target("240:16", "5000000000000002", "1:0:0:0",
                                     controller="/SYNTHETIC/nvme0", protocol="nvme", nsid=2), stable=True)

    def test_stable_claim_remains_compatible_with_older_physical_key(self):
        target = self.target()
        legacy = ownership_locks.Ownership(target.lock_key(), self.directory, require_root=False)
        legacy.acquire()
        self.addCleanup(legacy.close)
        modern = self.group()
        with self.assertRaisesRegex(runtime_errors.CheckError, "Another job"):
            modern.claim(target, stable=True)
        self.assertFalse(modern.locks)
        self.assertEqual(modern.runner.pass_fds, [])

    def test_failed_enrichment_keeps_existing_early_claim_and_rolls_back_only_new_keys(self):
        first = self.group()
        initial = self.target(wwn="", serial="", model="")
        first.claim(initial)
        previous_keys = set(first.locks)
        previous_fds = list(first.runner.pass_fds)
        stable = self.target()
        legacy = ownership_locks.Ownership(stable.lock_key(), self.directory, require_root=False)
        legacy.acquire()
        self.addCleanup(legacy.close)
        with self.assertRaisesRegex(runtime_errors.CheckError, "Another job"):
            first.claim(stable, stable=True)
        self.assertEqual(set(first.locks), previous_keys)
        self.assertEqual(first.runner.pass_fds, previous_fds)
        legacy.close()
        first.claim(stable, stable=True)
        self.assertTrue(set(first.locks) > previous_keys)

    def test_hotplug_instance_cannot_reuse_an_existing_claim(self):
        group = self.group()
        group.claim(self.target())
        with self.assertRaisesRegex(runtime_errors.CheckError, "instance changed"):
            group.claim(self.target(diskseq="999"), stable=True)

    def test_repeated_claim_does_not_duplicate_inherited_descriptors(self):
        group = self.group()
        group.claim(self.target())
        group.claim(self.target(), stable=True)
        expected = list(group.runner.pass_fds)
        group.claim(self.target(), stable=True)
        self.assertEqual(group.runner.pass_fds, expected)
        self.assertEqual(len(expected), len(set(expected)))

    def test_close_clears_worker_fd_list_and_releases_every_claim(self):
        group = self.group()
        target = self.target()
        group.claim(target, stable=True)
        group.close()
        self.assertEqual(group.runner.pass_fds, [])
        self.assertFalse(group.locks)
        self.group().claim(target, stable=True)

    def test_real_child_retains_all_claims_until_exit_after_controller_close(self):
        group = self.group()
        target = self.target()
        group.claim(target, stable=True)
        # Pipes coordinate deterministic ownership checks; no sleeps or storage I/O.
        child = subprocess.Popen([sys.executable, "-c", "import sys; print('ready',flush=True); sys.stdin.buffer.read(1)"],
                                 stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                 pass_fds=tuple(group.runner.pass_fds), start_new_session=True)
        try:
            ready, _, _ = select.select([child.stdout], [], [], 3)
            self.assertTrue(ready, "Disposable child did not acknowledge startup")
            self.assertEqual(child.stdout.readline(), b"ready\n")
            group.close()
            contender = self.group()
            with self.assertRaisesRegex(runtime_errors.CheckError, "Another job"):
                contender.claim(target, stable=True)
            child.communicate(b"x", timeout=3)
            self.assertEqual(child.returncode, 0)
            contender.claim(target, stable=True)
        finally:
            if child.poll() is None:
                child.kill()
                child.communicate(timeout=3)
            for stream in (child.stdin, child.stdout, child.stderr):
                if stream is not None and not stream.closed:
                    stream.close()


class SupervisedObservationIntegrationTests(unittest.TestCase):
    """Real fork/process supervision; every target remains a synthetic fixture."""
    def setUp(self):
        self.tree = TargetTree()
        self.addCleanup(self.tree.close)
        self.ui = terminal_ui.UI("never", io.StringIO())
        self.runner = fixture_runner(self.ui, heartbeat=0.1)
        self.runner.cancel_grace = 0.1
        self.runner.kill_grace = 0.2
        config = models.Config(platform="generic-linux", profile="read", job_check="yes", self_test="none")
        self.exe = execution_flow.Execution(self.tree.device, config, self.runner, SimpleNamespace(last_smart={}))
        self.runner.interactive = False
        self.addCleanup(self.close_pins)

    def close_pins(self):
        for descriptor in self.exe.fds:
            try:
                os.close(descriptor)
            except OSError:
                pass

    def test_periodic_observation_is_throttled_but_resume_forces_fresh_evidence(self):
        state = {"device_numbers": ["240:0"], "namespaces_checked": 0,
                 "processes_observed": 0, "temperatures": [40.5]}
        with mock.patch.object(self.runner, "local_io", return_value=state) as helper:
            self.exe.watch_target()
            self.exe.watch_target()
            self.assertEqual(helper.call_count, 1)
            self.exe.resume_guard()
            self.assertEqual(helper.call_count, 2)
        self.assertEqual(self.exe.outcome.temperature_samples, 2)
        self.assertEqual(self.exe.outcome.peak_temperature, 40.5)

    def test_failed_observation_is_not_cached_as_a_recent_success(self):
        with mock.patch.object(self.runner, "local_io", side_effect=runtime_errors.CheckError("target unavailable")) as helper:
            for _ in range(2):
                with self.assertRaisesRegex(runtime_errors.CheckError, "target unavailable"):
                    self.exe.watch_target()
            self.assertEqual(helper.call_count, 2)
            self.assertEqual(self.exe._last_watch, 0.0)

    def test_temperature_stop_keeps_peak_and_sets_thermal_outcome(self):
        self.exe.config.max_temperature = 60
        state = {"device_numbers": ["240:0"], "namespaces_checked": 0,
                 "processes_observed": 0, "temperatures": [42.0, 60.0]}
        with mock.patch.object(self.runner, "local_io", return_value=state):
            with self.assertRaisesRegex(runtime_errors.CheckError, "temperature.*threshold"):
                self.exe.watch_target()
        self.assertTrue(self.exe.outcome.thermal_fault)
        self.assertEqual(self.exe.outcome.peak_temperature, 60.0)

    def test_actual_helper_exempts_controller_itself_and_active_worker(self):
        parent = self.tree.process(os.getpid())
        self.tree.put(parent / "fd/7", "synthetic block descriptor")
        original = storage_state.collect_target_state
        audit = self.tree.root / "helper-audit.jsonl"
        observed_active = []
        def observe(device, pins, owned_pids, owned_pgid, sensor_paths=()):
            helper_pid = os.getpid()
            for pid in (helper_pid, owned_pgid):
                if pid is not None and not (self.tree.proc / str(pid)).exists():
                    process = self.tree.process(pid)
                    self.tree.put(process / "fd/7", "synthetic block descriptor")
            records = {str(path): block_record() for path in self.tree.proc.glob("*/fd/7")}
            with synthetic_path_stats(records):
                state = original(device, pins, owned_pids, owned_pgid,
                                 proc_root=str(self.tree.proc), sys_root=str(self.tree.sys), sensor_paths=sensor_paths)
            with audit.open("a") as handle:
                handle.write(json.dumps({"helper": helper_pid, "owners": list(owned_pids), "worker": owned_pgid}) + "\n")
            return state
        watch = self.exe.watch_target
        def tick():
            active = self.runner.active
            watch(force=True)
            self.assertIs(self.runner.active, active)
            observed_active.append(active.pid)
        self.runner.tick_check = tick
        self.runner.tick_interval = 0.05
        with mock.patch.object(storage_state, "collect_target_state", observe):
            result = self.runner.run([sys.executable, "-c", "import time; time.sleep(.3); print('worker finished')"], timeout=3)
        self.assertEqual(result.returncode, 0)
        self.assertIn("worker finished", result.stdout)
        self.assertTrue(observed_active)
        rows = [json.loads(line) for line in audit.read_text().splitlines()]
        self.assertTrue(rows)
        for row in rows:
            self.assertEqual(row["owners"], [os.getpid()])
            self.assertNotEqual(row["helper"], os.getpid())
            self.assertIn(row["worker"], observed_active)
        self.assertIsNone(self.runner.active)

    def test_late_target_mount_stops_worker_before_releasing_any_claim(self):
        group = ownership_locks.OwnershipSet(self.runner, str(self.tree.root / "locks"), require_root=False)
        group.claim(self.tree.device, stable=True)
        self.addCleanup(group.close)
        contender_runner = SimpleNamespace(pass_fds=[])
        contender = ownership_locks.OwnershipSet(contender_runner, str(self.tree.root / "locks"), require_root=False)
        self.addCleanup(contender.close)
        original = storage_state.collect_target_state
        worker_pids = []
        def observe(device, pins, owned_pids, owned_pgid, sensor_paths=()):
            # This runs inside the real observer helper and proves inherited
            # lock ownership before raising the newly detected mount conflict.
            try:
                contender.claim(device, stable=True)
            except runtime_errors.CheckError:
                pass
            else:
                raise AssertionError("Live observer lost the target ownership descriptors")
            return original(device, pins, owned_pids, owned_pgid,
                            proc_root=str(self.tree.proc), sys_root=str(self.tree.sys), sensor_paths=sensor_paths)
        def tick():
            worker_pids.append(self.runner.active_pid)
            if not (self.tree.proc / "41001").exists():
                self.tree.process(41001, self.tree.mount("240:0"))
            self.exe.watch_target(force=True)
        self.runner.tick_check = tick
        self.runner.tick_interval = 0.05
        with mock.patch.object(storage_state, "collect_target_state", observe):
            with self.assertRaisesRegex(runtime_errors.CheckError, "mounted"):
                self.runner.run([sys.executable, "-c", "import time; time.sleep(20)"], timeout=3)
        self.assertTrue(worker_pids)
        self.assertIsNone(self.runner.active)
        for pid in worker_pids:
            with self.assertRaises(ProcessLookupError):
                os.kill(pid, 0)
        with self.assertRaisesRegex(runtime_errors.CheckError, "Another job"):
            contender.claim(self.tree.device, stable=True)
        self.assertEqual(self.exe.outcome.coverage, {})
        group.close()
        contender.claim(self.tree.device, stable=True)

    def test_pin_rejects_actual_regular_file_without_retaining_a_descriptor(self):
        target = self.tree.root / "not-a-block-device"
        target.write_bytes(b"ordinary test file")
        with self.assertRaisesRegex(runtime_errors.CheckError, "not the verified block device"):
            self.exe.pin(str(target), "240:0")
        self.assertEqual(self.exe.fds, [])
        self.assertEqual(self.exe.pinned, {})
        self.assertEqual(self.runner.pass_fds, [])

    def test_verified_pin_transfers_fd_from_actual_helper_to_controller(self):
        target = self.tree.root / "synthetic-pin"
        target.write_bytes(b"disposable descriptor-transfer fixture")
        original = self.runner.local_io
        calls = []
        def modeled_block_open(label, callback, **kwargs):
            # Only the descriptor identity is modeled; open, fork, SCM_RIGHTS,
            # child reaping, descriptor retention and reads use real regular I/O.
            def audited_callback():
                with mock.patch.object(os, "fstat", return_value=block_record()):
                    return callback()
            calls.append(label)
            return original(label, audited_callback, **kwargs)
        with mock.patch.object(self.runner, "local_io", modeled_block_open):
            fdpath = self.exe.pin(str(target), "240:0")
            self.assertEqual(self.exe.pin(str(target), "240:0"), fdpath)
        descriptor = int(fdpath.rsplit("/", 1)[-1])
        self.assertEqual(os.read(descriptor, 10), b"disposable")
        self.assertFalse(os.get_inheritable(descriptor))
        self.assertIn(descriptor, self.runner.pass_fds)
        self.assertEqual(self.exe.fds, [descriptor])
        self.assertEqual(len(calls), 1)

    def test_probe_exclusive_open_runs_in_helper_with_verified_flags(self):
        target = self.tree.root / "modeled-block-file"
        target.write_bytes(b"disposable fixture")
        self.tree.device.path = str(target)
        probe = linux_discovery.Probe(self.runner, self.ui)
        audit = self.tree.root / "exclusive-open.json"
        original_local = self.runner.local_io
        original_open = os.open
        calls = []
        def modeled_open(label, callback, **kwargs):
            def observed_open(path, flags, *args, **options):
                audit.write_text(json.dumps({"pid": os.getpid(), "path": path, "flags": flags}))
                return original_open(path, flags, *args, **options)
            def modeled_callback():
                with mock.patch.object(os, "fstat", return_value=block_record()), mock.patch.object(os, "open", observed_open):
                    return callback()
            calls.append((label, kwargs))
            return original_local(label, modeled_callback, **kwargs)
        no_users = models.CommandResult(["fuser", str(target)], 1, "", "", 0.001)
        with mock.patch.object(probe, "discover", return_value=self.tree.device), \
                mock.patch.object(self.runner, "available", return_value=True), \
                mock.patch.object(self.runner, "run", return_value=no_users), \
                mock.patch.object(self.runner, "local_io", modeled_open):
            self.assertIs(probe.revalidate(self.tree.device), self.tree.device)
        observed = json.loads(audit.read_text())
        self.assertNotEqual(observed["pid"], os.getpid())
        self.assertEqual(observed["path"], str(target))
        self.assertEqual(observed["flags"] & os.O_ACCMODE, os.O_RDONLY)
        self.assertTrue(observed["flags"] & os.O_EXCL)
        self.assertTrue(observed["flags"] & os.O_NONBLOCK)
        self.assertEqual(len(calls), 1)
        self.assertGreater(calls[0][1]["timeout"], 0)

    def test_probe_fuser_contract_includes_mapped_management_endpoints(self):
        self.tree.device.sg = "/SYNTHETIC/sg"
        self.tree.device.controller = "/SYNTHETIC/controller"
        probe = linux_discovery.Probe(self.runner, self.ui)
        no_users = models.CommandResult(["fuser"], 1, "", "", 0.001)
        with mock.patch.object(probe, "discover", return_value=self.tree.device), \
                mock.patch.object(self.runner, "available", return_value=True), \
                mock.patch.object(self.runner, "run", return_value=no_users) as command, \
                mock.patch.object(self.runner, "local_io", return_value={"major_minor": "240:0"}):
            probe.revalidate(self.tree.device)
        self.assertEqual(command.call_args.args[0], ["fuser", self.tree.device.path,
                                                    self.tree.device.sg, self.tree.device.controller])

    def test_nvme_controller_is_owned_before_any_native_target_probe(self):
        with LinuxFixture() as fixture:
            new_base = fixture.root / "sys/devices/pci0000:00/0000:00:01.0/nvme/nvme7/nvme7n1"
            new_base.parent.mkdir(parents=True)
            fixture.base.rename(new_base)
            fixture.base = new_base
            fixture.mapping["/sys/dev/block/240:0"] = str(new_base)
            fixture.node_numbers = {"/dev/nvme7n1": (240, 0)}
            fixture.nodes[0].update(name="/dev/nvme7n1", kname="/dev/nvme7n1", tran="nvme", rota=False)
            claimed = []
            def occupied(device, stable=False):
                claimed.append((device.controller, stable))
                raise runtime_errors.CheckError("Another job already owns the mapped controller")
            with mock.patch.object(fixture.probe, "claim", side_effect=occupied):
                with self.assertRaisesRegex(runtime_errors.CheckError, "already owns"):
                    fixture.probe.discover("nvme7n1")
            self.assertEqual(claimed, [("/dev/nvme7", False)])
            self.assertEqual([argv[0] for argv in fixture.runner.history], ["lsblk"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
