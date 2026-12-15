"""Advisory startup preserves argv, privilege boundaries and actual child custody."""
import ctypes
import errno
import importlib.util
import json
import os
from pathlib import Path
import signal
import subprocess
import sys
import tempfile
import time
import unittest
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
SOURCE = ROOT / "tools/disktest_launcher.py"
SPEC = importlib.util.spec_from_file_location("launcher090", SOURCE)
launcher = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(launcher)


class LauncherTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="disktest-launch-")
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.engine = self.root / "engine with space.py"
        self.engine.write_text("import sys,json\nprint(json.dumps({'argv':sys.argv[1:],'stdin':sys.stdin.read()}))\nsys.exit(7)\n")
        self.config = self.root / "launcher.json"
        self.settings = {"schema": 1, "engine": self.engine.name, "interpreter": sys.executable,
                         "inventory": True, "inventory_seconds": 0.25, "provider": None}
        self.save()

    def save(self):
        self.config.write_text(json.dumps(self.settings))

    def test_noninteractive_calls_preserve_every_argv_element_stdin_and_status(self):
        marker = self.root / "provider-ran"
        provider = self.root / "provider.py"
        provider.write_text("from pathlib import Path\nPath(%r).touch()\n" % str(marker))
        self.settings["provider"] = {"argv": [sys.executable, str(provider)], "ownership": "external"}
        self.save()
        values = ["", "space and ünicode", "$(touch forbidden)", "--version", "--", "-operand"]
        result = subprocess.run([sys.executable, "-I", "-S", str(SOURCE), "--config", str(self.config), "--"] + values,
                                input="original input\n", text=True, capture_output=True, timeout=5)
        self.assertEqual(result.returncode, 7, result.stderr)
        self.assertEqual(json.loads(result.stdout), {"argv": values, "stdin": "original input\n"})
        self.assertFalse(marker.exists())

    def test_noninteractive_explicit_inventory_still_preserves_machine_output(self):
        result = subprocess.run([sys.executable, str(SOURCE), "--config", str(self.config), "--inventory", "--", "--doctor"],
                                input="", text=True, capture_output=True, timeout=5)
        self.assertEqual(result.returncode, 7, result.stderr)
        self.assertEqual(json.loads(result.stdout)["argv"], ["--doctor"])

    def test_core_advisory_defaults_are_versioned_and_not_custody_proof(self):
        self.assertEqual(launcher.load_config(self.config)["core_inventory"], "auto")
        self.settings["schema"] = 2
        self.save()
        with self.assertRaises(launcher.LaunchError):
            launcher.load_config(self.config)
        self.settings["core_inventory"] = "not-supported"
        self.save()
        with self.assertRaises(launcher.LaunchError):
            launcher.load_config(self.config)
        for mode, terminal, uid, arguments, marker, listing in (
                ("auto", True, 1000, [], "none:legacy-listing", True),
                ("auto", True, 0, [], None, True),
                ("auto", False, 1000, [], None, False),
                ("auto", True, 1000, ["--inventory", "kernel"], None, False),
                ("none", False, 1000, ["config", "show"], "none:configured", False)):
            with self.subTest(mode=mode, terminal=terminal, uid=uid, arguments=arguments):
                self.settings["core_inventory"] = mode
                self.save()
                with mock.patch.dict(os.environ, {launcher.ADVISORY_DEFAULT: "none:inherited"}), \
                        mock.patch.object(launcher.os, "geteuid", return_value=uid), \
                        mock.patch.object(launcher, "trusted_path", return_value=True), \
                        mock.patch.object(launcher, "interactive", return_value=terminal), \
                        mock.patch.object(launcher, "inventory") as provider, \
                        mock.patch.object(launcher.os, "execve") as engine:
                    self.assertEqual(launcher.main(["--config", str(self.config), "--"] + arguments), 0)
                    self.assertEqual(provider.called, listing)
                    call = engine.call_args[0]
                    self.assertEqual(call[1][4:], arguments)
                    self.assertEqual(call[2].get(launcher.ADVISORY_DEFAULT), marker)
                    self.assertEqual(os.environ.get(launcher.ADVISORY_DEFAULT), "none:inherited")

    def test_provider_configuration_is_literal_and_malformed_optional_provider_falls_back(self):
        self.settings["provider"] = {"argv": [str(self.root / "a;$(bad)"), "", "quoted ' text"], "ownership": "external"}
        self.save()
        self.assertEqual(launcher.load_config(self.config)["provider"]["argv"], self.settings["provider"]["argv"])
        self.settings["provider"] = {"argv": "eval me"}
        self.save()
        data = launcher.load_config(self.config)
        self.assertIsNone(data["provider"])
        self.assertIn("Malformed", data["provider_error"])

    def test_invalid_engine_config_and_writable_elevated_paths_fail(self):
        self.settings["schema"] = 999
        self.save()
        with self.assertRaises(launcher.LaunchError):
            launcher.load_config(self.config)
        self.settings["schema"] = 1
        self.save()
        os.chmod(str(self.engine), 0o666)
        with mock.patch.object(launcher.os, "geteuid", return_value=0):
            with self.assertRaisesRegex(launcher.LaunchError, "administrator-owned"):
                launcher.engine_argv(launcher.load_config(self.config), [])

    def test_elevated_path_rejects_user_owned_lexical_links_even_to_trusted_files(self):
        # Synthetic ownership lets this run under any test UID. The real
        # temporary symlink/path resolution still occurs; no process launches.
        original_stat, original_lstat = Path.stat, Path.lstat
        leaf = self.root / 'replaceable-config'
        leaf.symlink_to(self.config)
        alias = self.root / 'replaceable-directory'
        secure = self.root / 'secure'
        secure.mkdir()
        (secure / 'config.json').write_text(self.config.read_text())
        alias.symlink_to(secure, target_is_directory=True)
        self.root.chmod(0o1777)
        def admin_stat(path, *args, **kwargs):
            values = list(original_stat(path, *args, **kwargs))
            values[4] = 0
            return os.stat_result(values)
        for path, mutable in ((leaf, leaf), (alias / 'config.json', alias)):
            with self.subTest(path=path):
                def lexical_stat(item, *args, **kwargs):
                    values = list(original_lstat(item, *args, **kwargs))
                    values[4] = 1001 if item == mutable else 0
                    return os.stat_result(values)
                with mock.patch.object(Path, 'stat', admin_stat), mock.patch.object(Path, 'lstat', lexical_stat):
                    self.assertFalse(launcher.trusted_path(path), 'followed target ownership cannot authorize a replaceable lexical link')
        def admin_lstat(path, *args, **kwargs):
            values = list(original_lstat(path, *args, **kwargs))
            values[4] = 0
            return os.stat_result(values)
        with mock.patch.object(Path, 'stat', admin_stat), mock.patch.object(Path, 'lstat', admin_lstat):
            self.assertTrue(launcher.trusted_path(leaf), 'administrator-owned links under the checked sticky boundary remain valid')

    def test_elevated_inventory_never_executes_a_provider_or_native_route(self):
        data = launcher.load_config(self.config)
        data["provider"] = {"argv": ["untrusted"], "ownership": "external"}
        with mock.patch.object(launcher.os, "geteuid", return_value=0), mock.patch.object(launcher.custody, "InventorySupervisor") as supervisor:
            launcher.inventory(data)
        supervisor.assert_not_called()

    def test_recursive_provider_inode_and_launcher_reentry_are_refused(self):
        link = self.root / "provider-link"
        os.link(str(self.engine), str(link))
        self.assertTrue(launcher.provider_is_recursive([sys.executable, str(link)], str(self.engine)))
        with mock.patch.dict(os.environ, {launcher.REENTRY: "1"}), mock.patch.object(launcher.os, "execve") as execute:
            self.assertEqual(launcher.main(["--config", str(self.config), "--"]), 125)
        execute.assert_not_called()

    def test_ordinary_failure_falls_back_in_order_and_cancellation_does_not(self):
        data = launcher.load_config(self.config)
        data["provider"] = {"argv": ["/deliberately/missing"], "ownership": "external"}
        fake = mock.MagicMock()
        fake.__enter__.return_value = fake
        fake.run.side_effect = [7, 0]
        fake.cancelled = 0
        with mock.patch.object(launcher.os, "geteuid", return_value=1000), mock.patch.object(launcher.custody, "InventorySupervisor", return_value=fake), mock.patch.object(launcher, "native_inventory_argv", return_value=["/native"]):
            launcher.inventory(data)
            self.assertEqual([call.args[0] for call in fake.run.call_args_list], [["/deliberately/missing"], ["/native"]])
            fake.run.reset_mock()
            fake.run.side_effect = [130]
            with self.assertRaises(launcher.InventoryCancelled):
                launcher.inventory(data)
            self.assertEqual(fake.run.call_count, 1)

    def test_missing_every_inventory_route_still_returns_without_selecting_a_target(self):
        data = launcher.load_config(self.config)
        with mock.patch.object(launcher.os, "geteuid", return_value=1000), mock.patch.object(launcher, "native_inventory_argv", return_value=None), mock.patch.object(launcher, "kernel_inventory", return_value=False):
            self.assertIsNone(launcher.inventory(data))

    def test_unavailable_custody_with_no_actor_can_use_kernel_inventory_and_engine(self):
        with mock.patch.object(launcher.os, "geteuid", return_value=1000), mock.patch.object(launcher, "interactive", return_value=True), mock.patch.object(launcher.custody, "pidfd_open", side_effect=OSError(errno.ENOSYS, "unsupported")), mock.patch.object(launcher, "kernel_inventory", return_value=True) as kernel, mock.patch.object(launcher.custody.subprocess, "Popen") as spawn, mock.patch.object(launcher.os, "execve") as engine:
            self.assertEqual(launcher.main(["--config", str(self.config), "--"]), 0)
        kernel.assert_called_once_with()
        spawn.assert_not_called()
        engine.assert_called_once()

    def test_unavailable_custody_with_an_existing_child_never_falls_back(self):
        data = launcher.load_config(self.config)
        child = subprocess.Popen([sys.executable, "-c", "import time;time.sleep(20)"])
        try:
            with mock.patch.object(launcher.os, "geteuid", return_value=1000), mock.patch.object(launcher.custody, "pidfd_open", side_effect=OSError(errno.ENOSYS, "unsupported")), mock.patch.object(launcher, "kernel_inventory") as kernel:
                with self.assertRaises(launcher.UnknownActivity):
                    launcher.inventory(data)
                with self.assertRaises(launcher.InventoryUnavailable):
                    launcher.inventory(data, child.pid, str(self.root / 'unused'))
            kernel.assert_not_called()
        finally:
            child.kill()
            child.wait()

    def test_unknown_started_activity_is_not_an_unavailable_capability_fallback(self):
        data = launcher.load_config(self.config)
        data["provider"] = {"argv": ["provider"], "ownership": "external"}
        with mock.patch.object(launcher.os, "geteuid", return_value=1000), mock.patch.object(launcher.custody.InventorySupervisor, "run", side_effect=launcher.UnknownActivity("owned activity unknown")), mock.patch.object(launcher, "kernel_inventory") as kernel:
            with self.assertRaisesRegex(launcher.UnknownActivity, "owned activity unknown"):
                launcher.inventory(data)
        kernel.assert_not_called()

    def test_actual_detached_closed_pipe_child_is_stopped_before_return(self):
        heartbeat = self.root / "heartbeat"
        provider = self.root / "detach.py"
        provider.write_text("""import os,time
# Exercise startup that takes longer than the measured cleanup stimulus.
time.sleep(.25)
if os.fork(): os._exit(0)
os.setsid()
os.close(1)
os.close(2)
fd=os.open(%r,os.O_WRONLY|os.O_CREAT|os.O_APPEND,0o600)
for i in range(1000):
 os.write(fd,b"x")
 time.sleep(.01)
""" % str(heartbeat))

        class ObservedStart(launcher.custody.InventorySupervisor):
            def wait(self, pid, route_seconds):
                # Exercise a real deadline on an already detached worker. A
                # timeout before Python starts cannot demonstrate this case.
                until = time.monotonic() + 3
                while not (heartbeat.exists() and heartbeat.stat().st_size):
                    if time.monotonic() >= until:
                        raise AssertionError("Detached fixture never signalled readiness")
                    time.sleep(.01)
                self.ready = time.monotonic()
                return super().wait(pid, route_seconds)

        with ObservedStart(5) as supervisor:
            self.assertEqual(supervisor.run([sys.executable, "-I", "-S", str(provider)], .2), 124)
            self.assertFalse(launcher.custody.owned_processes())
        self.assertLess(time.monotonic() - supervisor.ready, 2.7)
        before = heartbeat.read_bytes()
        self.assertTrue(before)
        time.sleep(.08)
        self.assertEqual(heartbeat.read_bytes(), before)

    def test_actual_success_waits_for_detached_child_natural_completion(self):
        marker = self.root / "done"
        provider = self.root / "detach-success.py"
        provider.write_text("import os,time\nfrom pathlib import Path\nif os.fork(): os._exit(0)\nos.setsid()\nos.close(1)\nos.close(2)\ntime.sleep(.15)\nPath(%r).touch()\n" % str(marker))
        with launcher.custody.InventorySupervisor(2) as supervisor:
            self.assertEqual(supervisor.run([sys.executable, str(provider)], 1), 0)
            self.assertTrue(marker.exists())
            self.assertFalse(launcher.custody.owned_processes())

    def test_supervisor_restores_signal_handlers_and_preserves_nonzero_status(self):
        handlers = {sig: signal.getsignal(sig) for sig in (signal.SIGINT, signal.SIGTERM, signal.SIGHUP)}
        with launcher.custody.InventorySupervisor(1) as supervisor:
            self.assertEqual(supervisor.run([sys.executable, "-c", "raise SystemExit(19)"], 1), 19)
        self.assertEqual(handlers, {sig: signal.getsignal(sig) for sig in handlers})

    def test_stop_signals_owned_children_through_stable_kernel_handles(self):
        ready = self.root / "signal-ready"
        child = subprocess.Popen([sys.executable, "-c",
            "import signal,time;from pathlib import Path;signal.signal(signal.SIGTERM,signal.SIG_IGN);Path(%r).touch();time.sleep(20)" % str(ready)],
            stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        try:
            deadline = time.monotonic() + 2
            while not ready.exists() and time.monotonic() < deadline:
                time.sleep(.01)
            self.assertTrue(ready.exists())
            with launcher.custody.InventorySupervisor(2) as supervisor:
                with mock.patch.object(launcher.os, "kill", side_effect=AssertionError("numeric PID signals are not identity safe")):
                    supervisor.stop()
                self.assertIn(child.pid, supervisor.statuses)
                child.returncode = supervisor.statuses[child.pid]
                self.assertFalse(supervisor.children_present)
        finally:
            if child.returncode is None:
                child.kill()
                child.wait()

    def test_pidfd_support_is_required_before_provider_launch(self):
        with mock.patch.object(launcher.custody, "pidfd_open", side_effect=OSError(errno.ENOSYS, "unsupported"), create=True), mock.patch.object(launcher.custody.subprocess, "Popen") as spawn:
            with self.assertRaisesRegex(launcher.LaunchError, "pidfd"):
                with launcher.custody.InventorySupervisor(1) as supervisor:
                    supervisor.run(["provider-must-not-start"], 1)
        spawn.assert_not_called()

    def test_pidfd_child_wait_support_is_required_before_provider_launch(self):
        with mock.patch.object(launcher.custody, "child_status", side_effect=OSError(errno.EINVAL, "P_PIDFD unsupported")), mock.patch.object(launcher.custody.subprocess, "Popen") as spawn:
            with self.assertRaisesRegex(launcher.LaunchError, "pidfd"):
                with launcher.custody.InventorySupervisor(1) as supervisor:
                    supervisor.run(["provider-must-not-start"], 1)
        spawn.assert_not_called()

    def test_custody_preflight_never_launches_provider_or_engine(self):
        with mock.patch.object(launcher.custody.subprocess, "Popen") as spawn, mock.patch.object(launcher.os, "execve") as engine:
            self.assertEqual(launcher.main(["--check-inventory-custody"]), 0)
            self.assertEqual(launcher.main(["--check-inventory-custody", "--", "--version"]), 125)
        spawn.assert_not_called()
        engine.assert_not_called()

    def test_kernel_child_ownership_refuses_unrelated_process_even_with_matching_snapshot(self):
        record = launcher.custody.process_record(os.getpid())
        with mock.patch.object(launcher.custody, "pidfd_send_signal", create=True) as send:
            self.assertFalse(launcher.custody.signal_owned_child(os.getpid(), record, signal.SIGTERM))
        send.assert_not_called()

    def test_reaped_child_handle_cannot_signal_a_later_numeric_identity(self):
        child = subprocess.Popen([sys.executable, "-c", "pass"])
        descriptor = None
        try:
            descriptor = launcher.custody.pidfd_open(child.pid)
            child.wait(timeout=2)
            with mock.patch.object(launcher.os, "kill", side_effect=AssertionError("numeric PID fallback")):
                with self.assertRaises(ProcessLookupError):
                    launcher.custody.pidfd_send_signal(descriptor, signal.SIGTERM)
        finally:
            if descriptor is not None:
                os.close(descriptor)
            if child.returncode is None:
                child.kill()
                child.wait()

    def test_changed_observed_identity_cannot_authorize_a_signal(self):
        child = subprocess.Popen([sys.executable, "-c", "import time;time.sleep(20)"])
        try:
            record = launcher.custody.process_record(child.pid)
            stale = (record[0], record[1] - 1, record[2])
            with mock.patch.object(launcher.custody, "pidfd_send_signal") as send:
                self.assertFalse(launcher.custody.signal_owned_child(child.pid, stale, signal.SIGTERM))
            send.assert_not_called()
        finally:
            child.kill()
            child.wait()

    def test_route_status_preserves_first_reap_and_resets_before_next_launch(self):
        supervisor = launcher.custody.InventorySupervisor(2)
        with mock.patch.object(launcher.os, "waitpid", side_effect=[(99999, 7 << 8), (99999, 9 << 8), ChildProcessError()]):
            supervisor.reap()
        self.assertEqual(supervisor.statuses[99999], 7)
        with supervisor:
            self.assertEqual(supervisor.run([sys.executable, "-c", "raise SystemExit(19)"], 1), 19)
            self.assertNotIn(99999, supervisor.statuses)

    def test_python38_adapters_use_available_libc_and_verified_syscall_abi(self):
        real_libc = ctypes.CDLL(None, use_errno=True)
        class SyscallOnly:
            syscall = real_libc.syscall
        for backend in (real_libc, SyscallOnly()):
            with self.subTest(backend=type(backend).__name__):
                child = subprocess.Popen([sys.executable, "-c", "import time;time.sleep(20)"])
                descriptor = None
                try:
                    with mock.patch.object(launcher.os, "pidfd_open", None, create=True), mock.patch.object(launcher.signal, "pidfd_send_signal", None, create=True), mock.patch.object(launcher.custody.ctypes, "CDLL", return_value=backend):
                        descriptor = launcher.custody.pidfd_open(child.pid)
                        launcher.custody.pidfd_send_signal(descriptor, signal.SIGTERM)
                    self.assertEqual(child.wait(timeout=2), -signal.SIGTERM)
                finally:
                    if descriptor is not None:
                        os.close(descriptor)
                    if child.returncode is None:
                        child.kill()
                        child.wait()

    def test_python38_unknown_syscall_abi_refuses_numeric_fallback(self):
        class NoPidfdLibc:
            pass
        with mock.patch.object(launcher.os, "pidfd_open", None, create=True), mock.patch.object(launcher.custody.ctypes, "CDLL", return_value=NoPidfdLibc()), mock.patch.object(launcher.os, "uname", return_value=mock.Mock(machine="unqualified-architecture")):
            with self.assertRaises(OSError) as error:
                launcher.custody.pidfd_open(os.getpid())
        self.assertEqual(error.exception.errno, errno.ENOSYS)

    def test_term_is_queued_before_continuing_an_owned_stopped_child(self):
        child = subprocess.Popen([sys.executable, "-c", "import time;time.sleep(20)"])
        try:
            record = launcher.custody.process_record(child.pid)
            with mock.patch.object(launcher.custody, "pidfd_send_signal") as send:
                self.assertTrue(launcher.custody.signal_owned_child(child.pid, record, signal.SIGTERM))
            self.assertEqual([call.args[1] for call in send.call_args_list], [signal.SIGTERM, signal.SIGCONT])
        finally:
            child.kill()
            child.wait()

    def test_no_interactive_control_input_cannot_continue_after_cancel(self):
        with mock.patch.object(launcher, "interactive", return_value=False):
            self.assertFalse(launcher.resume_after_interrupt())


if __name__ == "__main__":
    unittest.main()
