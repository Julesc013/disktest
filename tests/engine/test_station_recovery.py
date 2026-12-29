"""W14-01/03/06 · A04–A06/A24/A28. Mixed hosts, fallback and drive selection."""
from unittest import TestCase
from unittest.mock import Mock, patch

from disktest import discovery, linux_view, workshop
from disktest.simulation.host_fixture import ROOT, task, node
from .test_station_mounts import RPC, BUSY
from .test_station_picker import private_station


def service(root, namespace="ns"):
    proc = root/"proc"
    (proc/"self/mountinfo").write_text(ROOT+RPC)
    (proc/"self/root").symlink_to(root)
    task(proc,1,root/"ns")
    (proc/"1/root").symlink_to(root)
    jail = root/"empty"
    jail.mkdir()
    peer = task(proc, 102, root/namespace)
    (peer/"root").symlink_to(jail)
    (peer/"mountinfo").write_bytes(b"")
    return peer


class Observation(TestCase):
    def test_unparseable_mount_reports_the_failed_task_and_retires_old_selection(self):
        with private_station() as (host, root, image, opens):
            mount = root/"proc/101/task/101/mountinfo"
            for line in ("broken private-data", "773 1 0:99 / /somewhere rw - unknown tmpfs rw"):
                mount.write_text(ROOT)
                previous = host.refresh()
                self.assertTrue(previous.rows)
                mount.write_text(ROOT + line + "\n")
                with self.subTest(line=line), self.assertRaises((PermissionError, ValueError)) as failure:
                    host.refresh()
                self.assertIn(str(mount), str(failure.exception))
                self.assertNotIn("private-data", str(failure.exception))
                with self.assertRaises(PermissionError):
                    host.select(previous, 1)
            self.assertFalse(opens or any(image.read_bytes()))

    def test_empty_restricted_root_with_full_peer_view_still_checks_every_mount_and_fd(self):
        with private_station() as (host, root, image, opens):
            peer = service(root)
            row, = host.refresh().rows
            self.assertEqual(row.drive.path, "/dev/sda")
            (peer/"fd/7").touch()
            with patch("disktest.linux_owner._raw_device",return_value=("block",(8,0))):
                self.assertFalse(host.refresh().rows)
            (peer/"fd/7").unlink()
            (root/"proc/101/task/101/mountinfo").write_text(ROOT+BUSY)
            self.assertFalse(host.refresh().rows)
            self.assertFalse(opens or any(image.read_bytes()))

    def test_other_namespace_same_root_and_incomplete_full_table_cannot_supply_clearance(self):
        for kind in ("foreign", "same", "self", "other-root"):
            with self.subTest(kind=kind), private_station() as (host,root,image,opens):
                peer = service(root,"ns2" if kind=="foreign" else "ns")
                if kind=="same":
                    (peer/"root").unlink()
                    (peer/"root").symlink_to(root)
                if kind=="self":
                    (root/"proc/self/mountinfo").write_bytes(b"")
                if kind=="other-root":
                    (root/"proc/1/root").unlink()
                    (root/"proc/1/root").symlink_to(root/"empty")
                expected = {"foreign":"different mount namespace", "same":"same root",
                            "self":"empty file", "other-root":"PID 1 root differs"}
                with self.assertRaisesRegex(ValueError,"mountinfo.*"+expected[kind]):
                    host.refresh()
                self.assertFalse(opens or any(image.read_bytes()))

    def test_persistent_empty_peer_on_unaccounted_filesystem_cannot_supply_clearance(self):
        from pathlib import Path
        from types import SimpleNamespace
        with private_station() as (host,root,image,opens):
            peer = service(root)
            original = Path.stat
            def changed(path, *args, **kwargs):
                result = original(path,*args,**kwargs)
                if path == peer/"root":
                    return SimpleNamespace(st_dev=result.st_dev+1,st_ino=result.st_ino)
                return result
            with patch.object(Path,"stat",changed):
                for _ in range(2):
                    with self.assertRaisesRegex(ValueError,"mountinfo.*another filesystem"):
                        host.refresh()
                    self.assertIsNone(host.picker.current)
            (peer/"root").unlink()
            with self.assertRaisesRegex(ValueError,"mountinfo.*evidence missing"):
                host.refresh()
            self.assertFalse(opens or any(image.read_bytes()))

    def test_failed_inventory_with_ten_names_retires_selection_until_coverage_returns(self):
        with private_station() as (host,root,image,opens):
            previous = host.refresh()
            peer = service(root,"ns2")
            table = peer/"mountinfo"
            names = {"/dev/sd"+letter:"example" for letter in "abcdefghi"}
            names["/dev/nvme0n1"] = "example"
            trace = Mock()
            answers = iter(("1","SDA","hidden","r","sda","r","1"))
            scans = []
            def answer(*args,**kwargs):
                word = next(answers)
                if word=="r":
                    with self.assertRaises(PermissionError):
                        host.select(previous,1)
                    table.write_text(ROOT if scans else ROOT+BUSY)
                    scans.append(word)
                return word
            with patch("disktest.inventory.drive_names",return_value=names), \
                    patch.object(workshop,"ask",side_effect=answer), patch.object(workshop,"say") as shown, \
                    patch.object(host,"select",wraps=host.select) as select:
                row, station = workshop._pick(host,trace)
            self.assertEqual(row.drive.path,"/dev/sda")
            self.assertEqual(select.call_count,3)  # Two explicit stale attempts and one fresh choice.
            events = [c for c in trace.event.call_args_list if c.args[0].startswith("scan-")]
            self.assertEqual([e.args[0] for e in events],["scan-failed","scan-complete","scan-complete"])
            self.assertEqual(events[0].kwargs["names"],sorted(names))
            self.assertEqual(events[1].kwargs["eligible"],[])
            self.assertEqual(events[2].kwargs["eligible"],["/dev/sda"])
            self.assertNotIn("/dev/nvme0n1",str(shown.call_args_list))
            self.assertNotIn("/dev/sdb",str(shown.call_args_list))
            self.assertFalse(opens or any(image.read_bytes()))

    def test_show_source_size_and_specific_error_without_disclosing_input(self):
        with private_station() as (host, root, image, opens):
            table = root/"proc/101/task/101/mountinfo"
            for data,reason in ((b"","empty"),(b"private","newline"),(b"private\x00\n","NUL"),
                                (b"private\xff\n","UTF-8"),(b"x"*((8<<20)+1),"limit")):
                table.write_text(ROOT)
                previous = host.refresh()
                table.write_bytes(data)
                with self.subTest(reason=reason), self.assertRaises(ValueError) as stopped:
                    host.refresh()
                message = str(stopped.exception)
                for term in (str(table),reason,str(len(data)),str(8<<20)):
                    self.assertIn(term,message)
                self.assertNotIn("private",message)
                self.assertTrue(message.isascii())
                self.assertFalse(host.routes or host.adapters or host.benches)
                with self.assertRaises(PermissionError):
                    host.select(previous,1)
            self.assertFalse(opens or any(image.read_bytes()))

    def test_optional_empty_identifier_never_identifies_a_peer(self):
        with private_station() as (host,root,image,opens):
            other = node(root,"sdc","8:32",None,55)
            (other/"device").mkdir()
            (other/"device/wwid").write_bytes(b"")
            self.assertIsNone(linux_view._wwid(other))
            self.assertEqual(len(host.refresh().rows),1)
            (other/"device/type").write_text("0\n")
            scsi = root/"class/scsi_device/9:0:1:0"
            scsi.mkdir()
            (scsi/"device").symlink_to(other/"device")
            self.assertFalse(host.refresh().rows)
            self.assertFalse(opens or any(image.read_bytes()))

    def test_complete_three_second_pair_and_expired_pair(self):
        with private_station() as (host, root, image, opens):
            with patch.object(discovery,"monotonic",side_effect=[0,3.1]):
                self.assertEqual(len(host.refresh().rows),1)
            with patch.object(discovery,"monotonic",side_effect=[0,10]):
                with self.assertRaisesRegex(PermissionError,"consistent task"):
                    host.refresh()
            self.assertIsNone(host.picker.current)
            self.assertFalse(host.routes or host.adapters or host.benches)
            self.assertFalse(opens or any(image.read_bytes()))


class DriveChoice(TestCase):
    def test_successful_scans_reconcile_names_and_eligibility_and_time_each_attempt(self):
        with private_station() as (host, root, image, opens):
            trace = Mock()
            attempts = iter(("refresh", "exit"))
            def reply(*args, **kwargs):
                if next(attempts) == "refresh":
                    (root/"proc/101/task/101/mountinfo").write_text(ROOT+BUSY)
                    return "refresh"
                return "exit"
            with patch.object(workshop, "ask", side_effect=reply), patch.object(workshop, "say"):
                self.assertIsNone(workshop._pick(host, trace))
            rows = [c.kwargs for c in trace.event.call_args_list if c.args == ("scan-complete",)]
            self.assertEqual([r["attempt"] for r in rows], [1, 2])
            self.assertEqual(rows[0]["eligible"], ["/dev/sda"])
            self.assertIn("/dev/sda", rows[1]["unavailable"])
            self.assertFalse(rows[1]["eligible"])
            self.assertTrue(all(r["scan_ms"] >= 0 for r in rows))
            self.assertFalse(opens or any(image.read_bytes()))

    def test_bad_scalar_retains_exact_attribute_without_leaking_its_text(self):
        with private_station() as (host, root, image, opens):
            path = (root/"dev/block/8:0").resolve()/"size"
            path.write_text("private-data\n")
            try:
                snapshot = host.refresh()
            except ValueError as failure:
                reason = str(failure)
            else:
                reason = str(snapshot.excluded)
            self.assertIn(str(path), reason)
            self.assertNotIn("private-data", reason)
            self.assertFalse(opens or any(image.read_bytes()))

    def test_known_drive_only(self):
        with private_station() as (host, root, image, opens):
            for word in ("SDA","/dev/sda","dev SDA","1",""):
                with self.subTest(word=word), patch.object(workshop,"ask",side_effect=[word,"exit"]), \
                        patch.object(workshop,"say"):
                    self.assertIsNotNone(workshop._pick(host,Mock()))
            for word in ("sd","sdb","/dev/../sda","-1","/tmp/other","/dev/sda1"):
                with self.subTest(word=word), patch.object(workshop,"ask",side_effect=[word,"exit"]), \
                        patch.object(workshop,"say"):
                    self.assertIsNone(workshop._pick(host,Mock()))
            self.assertFalse(opens or any(image.read_bytes()))

    def test_failed_scan_keeps_names_private_and_enter_retries_without_selecting(self):
        with private_station() as (host,root,image,opens):
            node(root,"nvme0n1","259:0",None,77)
            (root/"proc/101/task/101/mountinfo").write_bytes(b"")
            with patch.object(workshop,"ask",side_effect=["NV","","exit"]), patch.object(workshop,"say") as show, \
                    patch.object(workshop.workflow,"choose",return_value="exit"), patch.object(host,"select") as select:
                self.assertIsNone(workshop._pick(host,Mock()))
            for word in ("/dev/sda","/dev/nvme0n1","No whole disks detected"):
                self.assertNotIn(word,str(show.call_args_list))
            for word in ("mountinfo","empty","Refresh"):
                self.assertIn(word,str(show.call_args_list))
            select.assert_not_called()
            self.assertFalse(opens or any(image.read_bytes()))

    def test_rejected_replies_identify_the_current_scan_without_recording_the_input(self):
        with private_station() as (host,root,image,opens):
            trace = Mock()
            table = root/"proc/101/task/101/mountinfo"
            table.write_bytes(b"")
            answers = iter(("1","sda","refresh","private text","sdb","sd","exit"))
            def answer(*args,**kwargs):
                word = next(answers)
                if word=="refresh":
                    table.write_text(ROOT)
                return word
            with patch.object(workshop,"ask",side_effect=answer), patch.object(workshop,"say") as shown, \
                    patch.object(host,"select") as select:
                self.assertIsNone(workshop._pick(host,trace))
            blocked = [c.kwargs for c in trace.event.call_args_list if c.args==("picker-refused",)]
            self.assertEqual(blocked,[
                dict(attempt=1,reason="scan-incomplete"), dict(attempt=1,reason="scan-incomplete"),
                dict(attempt=2,reason="not-listed"), dict(attempt=2,reason="excluded"),
                dict(attempt=2,reason="ambiguous")])
            self.assertNotIn("private text",str(trace.event.call_args_list))
            self.assertNotIn("Choose a listed",str(shown.call_args_list[:3]))
            select.assert_not_called()
            self.assertFalse(opens or any(image.read_bytes()))

    def test_failed_attempts_report_current_names_and_scan_time_without_prior_authority(self):
        with private_station() as (host,root,image,opens):
            previous = host.refresh()
            table = root/"proc/101/task/101/mountinfo"
            table.write_bytes(b"private payload")
            trace = Mock()
            views = [{"/dev/sda": "private model"}, {"/dev/sdb": "private serial"},
                     OSError("metadata disappeared"), {"/dev/sdd": ""}]
            with patch("disktest.inventory.drive_names", side_effect=views), \
                    patch.object(workshop,"ask",side_effect=["", "refresh", "r", "exit"]), \
                    patch.object(workshop,"say"), patch.object(host,"select",wraps=host.select) as select:
                self.assertIsNone(workshop._pick(host,trace))
            failures = [c.kwargs for c in trace.event.call_args_list if c.args==("scan-failed",)]
            self.assertEqual([e["attempt"] for e in failures],[1,2,3,4])
            self.assertEqual([e["stage"] for e in failures],["admission","admission","inventory","admission"])
            self.assertEqual([e["names"] for e in failures],[["/dev/sda"],["/dev/sdb"],[],["/dev/sdd"]])
            self.assertTrue(all(type(e["scan_ms"]) is int and e["scan_ms"]>=0 for e in failures))
            self.assertIn("mountinfo",failures[0]["reason"])
            self.assertIn("missing final newline",failures[0]["reason"])
            self.assertNotIn("private ",str(failures))
            select.assert_not_called()
            with self.assertRaises(PermissionError):
                host.select(previous,1)
            self.assertFalse(opens or any(image.read_bytes()))

    def test_keyboard_interrupt_in_picker_is_a_cancellation_before_any_order(self):
        from disktest.preferences import Preferences
        with private_station() as (host,root,image,opens):
            trace = Mock()
            with patch.object(workshop.workflow,"require_terminal"), patch.object(workshop,"HOST_RECORDS",host.records), \
                    patch.object(workshop,"_pick",side_effect=KeyboardInterrupt), \
                    patch.object(workshop.sas_order,"acquire_native") as acquire:
                self.assertEqual(workshop.foreground(Preferences(),trace,files=Mock()),130)
            trace.event.assert_called_once_with("cancelled",stage="picker",cause="interrupt")
            acquire.assert_not_called()
            self.assertFalse(opens or any(image.read_bytes()))

    def test_arrows_never_focus_unknown_names_and_exit_keeps_the_panel(self):
        from disktest import menu
        from contextlib import contextmanager
        from types import SimpleNamespace
        @contextmanager
        def keys():
            yield 9, lambda: False
        with private_station() as (host,root,_,opens):
            (root/"proc/101/task/101/mountinfo").write_bytes(b"")
            for i in range(30):
                node(root,"nvme%02dn1"%i,"259:%d"%i,None,501+i)
            frames = []
            with patch.object(menu,"_input",keys), patch.object(menu,"_commands",side_effect=[["up","up","up","exit"]]), \
                    patch.object(menu,"_clear") as erase, patch.object(menu,"_redraw",side_effect=lambda a,b,c:frames.append(b[:])), \
                    patch("disktest.console.capable",return_value=True), patch.object(menu.sys.stdin,"isatty",return_value=True), \
                    patch.object(menu.os,"get_terminal_size",return_value=SimpleNamespace(columns=90,lines=12)):
                self.assertIsNone(workshop._pick(host,Mock()))
            self.assertIn("Refresh",frames[0][-1])
            self.assertNotIn("/dev/nvme29n1"," ".join(frames[0]))
            self.assertNotIn("/dev/",str(frames))
            erase.assert_not_called()
            self.assertFalse(opens)

    def test_exit_retains_the_last_panel_even_without_a_human_log(self):
        from disktest import menu
        for level in ("concise","normal","verbose"):
            with self.subTest(level=level), private_station() as (host,root,image,opens), \
                    patch.object(menu,"drive_panel",return_value=("exit",["panel"],80)), \
                    patch.object(menu,"_clear") as erase, patch("disktest.console.capable",return_value=True), \
                    patch.object(menu.sys.stdin,"isatty",return_value=True), patch("builtins.print"):
                self.assertIsNone(workshop._pick(host,Mock(),display=level))
                erase.assert_not_called()
                self.assertFalse(opens or any(image.read_bytes()))

    def test_refused_selection_requires_new_choice(self):
        with private_station() as (host,root,image,opens):
            with patch.object(host,"select",side_effect=PermissionError("changed attachment")) as select, \
                    patch.object(workshop,"say") as show, patch.object(workshop,"ask",side_effect=["1","exit"]):
                self.assertIsNone(workshop._pick(host,Mock()))
            self.assertIn("changed attachment",str(show.call_args_list))
            select.assert_called_once()
            self.assertFalse(opens or any(image.read_bytes()))


def _terminal(level):
    from dataclasses import replace
    from disktest.picker import Inventory
    with private_station() as (host,root,image,opens):
        initial = host.refresh()
        rows = []
        for name in ("sda","sdc","nvme0n1"):
            drive = replace(initial.rows[0].drive, path="/dev/"+name)
            rows.append(replace(initial.rows[0], drive=drive, paths=(drive.path,)))
        snap = Inventory(tuple(rows), initial.excluded)
        host.refresh = Mock(side_effect=[OSError("broken host view"), OSError("broken host view"), snap])
        host.select = lambda current, index: current.rows[index-1].drive.path
        choice = workshop._pick(host,Mock(),display=level)
        print("Selected",choice,flush=True)
        assert not opens and not any(image.read_bytes())


class TerminalPicker(TestCase):
    def test_exit_does_not_erase_a_live_terminal_and_colour_is_optional(self):
        import os
        from pathlib import Path
        from tempfile import TemporaryDirectory
        from . import measure_terminals
        for level in ("normal","concise","verbose"):
            with self.subTest(level=level), TemporaryDirectory() as tmp:
                script = Path(tmp,"picker.py")
                script.write_text("import sys\nsys.path.insert(0,%r)\n"
                    "from tests.engine.test_station_recovery import _terminal\n_terminal(%r)\n" %
                    (str(Path(__file__).resolve().parents[2]),level))
                plain = level=="concise"
                with patch.object(measure_terminals,"SCRIPT",script), \
                        patch.dict(os.environ,TERM="xterm-256color",NO_COLOR="1" if plain else ""):
                    term = measure_terminals.Terminal(tmp,1)
                try:
                    term.resize(80)
                    first = term.expect(b"Select drive")
                    self.assertIn(b"broken host view",first)
                    self.assertNotIn(b"/dev/",first)
                    self.assertEqual(b"\x1b[1;93m" in first,not plain)
                    term.send(b"r\n")
                    term.expect(b"Select drive")
                    term.send(b"r\n")
                    rows = term.expect(b"Select drive")
                    self.assertIn(b">  1",rows)
                    self.assertEqual(b"\x1b[1;95m" in rows,not plain)
                    term.send(b"exit\n")
                    after = term.expect(b"Selected None")
                    for control in (b"\x1b[2K",b"\x1b[2J",b"\x1b[3J"):
                        self.assertNotIn(control,after)
                    term.wait_for_exit()
                finally:
                    term.close()

    def test_refresh_only_keeps_history_when_verbose_and_arrows_never_approve(self):
        import os
        from pathlib import Path
        from tempfile import TemporaryDirectory
        from . import measure_terminals
        for level,keys,result in (("normal",b"\x1b[B\x1b[C\x1b[A","sdc"),
                                  ("concise",b"\x1b[C\x1b[D","sda"),
                                  ("verbose",b"DEV NV","nvme0n1")):
            with self.subTest(level=level), TemporaryDirectory() as tmp:
                script = Path(tmp,"picker.py")
                script.write_text("import sys\nsys.path.insert(0,%r)\n"
                    "from tests.engine.test_station_recovery import _terminal\n_terminal(%r)\n" %
                    (str(Path(__file__).resolve().parents[2]),level))
                with patch.object(measure_terminals,"SCRIPT",script), patch.dict(os.environ,TERM="xterm-256color"):
                    term = measure_terminals.Terminal(tmp,1)
                try:
                    term.resize(80)
                    self.assertIn(b"broken host view",term.expect(b"Select drive"))
                    term.send(b"\n")
                    self.assertEqual(b"broken host view" in term.expect(b"Select drive"),level=="verbose")
                    term.send(b"r\n")
                    term.expect(b"Select drive")
                    term.send(b"sd\n")
                    self.assertNotIn(b"\x1b[2K",term.expect(b"Ambiguous"))
                    term.expect(b"Select drive")
                    if level=="normal":
                        term.send(b"\x1b[A")
                        term.expect(b"Select drive [Refresh]")
                        term.send(b"\x1b[B")
                        term.expect(b"Select drive [1]")
                        term.send(b"\x1b[B")
                        term.expect(b"Select drive [2]")
                        term.send(b"3")
                        term.expect(b"Select drive [3] > 3")
                        term.send(b"\x7f")
                        term.expect(b"Select drive [2]")
                        term.send(b"\x1b[A")
                        term.expect(b"Select drive [1]")
                    term.send(keys+b"\n")
                    term.expect(("Selected /dev/"+result).encode())
                    term.wait_for_exit()
                finally:
                    term.close()


class ReturnToPicker(TestCase):
    def test_declined_acquisition_does_not_exit_or_reuse_the_session(self):
        from types import SimpleNamespace
        from contextlib import contextmanager
        from disktest.preferences import Preferences
        with private_station() as (host,root,image,opens):
            from disktest.diagnostics import Trace
            traces = []
            @contextmanager
            def operator():
                trace = Trace()
                traces.append(trace)
                yield Preferences(),trace,Mock()
            seen = []
            @contextmanager
            def acquire(row, leases, records, *, station):
                seen.append(records)
                if len(seen)==1:
                    raise PermissionError("port changed")
                yield SimpleNamespace(layout=SimpleNamespace(state=None), workloads=("auto",),
                                      intake=lambda **kw: Mock())
            with patch.object(workshop.workflow,"require_terminal"), patch.object(workshop,"HOST_RECORDS",host.records), \
                    patch.object(workshop,"ask",side_effect=["1","SDA"]), patch.object(workshop,"say") as output, \
                    patch.object(workshop.workflow,"conduct",return_value=0) as conduct, \
                    patch.object(workshop.sas_order,"acquire_native",acquire):
                with patch("disktest.operator_files.operator",operator):
                    code = workshop.supervised()
            self.assertEqual([path.name for path in seen],[trace.identity for trace in traces])
            self.assertEqual([trace.code for trace in traces],[3,0])
            self.assertEqual(code,0)
            self.assertIn("port changed",str(output.call_args_list))
            self.assertEqual(len(set(seen)),2)
            self.assertTrue(all(path.is_dir() for path in seen))
            conduct.assert_called_once()
            self.assertFalse(opens or any(image.read_bytes()))


class HeldObservation(TestCase):
    def test_guarded_inspection_batches_health_but_never_accepts_a_late_mount(self):
        import errno
        from disktest import linux_owner,linux_station,sas_order,sas_wire
        from .test_sas_link import HBA
        for conflict in (False,True):
            with self.subTest(conflict=conflict), private_station() as (_,root,image,opens):
                host = workshop.Workshop(root/"records",dedicated=True)
                settings = root/"leases/initiators"
                settings.write_text("naa."+HBA+"\n")
                settings.chmod(0o600)
                service(root)
                row, station = host.select(host.refresh(),1)
                original, view = sas_wire._observe, linux_owner._Custody._view
                surveys, commands = [], []
                def read(owner,name,*args,**kwargs):
                    if name=="diagnostic-support":
                        raise OSError(errno.EOPNOTSUPP,"optional")
                    response = original(owner,name,*args,**kwargs)
                    commands.append(name)
                    if conflict and len(commands)==2:
                        (root/"proc/101/task/101/mountinfo").write_text(ROOT+BUSY)
                    return response
                def count(owner):
                    surveys.append(len(commands))
                    return view(owner)
                with patch.object(linux_station,"_protect_devices",return_value=Mock()), \
                        patch.object(sas_wire,"_observe",read),patch.object(linux_owner._Custody,"_view",count):
                    def inspect():
                        with sas_order.acquire_native(row,root/"leases",host.records,station=station) as order:
                            self.assertIsNotNone(order.initial)
                            before = len(surveys)
                            order.pin_outputs(())
                            self.assertEqual(len(surveys)-before, 1)
                    if conflict:
                        with self.assertRaises((PermissionError,ValueError)):
                            inspect()
                    else:
                        inspect()
                        self.assertGreater(len(commands),10)
                        self.assertLessEqual(len(surveys), 11)
                        self.assertEqual(surveys[0], 0)
                        self.assertEqual(surveys[-1], len(commands))
                self.assertFalse(any(image.read_bytes()))

    def test_guard_withdrawal_closes_the_active_health_ticket_without_credit(self):
        import errno
        import io
        from disktest import linux_station,sas_order,sas_wire,execution
        from disktest.report import export_prefix, verify_saved_report
        from .test_direct_order import prepare
        from .test_sas_link import HBA
        for loss in ("guard","policy","mount"):
            with self.subTest(loss=loss), private_station() as (_,root,image,opens):
                host = workshop.Workshop(root/"records",dedicated=True)
                settings = root/"leases/initiators"
                settings.write_text("naa."+HBA+"\n")
                settings.chmod(0o600)
                row, station = host.select(host.refresh(),1)
                guard = Mock()
                original, issue = sas_wire._observe, sas_wire._submit
                def observe(owner,name,*args,**kwargs):
                    if name=="diagnostic-support":
                        raise OSError(errno.EOPNOTSUPP,"optional")
                    return original(owner,name,*args,**kwargs)

                with patch.object(linux_station,"_protect_devices",return_value=guard), \
                        patch.object(sas_wire,"_observe",observe), \
                        sas_order.acquire_native(row,root/"leases",host.records,station=station) as order:
                    ui = prepare(order,"write")
                    seen = []
                    def change(fd,header):
                        reply = issue(fd,header)
                        seen.append(1)
                        if len(seen)==2:
                            if loss=="guard":
                                guard.check.side_effect = PermissionError("guard lost")
                            elif loss=="policy":
                                copy = settings.with_suffix(".new")
                                copy.write_bytes(settings.read_bytes())
                                copy.chmod(0o600)
                                copy.replace(settings)
                            else:
                                (root/"proc/101/task/101/mountinfo").write_text(ROOT+BUSY)
                        return reply

                    def submit(ticket,now):
                        self.assertEqual(ticket.action.method,"baseline")
                        with patch.object(sas_wire,"_submit",change):
                            return order.submit(ticket,now)

                    execution.run_session(lambda:order.start(ui,ui.preview),submit=submit,
                                          transfer=order.transfer,show=None,prompt=None,repaint=None,
                                          interactive=False,suspend=lambda s:s.lost or s.sequence>0)
                    session = ui.session
                    self.assertTrue(session.lost)
                    self.assertIsNone(session.active)
                    self.assertIsNone(session.decision().grade)
                    self.assertFalse(any(image.read_bytes()))
                    report = io.StringIO()
                    export_prefix(host.records,session.journal_witness,report,native=order.recorder)
                    verify_saved_report(host.records,io.BytesIO(report.getvalue().encode()),incomplete=True)
