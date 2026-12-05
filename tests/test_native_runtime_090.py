"""Production fio supervision on disposable pinned regular files only.

The native backend, argument validator, group observer and inherited ownership
descriptors are real. No test opens a block device, mounts a filesystem, or
attributes queued-kernel completion/persistence to a userspace pause.
"""
import contextlib
import hashlib
import io
import json
import os
from pathlib import Path
import re
import select
import signal
import subprocess
import sys
import tempfile
import time
import unittest

from disktest_core import command_builders
from disktest_core import command_output
from disktest_core import command_runner
from disktest_core import constants
from disktest_core import models
from disktest_core import ownership_locks
from disktest_core import process_supervision
from disktest_core import runtime_errors
from disktest_core import terminal_ui
from test_foundation import ROOT
from test_runtime_090 import fio_tool


def required_engine(runner, name):
    fio = fio_tool()
    version = runner.run([fio, '--version'], display=False, announce=False)
    engines = runner.run([fio, '--enghelp'], display=False, announce=False)
    if version.returncode or engines.returncode or name not in engines.stdout.split():
        raise unittest.SkipTest('Native fio engine is unavailable: ' + name)
    return fio


def reads(pid):
    values = dict(line.split(':', 1) for line in Path('/proc/%s/io' % pid).read_text().splitlines())
    return int(values['syscr'])


def process_start(pid):
    value = Path('/proc/%s/stat' % pid).read_text()
    return int(value[value.rfind(')') + 2:].split()[19])


def direct_target_open(pid, identity):
    """Witness fio's actual O_DIRECT target open, beyond inherited pin/loader I/O."""
    for descriptor in Path('/proc/%s/fd' % pid).iterdir():
        try:
            observed = descriptor.stat()
            if (observed.st_dev, observed.st_ino) != identity:
                continue
            info = Path('/proc/%s/fdinfo/%s' % (pid, descriptor.name)).read_text()
            flags = re.search(r'(?m)^flags:\s*([0-7]+)$', info)
            if flags and int(flags.group(1), 8) & os.O_DIRECT:
                return True
        except (FileNotFoundError, ProcessLookupError):
            continue
    return False


class NativeAsyncRuntime090Tests(unittest.TestCase):
    def test_io_uring_host_availability_stays_distinct_from_completed_coverage(self):
        runner = command_runner.Runner(terminal_ui.UI('never', io.StringIO()), heartbeat=0)
        fio = required_engine(runner, 'io_uring')
        with tempfile.TemporaryDirectory() as temporary:
            target = Path(temporary) / 'ordinary.bin'
            target.write_bytes(bytes(4096))
            descriptor = os.open(str(target), os.O_RDONLY)
            try:
                runner.pass_fds = [descriptor]
                device = models.Device(path='/SYNTHETIC', size=4096, logical=4096,
                                   physical=4096, media='ssd', protocol='nvme')
                config = models.Config(read_engine='io_uring',
                                   tool_features={'fio_engines': ['psync', 'libaio', 'io_uring']})
                argv, length = command_builders.fio_commands(device, '/proc/self/fd/%s' % descriptor,
                                               0, device.size, 'read', config)[0]
                argv[0] = fio
                result = runner.run(argv, timeout=5)
                self.assertEqual(result.actor_state, 'terminated')
                self.assertFalse(result.interrupted or result.timed_out or result.truncated)
                if result.returncode == 0:
                    self.assertEqual(command_builders.fio_coverage(command_output.parse_fio_result(result), length, 'read'), (4096, 0))
                else:
                    # This host can reject the explicitly requested kernel
                    # interface. Accept only its exact initialization failure
                    # plus complete zero-I/O counters; never a generic error.
                    match = re.search(r'^fio: pid=\d+, err=(1|13|38|95)/file:engines/io_uring\.c:\d+, '
                                      r'func=io_queue_init, error=[^\n]+\n', result.stdout)
                    self.assertIsNotNone(match, result.stdout + result.stderr)
                    data = json.loads(result.stdout[match.end():])
                    self.assertEqual(len(data['jobs']), 1)
                    job = data['jobs'][0]
                    self.assertEqual(job['error'], int(match.group(1)))
                    self.assertEqual((job['read']['io_bytes'], job['write']['io_bytes']), (0, 0))
                    with self.assertRaises(runtime_errors.CheckError):
                        command_output.parse_fio_result(result)
                    self.assertEqual(len([argv for argv in runner.history if '--readonly' in argv]), 1,
                                     'Runner itself cannot invent an alternative workload')
            finally:
                runner.pass_fds = []
                os.close(descriptor)

    def test_libaio_exact_coverage_default_and_explicit_depths_with_aligned_tails(self):
        runner = command_runner.Runner(terminal_ui.UI('never', io.StringIO()), heartbeat=0)
        fio = required_engine(runner, 'libaio')
        for sector, protocol, requested, expected in ((512, 'ata', 0, 8), (4096, 'nvme', 0, 16),
                                                       (4096, 'nvme', 1, 1), (4096, 'nvme', 64, 64)):
            with self.subTest(sector=sector, protocol=protocol, depth=requested), \
                    tempfile.TemporaryDirectory() as temporary:
                path = Path(temporary) / 'ordinary.bin'
                size = constants.MIB + sector
                path.write_bytes(b'\xa5' * size)
                before = hashlib.sha256(path.read_bytes()).hexdigest()
                descriptor = os.open(str(path), os.O_RDONLY)
                try:
                    runner.pass_fds = [descriptor]
                    device = models.Device(path='/SYNTHETIC', size=size, logical=sector,
                                       physical=sector, media='ssd', protocol=protocol)
                    config = models.Config(read_depth=requested,
                                       tool_features={'fio_engines': ['psync', 'libaio']})
                    total = 0
                    jobs = command_builders.fio_commands(device, '/proc/self/fd/%s' % descriptor, 0, size, 'read', config)
                    self.assertEqual([length for _argv, length in jobs], [constants.MIB, sector])
                    for argv, length in jobs:
                        self.assertIn('--ioengine=libaio', argv)
                        self.assertIn('--iodepth=%s' % expected, argv)
                        self.assertIn('--direct=1', argv)
                        self.assertIn('--thread=1', argv)
                        argv[0] = fio
                        result = runner.run(argv, timeout=10)
                        self.assertEqual(result.returncode, 0, result.stderr)
                        self.assertEqual(result.actor_state, 'terminated')
                        total += command_builders.fio_coverage(command_output.parse_fio_result(result), length, 'read')[0]
                    self.assertEqual(total, size)
                    self.assertEqual(hashlib.sha256(path.read_bytes()).hexdigest(), before)
                finally:
                    runner.pass_fds = []
                    os.close(descriptor)

    def test_libaio_submission_pause_resume_keeps_exact_pin_and_lock(self):
        runner = command_runner.Runner(terminal_ui.UI('never', io.StringIO()), heartbeat=.05)
        fio = required_engine(runner, 'libaio')
        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary) / 'ordinary.bin'
            size = 512 * 1024
            path.write_bytes(b'x' * size)
            descriptor = os.open(str(path), os.O_RDONLY)
            target_identity = (path.stat().st_dev, path.stat().st_ino)
            input_read, input_write = os.pipe()
            lock = ownership_locks.Ownership('native-async-fixture', str(Path(temporary) / 'locks'), require_root=False)
            lock.acquire()
            try:
                runner.pass_fds = [descriptor, lock.fd]
                runner.interactive = True
                runner.pause_mode = 'worker'
                runner._interactive_input = lambda: input_read
                runner.tick_interval = .02
                runner.cancel_grace, runner.kill_grace = .1, .3
                config = models.Config(tool_features={'fio_engines': ['psync', 'libaio']})
                device = models.Device(path='/SYNTHETIC', size=size, logical=4096,
                                   physical=4096, media='ssd', protocol='nvme')
                argv, length = command_builders.fio_commands(device, '/proc/self/fd/%s' % descriptor,
                                               0, size, 'read', config)[0]
                argv[0] = fio
                argv.append('--rate=131072')
                observed = {'phase': 'start'}
                def inspect():
                    phase, now = observed['phase'], time.monotonic()
                    if phase == 'start' and direct_target_open(runner.active_pid, target_identity):
                        observed.update(phase='running', before=reads(runner.active_pid), at=now)
                    elif phase == 'running' and now - observed['at'] >= .25:
                        current = reads(runner.active_pid)
                        if current <= observed['before']:
                            return
                        for fd in (descriptor, lock.fd):
                            parent, child = os.fstat(fd), os.stat('/proc/%s/fd/%s' % (runner.active_pid, fd))
                            self.assertEqual((parent.st_dev, parent.st_ino), (child.st_dev, child.st_ino))
                        other = ownership_locks.Ownership(lock.key, lock.directory, require_root=False)
                        with self.assertRaisesRegex(runtime_errors.CheckError, 'already owns'):
                            other.acquire()
                        observed.update(phase='pause-requested', active_delta=current - observed['before'])
                        os.kill(os.getpid(), signal.SIGINT)
                    elif phase == 'pause-requested' and runner.state == 'paused':
                        observed.update(phase='paused', before=reads(runner.active_pid), at=now)
                    elif phase == 'paused' and now - observed['at'] >= .3:
                        observed.update(phase='resume-requested', pause_delta=reads(runner.active_pid) - observed['before'])
                        os.write(input_write, b'yes\n')
                    elif phase == 'resume-requested' and runner.state == 'running':
                        observed.update(phase='resumed', before=reads(runner.active_pid), at=now)
                    elif phase == 'resumed' and now - observed['at'] >= .3:
                        observed.update(phase='stop-requested', resume_delta=reads(runner.active_pid) - observed['before'])
                        os.kill(os.getpid(), signal.SIGTERM)
                runner.tick_check = inspect
                result = runner.run(argv, timeout=6)
                self.assertEqual(length, size)
                self.assertEqual(observed['phase'], 'stop-requested')
                self.assertGreater(observed['active_delta'], 0)
                self.assertEqual(observed['pause_delta'], 0)
                self.assertGreater(observed['resume_delta'], 0)
                self.assertTrue(result.interrupted)
                self.assertEqual(result.stop_kind, 'operator-interruption')
                self.assertEqual(result.actor_state, 'terminated')
                self.assertIsNone(runner.active)
                with self.assertRaises(runtime_errors.CheckError):
                    command_output.parse_fio_result(result)
            finally:
                runner.pass_fds = []
                lock.close()
                for fd in (descriptor, input_read, input_write):
                    os.close(fd)
            with ownership_locks.Ownership(lock.key, lock.directory, require_root=False):
                pass

    def test_killed_fio_leader_has_no_surviving_job_or_credited_range(self):
        runner = command_runner.Runner(terminal_ui.UI('never', io.StringIO()), heartbeat=.05)
        fio = required_engine(runner, 'libaio')
        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary) / 'ordinary.bin'
            path.write_bytes(bytes(512 * 1024))
            descriptor = os.open(str(path), os.O_RDONLY)
            target_identity = (path.stat().st_dev, path.stat().st_ino)
            try:
                runner.pass_fds = [descriptor]
                runner.tick_interval = .02
                config = models.Config(tool_features={'fio_engines': ['psync', 'libaio']})
                device = models.Device(path='/SYNTHETIC', size=512 * 1024, logical=4096,
                                   physical=4096, media='ssd', protocol='nvme')
                argv, _length = command_builders.fio_commands(device, '/proc/self/fd/%s' % descriptor,
                                                0, device.size, 'read', config)[0]
                argv[0] = fio
                argv.append('--rate=65536')
                observed = {}
                def interrupt():
                    if not observed and direct_target_open(runner.active_pid, target_identity):
                        observed.update(pid=runner.active_pid, before=reads(runner.active_pid))
                    elif observed and not observed.get('killed') and reads(runner.active_pid) > observed['before']:
                        observed['killed'] = True
                        os.kill(runner.active_pid, signal.SIGKILL)
                runner.tick_check = interrupt
                result = runner.run(argv, timeout=3)
                self.assertTrue(observed.get('killed'))
                self.assertEqual(result.returncode, -signal.SIGKILL)
                self.assertEqual(result.actor_state, 'terminated')
                self.assertFalse(process_supervision.owned_group_states(observed['pid']))
                self.assertIsNone(runner.active)
                with self.assertRaises(runtime_errors.CheckError):
                    command_output.parse_fio_result(result)
            finally:
                runner.pass_fds = []
                os.close(descriptor)

    def test_native_fio_keeps_cooperative_lock_after_controller_is_killed(self):
        fio = required_engine(command_runner.Runner(terminal_ui.UI('never', io.StringIO()), heartbeat=0), 'libaio')
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            target = root / 'ordinary.bin'
            target.write_bytes(bytes(512 * 1024))
            locks = root / 'locks'
            source = ('import importlib.util,sys,os,io,json,time\n'
                'sys.path.insert(0,%r);sys.path.insert(0,%r);import runtime_fixture as d\n' % (str(ROOT),str(ROOT / 'tests')) +
                'lock=d.Ownership("native-controller-loss",%r,require_root=False);lock.acquire()\n' % str(locks) +
                'fd=os.open(%r,os.O_RDONLY)\n' % str(target) +
                'r=d.Runner(d.UI("never",io.StringIO()),heartbeat=.1);r.pass_fds=[fd,lock.fd];r.tick_interval=.02\n'
                'dev=d.Device(path="/SYNTHETIC",size=524288,logical=4096,physical=4096,media="ssd",protocol="nvme")\n'
                'argv,_=d.fio_commands(dev,"/proc/self/fd/"+str(fd),0,dev.size,"read",d.Config(tool_features={"fio_engines":["psync","libaio"]}))[0]\n'
                'argv[0]=%r;argv.append("--rate=65536")\n' % fio +
                'reported=[]\n'
                'def inspect():\n'
                ' if not reported:\n'
                '  print("READY "+json.dumps({"pid":r.active_pid,"lock_fd":lock.fd,"target_fd":fd}),flush=True);reported.append(True)\n'
                'r.tick_check=inspect\nr.run(argv,timeout=12)\n')
            controller = subprocess.Popen([sys.executable, '-c', source], stdout=subprocess.PIPE,
                                          stderr=subprocess.PIPE, start_new_session=True)
            worker = None
            start_ticks = None
            try:
                ready, _, _ = select.select([controller.stdout], [], [], 6)
                self.assertTrue(ready, 'controller must publish the actual managed PID')
                line = controller.stdout.readline().decode()
                self.assertTrue(line.startswith('READY '), line)
                detail = json.loads(line[len('READY '):])
                worker = detail['pid']
                start_ticks = process_start(worker)
                deadline = time.monotonic() + 5
                target_identity = (target.stat().st_dev, target.stat().st_ino)
                while not direct_target_open(worker, target_identity) and time.monotonic() < deadline:
                    time.sleep(.02)
                self.assertTrue(direct_target_open(worker, target_identity), 'native worker must open the target with O_DIRECT')
                baseline = reads(worker)
                while reads(worker) <= baseline and time.monotonic() < deadline:
                    time.sleep(.02)
                self.assertGreater(reads(worker), baseline, 'actual fio submissions must precede controller loss')
                self.assertTrue(Path('/proc/%s/fd/%s' % (worker, detail['lock_fd'])).exists())
                controller.kill()
                controller.wait(timeout=3)
                self.assertEqual(process_start(worker), start_ticks)
                other = ownership_locks.Ownership('native-controller-loss', str(locks), require_root=False)
                with self.assertRaisesRegex(runtime_errors.CheckError, 'already owns'):
                    other.acquire()
                baseline = reads(worker)
                time.sleep(.25)
                self.assertGreater(reads(worker), baseline, 'surviving native worker must retain the lock while submitting')
            finally:
                if controller.poll() is None:
                    controller.kill()
                controller.wait(timeout=3)
                if worker is not None:
                    try:
                        if process_start(worker) == start_ticks:
                            os.killpg(worker, signal.SIGKILL)
                    except (FileNotFoundError, ProcessLookupError):
                        pass
                    deadline = time.monotonic() + 5
                    while process_supervision.owned_group_states(worker) and time.monotonic() < deadline:
                        time.sleep(.02)
                    self.assertFalse(process_supervision.owned_group_states(worker), 'fixture cleanup must settle the actual native group')
                controller.stdout.close()
                controller.stderr.close()
            with ownership_locks.Ownership('native-controller-loss', str(locks), require_root=False):
                pass


if __name__ == '__main__':
    unittest.main()
