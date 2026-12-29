"""A04/A12/A23/A24. A live control panel cannot settle a blocked system call."""
from dataclasses import replace
import os
import signal
import threading
from unittest import TestCase
from unittest.mock import patch

from disktest import execution
from disktest.controls import Actor
from disktest.simulation.direct_fixture import trial
from .test_direct_order import prepare


class SlowCall(TestCase):
    def exercise(self, operation, answer):
        opened = threading.Event()
        snapshots, returned, launches = [], [], []
        delayed = []
        main = threading.get_ident()

        def show(session, now):
            self.assertEqual(threading.get_ident(),main)
            snapshots.append((session.active,session.actor,session.decision().grade,tuple(returned)))
            opened.set()

        with trial(request_bytes=8192) as (order, image, records, *rest):
            ui = prepare(order)
            original = getattr(os,operation) if operation != "command" else order.owner.host_access.submit

            def blocked(*args):
                s = ui.session
                if s and s.active and args[0] == order.owner.disk_fd:
                    method = s.active.action.method
                    launches.append((method,s.active.sequence))
                    if not delayed:
                        delayed.append(s.active)
                        os.kill(os.getpid(),signal.SIGINT)
                        returned.append(opened.wait(1.5))
                return original(*args)

            if operation == "command":
                mock = patch.object(order.owner,"host_access",replace(order.owner.host_access,submit=blocked))
            else:
                mock = patch.object(os,operation,blocked)
            with mock, patch.object(execution,"_ready",return_value=True):
                execution.run_session(lambda:order.start(ui,ui.preview), submit=order.submit,
                    transfer=order.transfer,show=show,prompt=lambda p:answer,
                    repaint=lambda *args:None,interactive=True,
                    suspend=lambda s:s.lost or s.possible or s.concerns or s.sequence>32)
            self.assertEqual(returned,[True],operation)
            self.assertEqual(snapshots[0],(delayed[0],Actor.PAUSE_REQUESTED,None,()))
            self.assertIsNone(ui.session.active)
            if answer == "resume":
                self.assertEqual(ui.session.decision().grade,"PASS")
            else:
                self.assertIsNone(ui.session.decision().grade)
                self.assertNotIn("zero",[m for m,n in launches])
            return launches

    def test_resume_during_a_delayed_request_does_not_issue_the_operation_twice(self):
        for op in ("pwritev","preadv","fsync","command"):
            with self.subTest(op=op):
                launches = self.exercise(op,"resume")
                if op == "pwritev":
                    self.assertEqual(sum(m=="write" for m,_ in launches),1)
                    self.assertEqual(sum(m=="zero" for m,_ in launches),8)

    def test_end_while_a_sample_write_is_blocked_waits_for_the_receipt(self):
        self.assertEqual(self.exercise("pwritev","end"),[("write",2)])


class WorkerLifetime(TestCase):
    def test_one_proven_helper_per_order_and_no_other_task_can_inherit_its_exception(self):
        from disktest import inflight
        with patch.object(inflight,"_shared_files",return_value=True), inflight.Foreground(lambda **kw: None):
            threads = [inflight.call(threading.current_thread) for _ in range(50)]
            helper = threads[0]
            self.assertIsNot(helper,threading.current_thread())
            self.assertTrue(all(item is helper for item in threads))
            caller, tid = str(os.getpid()),str(helper.native_id)
            self.assertTrue(inflight.parked_helper(caller,tid))
            self.assertFalse(inflight.parked_helper(str(os.getpid()+1),tid))
            self.assertFalse(inflight.parked_helper(caller,str(helper.native_id+1)))
            with patch.object(inflight,"_shared_files",return_value=False):
                self.assertFalse(inflight.parked_helper(caller,tid))
        self.assertFalse(helper.is_alive())
        self.assertFalse(inflight.parked_helper(caller,tid))
        self.assertIs(inflight.call(threading.current_thread),threading.current_thread())

    def test_without_table_proof_no_helper_survives_the_request(self):
        from disktest import inflight
        with patch.object(inflight,"_shared_files",return_value=False), inflight.Foreground(lambda **kw: None):
            for _ in range(4):
                self.assertFalse(inflight.call(threading.current_thread).is_alive())

    def test_control_failure_drains_the_only_writer_before_unwinding(self):
        from disktest import inflight
        started, release, finished = (threading.Event() for _ in range(3))
        def write():
            started.set()
            if release.wait(2):
                finished.set()

        def broken(*,live):
            self.assertTrue(live and started.wait(1))
            with self.assertRaisesRegex(RuntimeError,"one direct call"):
                inflight.call(self.fail)
            release.set()
            raise BrokenPipeError()

        with patch.object(inflight,"_shared_files",return_value=True), inflight.Foreground(broken):
            with self.assertRaisesRegex(RuntimeError,"control panel") as raised:
                inflight.call(write)
            self.assertIsInstance(raised.exception.__cause__,BrokenPipeError)
            self.assertTrue(finished.is_set())

    def test_only_returned_command_timeouts_are_missing_health_data(self):
        import errno
        from types import SimpleNamespace
        from disktest import sas_capture,sas_wire
        before = SimpleNamespace(observations=(object(),))
        def timeout(*args):
            raise TimeoutError(errno.ETIMEDOUT,"command timed out")
        def returned(name):
            return sas_wire._checked(timeout,18,None)
        for reader,error in ((returned,sas_capture.MissingTelemetry),(timeout,TimeoutError)):
            with self.subTest(reader=reader.__name__),self.assertRaises(error):
                sas_capture.health_read(before,reader,[])("supported")

    def test_native_error_survives_the_handoff_and_is_never_a_poll_timeout(self):
        import ctypes
        import errno
        from disktest import inflight, sas_wire
        seen = []
        def failure(fd,header):
            seen.append(fd)
            ctypes.set_errno(errno.ETIMEDOUT)
            return -1
        with inflight.Foreground(lambda **kw: None):
            with self.assertRaises(TimeoutError) as caught:
                inflight.call(sas_wire._checked,failure,18,None)
        self.assertEqual(caught.exception.errno,errno.ETIMEDOUT)
        self.assertEqual(seen,[18])


class QueuedCall(TestCase):
    def test_end_before_the_first_sample_reaches_the_helper_prevents_any_write(self):
        from concurrent.futures import ThreadPoolExecutor
        queued, release = threading.Event(),threading.Event()
        submit = ThreadPoolExecutor.submit
        called = []
        with trial() as (order,image,records,*rest):
            ui = prepare(order)

            def delay(pool,fn,*args,**kwargs):
                def run():
                    s = ui.session
                    if s.active and s.active.action.method == "write" and not queued.is_set():
                        queued.set()
                        os.kill(os.getpid(),signal.SIGINT)
                        release.wait(2)
                    return fn(*args,**kwargs)
                return submit(pool,run)

            def reply(prompt):
                called.append("end")
                return "end"

            def action(s,command,method=None):
                accepted = original(s,command,method)
                if command.value == "end":
                    release.set()
                return accepted

            original = execution.control
            with patch.object(ThreadPoolExecutor,"submit",delay), patch.object(execution,"control",action), \
                    patch.object(execution,"_ready",return_value=True),patch("os.pwritev",wraps=os.pwritev) as writes:
                execution.run_session(lambda:order.start(ui,ui.preview),submit=order.submit,
                    transfer=order.transfer,show=lambda *a:None,prompt=reply,
                    repaint=lambda *a:None,interactive=True,
                    suspend=lambda s:s.lost or s.possible or s.concerns or s.sequence>32)
            self.assertTrue(queued.is_set() and release.is_set())
            self.assertEqual(called,["end"])
            self.assertEqual(writes.call_count,0)
            self.assertFalse(any(image.read_bytes()))
            self.assertIsNone(ui.session.decision().grade)


class PrincipalBoundary(TestCase):
    def test_end_keeps_only_the_returned_prefix_finish_drains_the_agreed_unit(self):
        from disktest.report import export_prefix, verify_saved_report
        from io import StringIO, BytesIO
        for workload,method,proof in (("read","read","read"),("verify","readback","compared")):
            for answer in ("end","finish"):
                with self.subTest(method=method,answer=answer), trial(
                        request_bytes=8192,window=65536) as (order,image,root,*_):
                    ui = prepare(order,workload)
                    called = []
                    release = threading.Event()
                    read = os.preadv

                    def inspect(fd,buffers,offset):
                        if (ui.session and ui.session.active and fd == order.owner.disk_fd
                                and ui.session.active.action.method == method):
                            called.append(offset)
                            if len(called) == 1:
                                os.kill(os.getpid(),signal.SIGINT)
                                self.assertTrue(release.wait(2))
                        return read(fd,buffers,offset)

                    def prompt(text):
                        release.set()
                        return answer

                    with patch.object(os,"preadv",inspect), patch.object(execution,"_ready",return_value=True):
                        execution.run_session(lambda:order.start(ui,ui.preview),submit=order.submit,
                            transfer=order.transfer,show=lambda *a:None,prompt=prompt,
                            repaint=lambda *a:None,interactive=True,
                            suspend=lambda s:s.lost or s.possible or s.concerns or s.sequence>32)
                    s = ui.session
                    self.assertTrue(release.is_set())
                    size = 8192 if answer == "end" else 65536
                    self.assertEqual(called,list(range(0,size,8192)))
                    self.assertEqual(s.surface.coverage.count(proof)*s.plan.target.logical,size)
                    if answer == "end":
                        self.assertFalse(s.decision().complete)
                    self.assertTrue(execution.control(s,execution.Command.EXIT))
                    out = StringIO()
                    export_prefix(root,s.journal_witness,out,native=order.recorder)
                    verify_saved_report(root,BytesIO(out.getvalue().encode()))


class TerminalLoss(TestCase):
    def test_lost_panel_drains_accepted_diagnostic_and_health_observations(self):
        self.exercise_loss(signal.SIGINT)

    def test_hangup_and_termination_are_orderly_end_requests_in_child_processes(self):
        import sys
        import subprocess
        from pathlib import Path
        script = """
import os,signal,sys
sys.path.insert(0,os.getcwd())
from tests.engine.test_inflight import TerminalLoss
sig=int(sys.argv[1])
signal.signal(sig,signal.SIG_DFL)
TerminalLoss().exercise_loss(sig)
assert signal.getsignal(sig)==signal.SIG_DFL
print('settled and verified')
"""
        for sig in (signal.SIGHUP,signal.SIGTERM):
            with self.subTest(signal=sig):
                result = subprocess.run([sys.executable,"-IB","-c",script,str(int(sig))],
                    cwd=Path(__file__).resolve().parents[2],capture_output=True,timeout=60)
                self.assertEqual(result.returncode,0,result.stderr[-500:])
                self.assertEqual(result.stdout.strip(),b"settled and verified")

    def exercise_loss(self, sig):
        import ctypes
        from disktest.evidence import replay
        from disktest.report import export_prefix,verify_saved_report
        from io import BytesIO, StringIO
        from .test_direct_diagnostic import Station
        for method in ("short-self-test","baseline","post"):
            station = Station() if method == "short-self-test" else None
            with self.subTest(method=method), trial(firmware=station) as (order,image,root,*_):
                ui = prepare(order,"smart" if station else "write")
                if station:
                    ui.edit(short_self_test=True)
                    station.read_session = lambda:order.session
                submit = order.owner.host_access.submit
                released = threading.Event()
                panels = []

                def slow(fd,header):
                    reply = submit(fd,header)
                    command = ctypes.string_at(header.cmdp,header.cmd_len)
                    s = ui.session
                    if (s and s.active and s.active.action.method == method and not released.is_set()
                            and (not station or command[0] == 0x1d)):
                        os.kill(os.getpid(),sig)
                        if sig == signal.SIGINT:
                            self.assertTrue(released.wait(2))
                        else:
                            released.set()
                    return reply

                def broken(s, now):
                    panels.append(s.active.action.method)
                    released.set()
                    raise BrokenPipeError("lost terminal")

                with patch.object(order.owner,"host_access",replace(order.owner.host_access,submit=slow)):
                    connected = execution.run_session(lambda:order.start(ui,ui.preview),submit=order.submit,
                        transfer=order.transfer,show=broken,prompt=self.fail,repaint=lambda *a:None,
                        interactive=True,suspend=lambda s:s.lost or s.possible or s.concerns or s.sequence>32)
                s = ui.session
                self.assertIs(connected,False)
                self.assertTrue(released.is_set())
                self.assertEqual(panels,[method] if sig == signal.SIGINT else [])
                self.assertIs(s.stop,execution.Command.END)
                self.assertIsNone(s.active)
                if station:
                    self.assertEqual(station.commands,["1d2000000000"])
                    self.assertIsNone(station.running)
                if method != "post":
                    self.assertFalse(any(image.read_bytes()))
                    self.assertIsNone(s.decision().grade)
                self.assertTrue(execution.control(s,execution.Command.EXIT))
                result = replay(root,s.journal_witness)
                self.assertTrue(result.verified)
                self.assertFalse(result.history.outstanding or result.history.unresolved)
                out = StringIO()
                export_prefix(root,s.journal_witness,out,native=order.recorder)
                verify_saved_report(root,BytesIO(out.getvalue().encode()))


class ChangedDuringHandoff(TestCase):
    def test_refresh_host_and_link_after_queueing_before_the_actual_effect(self):
        from concurrent.futures import ThreadPoolExecutor
        import ctypes
        import inspect
        from disktest import sas_wire, inflight
        from disktest.simulation.host_fixture import ROOT
        from .test_direct_diagnostic import Station
        from .test_linux_station import connected,page,port,SECOND,BUSY

        submit = ThreadPoolExecutor.submit
        for command in ("sample","firmware"):
            changes = ["stable","mount","zoned","diskseq"]
            if command == "sample":
                changes.extend(("peer","busy"))
            for change in changes:
                station = Station() if command == "firmware" else None
                with self.subTest(command=command,change=change), (
                        trial(firmware=station) if station else connected()) as row:
                    order,image = row[:2]
                    if station:
                        root = row[2].parent
                        ui = prepare(order,"smart")
                        ui.edit(short_self_test=True)
                        station.read_session = lambda:order.session
                    else:
                        state = row[3]
                        root = state["generic"].parent
                        ui = prepare(order,"write")
                    reached = []

                    def queue(pool,fn,*args,**kwargs):
                        def worker():
                            env = inspect.getclosurevars(fn).nonlocals
                            function = env.get("function")
                            if not reached and (function is os.pwritev or (function is sas_wire._checked
                                    and ctypes.string_at(env["args"][-1].cmdp,1)==b"\x1d")):
                                reached.append(command)
                                if change == "mount":
                                    (root/"proc/101/task/101/mountinfo").write_text(
                                        ROOT+"34 31 8:0 / /mnt rw - ext4 /dev/sda rw\n")
                                elif change == "zoned":
                                    (root/"devices/sda/queue/zoned").write_text("host-aware\n")
                                elif change == "diskseq":
                                    (root/"devices/sda/diskseq").write_text("47\n")
                                elif change == "peer":
                                    state["ports"] = page(port(),port(2,SECOND))
                                elif change == "busy":
                                    state["request-sense"] = BUSY
                            return fn(*args,**kwargs)
                        return submit(pool,worker)

                    with patch.object(ThreadPoolExecutor,"submit",queue), \
                            patch.object(inflight,"_shared_files",return_value=True), \
                            patch.object(os,"pwritev",wraps=os.pwritev) as writes:
                        execution.run_session(lambda:order.start(ui,ui.preview),submit=order.submit,
                            transfer=order.transfer,show=self.fail,prompt=self.fail,repaint=lambda *a:None,
                            interactive=True,suspend=lambda s:s.lost or s.possible or s.concerns or s.sequence>=2)
                    self.assertEqual(reached,[command])
                    expected = 1 if change=="stable" else 0
                    self.assertEqual(len(station.commands) if station else writes.call_count,expected)
                    self.assertIsNone(ui.session.active)
                    if station:
                        self.assertIsNone(station.running)
                    elif not expected:
                        self.assertFalse(any(image.read_bytes()))


class PanelInput(TestCase):
    def test_menu_interrupt_delivered_to_either_thread_needs_no_extra_input(self):
        import pty
        import select
        from disktest import terminal

        def interrupt(signum, frame):
            raise KeyboardInterrupt

        previous = signal.signal(signal.SIGINT, interrupt)
        self.addCleanup(signal.signal, signal.SIGINT, previous)
        main = threading.get_ident()
        for helper in (False, True):
            master, slave = pty.openpty()
            self.addCleanup(os.close, master)
            self.addCleanup(os.close, slave)
            done = threading.Event()
            extra = []

            def deliver():
                if select.select([master], [], [], 2)[0] and not done.wait(0.05):
                    signal.pthread_kill(threading.get_ident() if helper else main, signal.SIGINT)
                if not done.wait(1):
                    extra.append("newline")
                    os.write(master, b"\n")

            with self.subTest(helper=helper), os.fdopen(os.dup(slave), "r") as reader, \
                    os.fdopen(os.dup(slave), "w") as writer, patch("sys.stdin", reader), \
                    patch("sys.stdout", writer), patch.object(terminal,"terminal_width",return_value=80):
                sender = threading.Thread(target=deliver)
                sender.start()
                try:
                    with self.assertRaises(KeyboardInterrupt):
                        terminal.ask("Command", transient=True)
                finally:
                    done.set()
                    sender.join()
                self.assertEqual(extra, [])
                self.assertTrue(os.get_blocking(slave))
                os.write(master, b"resume\n")
                self.assertEqual(terminal.ask("Command", transient=True), "resume")

    def test_partial_eof_cannot_answer_an_active_prompt(self):
        import pty
        from disktest import terminal
        master,slave = pty.openpty()
        self.addCleanup(os.close,master)
        self.addCleanup(os.close,slave)
        with os.fdopen(os.dup(slave),"r") as reader, patch("sys.stdin",reader), \
                patch.object(terminal,"terminal_width",return_value=80):
            os.write(master,b"x\x04")
            with self.assertRaises(EOFError):
                terminal.ask("",transient=True)

    def test_empty_after_poll_never_blocks_or_changes_the_shared_terminal(self):
        import pty
        from disktest import terminal
        master,slave = pty.openpty()
        self.addCleanup(os.close,master)
        self.addCleanup(os.close,slave)
        original = os.read
        def checked(fd,size):
            self.assertFalse(os.get_blocking(fd))
            self.assertTrue(os.get_blocking(slave))
            return original(fd,size)
        with os.fdopen(os.dup(slave),"r") as reader, patch("sys.stdin",reader), \
                patch.object(terminal,"terminal_width",return_value=80), patch.object(os,"read",checked):
            self.assertEqual(terminal.ask("",transient=True),"")
            os.write(master,b"end\n")
            self.assertEqual(terminal.ask("",transient=True),"end")
            self.assertTrue(os.get_blocking(slave))


class FinishDuringLink(TestCase):
    def test_finish_during_the_link_check_observes_resume_before_the_next_write(self):
        # Each request sees a link before polling and again at handoff.
        # Keep the original interruption after one return, and cover the
        # closing observation on either side of that first write.
        for observation, returned in ((3, 8192), (2, 0), (4, 8192)):
            with self.subTest(observation=observation):
                self._interrupt(observation, returned)

    def _interrupt(self, observation, returned):
        import ctypes
        from disktest import sas_wire
        from .test_linux_station import connected
        for reply in ("end","finish","resume"):
            with self.subTest(reply=reply), connected(request_bytes=8192,window=65536) as row:
                order,image = row[:2]
                ui = prepare(order)
                seen, writes = [], []
                released = threading.Event()
                send, write = sas_wire._submit,os.pwritev

                def link(fd,header):
                    command = ctypes.string_at(header.cmdp,header.cmd_len)
                    s = ui.session
                    if (s and s.active and s.active.action.method == "zero"
                            and command == sas_wire.COMMANDS["ports"][0]):
                        seen.append(s.active.sequence)
                        if len(seen) == observation:
                            os.kill(os.getpid(),signal.SIGINT)
                            self.assertTrue(released.wait(2))
                    return send(fd,header)

                def submit(fd,buffers,offset):
                    s = ui.session
                    if s.active.action.method == "zero":
                        writes.append((s.active.sequence,offset))
                    return write(fd,buffers,offset)

                def prompt(_):
                    released.set()
                    return reply

                with patch.object(sas_wire,"_submit",link), patch.object(os,"pwritev",submit), \
                        patch.object(execution,"_ready",return_value=True):
                    execution.run_session(lambda:order.start(ui,ui.preview),submit=order.submit,
                        transfer=order.transfer,show=lambda *a:None,prompt=prompt,
                        repaint=lambda *a:None,interactive=True,
                        suspend=lambda s:s.lost or s.possible or s.concerns or s.sequence>32)
                self.assertTrue(released.is_set())
                length = returned if reply=="end" else 65536
                self.assertEqual(writes,[(seen[0],n) for n in range(0,length,8192)])
                self.assertIsNone(ui.session.active)


class FileTableProof(TestCase):
    """An unavailable comparison must not force a blind inline request."""

    def kernel(self, value=-1, error=None):
        import ctypes
        import errno
        lib = patch("ctypes.CDLL")
        self.addCleanup(lib.stop)
        syscall = lib.start()
        def compare(*args):
            ctypes.set_errno(errno.ENOSYS if error is None else error)
            return value
        syscall.return_value.syscall.side_effect = compare

    def test_unavailable_query_keeps_real_parked_helper_interactive(self):
        from disktest import inflight
        from pathlib import Path
        entered = threading.Event()
        release = threading.Event()
        owner = threading.get_native_id()
        tasks = []
        def check():
            helper = lane.helper
            self.assertIsNotNone(helper)
            self.assertTrue(inflight.parked_helper(str(os.getpid()),str(helper.native_id)))
            tasks.append(helper.native_id)

        def blocked():
            entered.set()
            self.assertTrue(release.wait(2))
            return threading.get_native_id()

        def service(*,live):
            self.assertEqual(threading.get_native_id(),owner)
            if live and entered.is_set():
                release.set()

        with inflight.Foreground(service) as lane:
            self.kernel()
            for _ in range(2):
                release.clear()
                entered.clear()
                tid = inflight.call(blocked,before=check,proc=Path("/proc"))
                self.assertNotEqual(tid,owner)
                self.assertEqual(tid,tasks[0])
                self.assertTrue(release.is_set())
            self.assertEqual(len(tasks),2)

    def test_distinct_or_denied_table_never_consults_a_marker(self):
        import errno
        from disktest import inflight
        for value,error in ((1,0),(2,0),(3,0),(-1,errno.EPERM),(-1,errno.EACCES),(-1,errno.ESRCH)):
            with self.subTest(result=value,err=error), patch.object(os,"memfd_create",create=True) as opened:
                self.kernel(value,error)
                self.assertFalse(inflight._shared_files(threading.get_native_id()))
                opened.assert_not_called()

    def test_same_descriptor_number_is_insufficient_and_every_marker_is_retired(self):
        from disktest import inflight
        import tempfile
        self.kernel()
        tid = threading.get_native_id()
        with tempfile.TemporaryFile() as unrelated:
            marker = os.memfd_create
            allocated = []
            def create(*args):
                allocated.append(marker(*args))
                return allocated[-1]
            with patch.object(os,"memfd_create",create), patch.object(os,"stat",return_value=os.fstat(unrelated.fileno())):
                self.assertFalse(inflight._shared_files(tid))
            with patch.object(os,"memfd_create",create), patch.object(os,"stat",side_effect=FileNotFoundError):
                self.assertFalse(inflight._shared_files(tid))
            self.assertEqual(len(allocated),2)
            for fd in allocated:
                with self.assertRaises(OSError):
                    os.fstat(fd)
            with patch.object(os,"memfd_create",side_effect=OSError):
                self.assertFalse(inflight._shared_files(tid))

class BatchControl(TestCase):
    """A24/A28. Long preparation and comparison must still serve Ctrl+C."""

    def test_the_loop_handles_an_interrupt_before_finishing_a_large_recipe(self):
        from disktest.file_provider import Pattern
        for method in ("pattern","readback"):
            for response in ("resume", "end"):
                with self.subTest(method=method, response=response), trial(
                        unit=4096, blocks=1024, request_bytes=4<<20, window=4<<20) as row:
                    order, image, root, *_ = row
                    ui = prepare(order, "verify")
                    name = "generate" if method == "pattern" else "reference"
                    original = getattr(Pattern,name)
                    launched, started, seen = [], [], []
                    write = os.pwritev

                    def part(recipe, first, count):
                        if ui.session.active.action.method == method:
                            started.append(first)
                            if len(started) == 1:
                                signal.raise_signal(signal.SIGINT)
                        return original(recipe,first,count)

                    def submit(*args):
                        if ui.session.active.action.method == "pattern":
                            launched.append(args[2])
                        return write(*args)

                    def show(s,now):
                        seen.append((s.active.action.method if s.active else None, len(started)))

                    with patch.object(Pattern,name,part), patch.object(os,"pwritev",submit), \
                            patch.object(execution,"_ready",return_value=True):
                        execution.run_session(lambda:order.start(ui,ui.preview),submit=order.submit,
                            transfer=order.transfer,show=show,prompt=lambda _:response,
                            repaint=lambda *_:None,interactive=True,
                            suspend=lambda s:s.lost or s.possible or s.concerns or s.sequence>32)
                    self.assertEqual(seen[0], (method,1))
                    if response == "end" and method == "pattern":
                        self.assertEqual((launched,started), ([],[0]))
                        self.assertIsNone(ui.session.decision().grade)
                    else:
                        self.assertEqual(launched, [0])
                        self.assertEqual(started, [0,256,512,768])
                        if response == "resume":
                            self.assertEqual(ui.session.decision().grade, "PASS")
                    self.assertIsNone(ui.session.active)

    def test_paused_before_issue_keeps_the_ticket_until_an_explicit_choice(self):
        from disktest.file_provider import Pattern
        from disktest.evidence import replay
        mib = 1 << 20
        for start in (0, 2*mib):
            for response in ("finish", "skip", "end", "resume"):
                with self.subTest(start=start, response=response), trial(
                        unit=4096, blocks=5*mib//4096, window=5*mib, request_bytes=2*mib) as row:
                    order, _, root, *_ = row
                    ui = prepare(order, "verify")
                    generate, submit = Pattern.generate, os.pwritev
                    sent, shown, writes = [], [], []

                    def prepare_batch(recipe, first, count):
                        if not sent and first*4096 == start:
                            sent.append(ui.session.active)
                            signal.raise_signal(signal.SIGINT)
                        return generate(recipe, first, count)

                    def record(fd, data, offset):
                        if ui.session.active.action.method == "pattern":
                            writes.append((offset, ui.session.active))
                        return submit(fd, data, offset)

                    def reply(_):
                        self.assertFalse(shown, 'choice was lost')
                        shown.append((ui.session.actor, ui.session.active))
                        return response

                    with patch.object(Pattern, "generate", prepare_batch), patch.object(os, "pwritev", record), \
                            patch.object(execution, "_ready", lambda:ui.session.actor is Actor.PAUSED):
                        execution.run_session(lambda:order.start(ui,ui.preview), submit=order.submit,
                            transfer=order.transfer, show=lambda *_:None, prompt=reply,
                            repaint=lambda *_:None, interactive=True,
                            suspend=lambda s:s.lost or s.possible or s.concerns or s.sequence>32)
                    self.assertEqual(shown, [(Actor.PAUSED, sent[0])])
                    limit = start if response in ("skip", "end") else 5*mib
                    self.assertEqual(writes, [(pos, sent[0]) for pos in range(0, limit, 2*mib)])
                    s = ui.session
                    history = replay(root, s.journal_witness).history
                    self.assertEqual(history.principal_bytes, limit)
                    self.assertEqual(history.retry_bytes, 0)
                    self.assertFalse(history.unresolved)
                    if response == "skip":
                        self.assertIn("pattern", s.skipped)
                    if response == "resume":
                        self.assertEqual(s.decision().grade, "PASS")


class QueuedObservation(TestCase):
    def test_last_observation_belongs_after_helper_start_including_persistence(self):
        from concurrent.futures import ThreadPoolExecutor
        import inspect
        from disktest import inflight
        from .test_linux_station import connected, page, port, SECOND

        for method, workload in (("read","read"), ("compare","write"), ("flush","write"),
                                 ("readback","verify"), ("verify","write")):
            syscall = "fsync" if method == "flush" else "preadv"
            original = getattr(os, syscall)
            submit = ThreadPoolExecutor.submit
            for change in ("stable", "diskseq", "peer"):
                with self.subTest(method=method, change=change), connected() as row:
                    order, _, _, state, _ = row
                    ui = prepare(order, workload)
                    seq = state["generic"].parent/"devices/sda/diskseq"
                    previous = seq.read_bytes(), state["ports"]
                    handed, received = [], []

                    def issue(fd, *args):
                        if fd != order.owner.disk_fd or not handed:
                            return original(fd, *args)
                        received.append(ui.session.active.action.method)
                        result = original(fd, *args)
                        # A check after return alone cannot detect this change.
                        if change == "diskseq":
                            seq.write_bytes(previous[0])
                        if change == "peer":
                            state["ports"] = previous[1]
                        return result

                    def queue(pool, fn, *args, **kwargs):
                        def worker():
                            env = inspect.getclosurevars(fn).nonlocals
                            s = ui.session
                            if (not handed and env.get("function") is issue and s and s.active
                                    and s.active.action.method == method):
                                handed.append(method)
                                if change == "diskseq":
                                    seq.write_text("47\n")
                                if change == "peer":
                                    state["ports"] = page(port(),port(2, SECOND))
                            return fn(*args, **kwargs)
                        return submit(pool, worker)

                    with patch.object(ThreadPoolExecutor, "submit", queue), \
                            patch.object(inflight, "_shared_files", return_value=True), \
                            patch.object(os, syscall, issue):
                        execution.run_session(lambda:order.start(ui,ui.preview), submit=order.submit,
                            transfer=order.transfer, show=self.fail, prompt=self.fail,
                            repaint=lambda *a:None, interactive=True,
                            suspend=lambda s:s.lost or s.possible or s.concerns or s.sequence>20)
                    self.assertEqual(handed, [method])
                    if change == "stable":
                        self.assertIn(method, received)
                        self.assertEqual(ui.session.decision().grade, "PASS")
                    else:
                        self.assertEqual(received, [])
                        self.assertIsNone(ui.session.decision().grade)


class PausedComparison(TestCase):
    def test_direct_read_returns_before_the_operator_finishes_answering(self):
        from disktest import direct_io
        from disktest.evidence import replay
        for reply in ("resume","end"):
            with self.subTest(reply=reply), trial(unit=512,blocks=128,request_bytes=8192) as (order,image,root,*_):
                ui = prepare(order)
                opened = threading.Event()
                preadv, poll = os.preadv, direct_io._Progress.poll
                triggers, panels, replies = [], [], []
                paused_polls = 0

                def read(fd,*args):
                    s = ui.session
                    if (s and s.active and s.active.action.method=="compare"
                            and fd==order.owner.disk_fd and not triggers):
                        triggers.append(s.active.sequence)
                        os.kill(os.getpid(),signal.SIGINT)
                        self.assertTrue(opened.wait(5))
                    return preadv(fd,*args)

                def bounded(worker,*args,**options):
                    nonlocal paused_polls
                    if ui.session.actor is Actor.PAUSED:
                        paused_polls += 1
                        self.assertLess(paused_polls,16,"paused actor no longer reads the terminal")
                    return poll(worker,*args,**options)

                def show(s,now):
                    panels.append((s.actor,s.skippable()))
                    opened.set()

                def answer(_):
                    replies.append(reply)
                    return reply

                with patch.object(os,"preadv",read), patch.object(direct_io._Progress,"poll",bounded), \
                        patch.object(execution,"_ready",side_effect=lambda:ui.session.actor is not Actor.PAUSE_REQUESTED):
                    execution.run_session(lambda:order.start(ui,ui.preview),submit=order.submit,
                        transfer=order.transfer,show=show,prompt=answer,repaint=lambda *_:None,interactive=True,
                        suspend=lambda s:s.lost or s.possible or s.concerns or s.sequence>64)
                s = ui.session
                self.assertEqual(len(triggers),1)
                self.assertEqual(panels[:2],[(Actor.PAUSE_REQUESTED,"compare"),(Actor.PAUSED,"compare")])
                self.assertEqual(replies,[reply])
                verified = replay(root,s.journal_witness)
                self.assertTrue(verified.verified)
                self.assertEqual(verified.history.review.decision,s.decision())
                self.assertEqual(s.decision().grade,"PASS" if reply=="resume" else None)
                self.assertEqual(verified.history.principal_bytes,65536 if reply=="resume" else 0)
                self.assertEqual(image.read_bytes()==bytes(65536),reply=="resume")
