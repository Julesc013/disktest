"""W14-01/03/04/06 A04/A05/A09/A11/A12/A24. The installed command boundary."""
from contextlib import redirect_stderr
from io import StringIO
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import patch
import os
import termios

from disktest import bootstrap, locations, workshop
from disktest.disposable import BindingChanged
from disktest.linux_station import LinuxLease
from .test_sas_link import page, port, HBA, PORT, SECOND, QUIET


class InstalledOrders(TestCase):
    def invoke(self, *args, scope="system", elevated=True, failure=None, output=None):
        if output is None:
            output = StringIO()
        with patch.object(bootstrap,"_restore_operator") as drop, \
                patch.object(locations,"_installation",return_value=(scope,"/usr/local")), \
                patch.object(bootstrap.sys,"flags",SimpleNamespace(isolated=1,no_site=1)), \
                patch.object(os,"getuid",return_value=0), patch.object(os,"geteuid",return_value=0 if elevated else 1010), \
                patch.dict(os.environ,SUDO_UID="1010",SUDO_GID="1010",SUDO_USER="technician"), \
                patch.object(workshop,"supervised",return_value=3,side_effect=failure) as begin, \
                patch.object(bootstrap.engine,"main",return_value=81) as offline, redirect_stderr(output):
            code = bootstrap.main(list(args))
        return code, begin, drop, offline, output.getvalue()

    def test_managed_technician_keeps_device_owner_separate_and_propagates_grade(self):
        code, begin, drop, offline, errors = self.invoke("--workshop")
        self.assertEqual((code,errors),(3,""))
        begin.assert_called_once_with(dedicated=True)
        drop.assert_not_called()
        offline.assert_not_called()

    def test_plain_sudo_enters_the_same_physical_picker_without_a_fictional_fallback(self):
        code, begin, drop, offline, errors = self.invoke()
        self.assertEqual((code, errors), (3, ""))
        begin.assert_called_once_with(dedicated=True)
        drop.assert_not_called()
        offline.assert_not_called()
        for scope in ("user", "portable", "custom"):
            code, begin, _, offline, errors = self.invoke(scope=scope)
            self.assertEqual(code, 125)
            self.assertIn("system", errors)
            begin.assert_not_called()
            offline.assert_not_called()

    def test_inventory_and_rehearsals_always_restore_the_operator(self):
        for option in ("--demo","--inventory","--settings","--scripted","--version","--verify-report"):
            code, begin, drop, offline, _ = self.invoke(option)
            self.assertEqual(code,81)
            drop.assert_called_once()
            begin.assert_not_called()
            offline.assert_called_once()

    def test_no_path_override_scripted_approval_or_mixed_mode(self):
        for args,kwargs in [
                (("--workshop",),dict(scope="user")), (("--workshop",),dict(scope="portable")),
                (("--workshop",),dict(elevated=False)), (("--workshop","/dev/example"),{}),
                (("--inventory","--workshop"),{}), (("--workshop","--scripted","read"),{}),
                (("--workshop=read",),{}), (("--workshop","--workshop"),{})]:
            with self.subTest(args=args,kwargs=kwargs):
                code, begin, drop, offline, message = self.invoke(*args,**kwargs)
                self.assertNotEqual(code,0)
                self.assertTrue(message.strip())
                begin.assert_not_called()
                offline.assert_not_called()

    def test_lost_station_and_early_exit_do_not_fall_through_to_a_rehearsal(self):
        for error,want in ((PermissionError("lost station"),3),(EOFError(),3),(KeyboardInterrupt(),130),
                           (BindingChanged("station was replaced"),3)):
            code, begin, _, offline, message = self.invoke("--workshop",failure=error)
            self.assertEqual(code,want)
            self.assertTrue(message.strip())
            begin.assert_called_once()
            offline.assert_not_called()

    def test_projection_failure_terminal_error_and_lost_warning_channel_are_stops(self):
        class Failed(StringIO):
            def write(self,text):
                raise BrokenPipeError("unavailable")
        for failure in (RuntimeError("private report projection unavailable"),
                        termios.error(5,"terminal failed"), PermissionError("station\nchanged")):
            for output in (StringIO(),Failed()):
                with self.subTest(kind=type(failure).__name__,channel=type(output).__name__):
                    code,begin,_,offline,message = self.invoke("--workshop",failure=failure,output=output)
                    self.assertEqual(code,3)
                    self.assertEqual(message.count("\n"),int(not isinstance(output,Failed)))
                    self.assertNotIn("Traceback",message)
                    if type(failure) is RuntimeError and message:
                        self.assertIn("private report projection unavailable",message)
                    begin.assert_called_once()
                    offline.assert_not_called()


class SinglePort(TestCase):
    def test_cached_second_target_port_is_hidden_before_selection_or_open(self):
        from .test_station_picker import private_station
        from disktest.simulation.host_fixture import descriptor,NAA,page as vpd
        with private_station() as (_,root,image,opens):
            folder = root/"leases"
            folder.mkdir(mode=0o700,exist_ok=True)
            path = folder/"initiators"
            path.write_text("naa."+HBA+"\n")
            path.chmod(0o600)
            picker = workshop.Workshop(root/"records",dedicated=True)
            ports = root/"devices/sda/device/vpd_pg83"
            for addresses in ((PORT,), (PORT,SECOND), (SECOND,PORT), (PORT,)):
                ports.write_bytes(vpd(0x83,descriptor(NAA)+b"".join(
                    descriptor(address,port=True) for address in addresses)))
                with self.subTest(ports=addresses):
                    self.assertEqual(len(picker.refresh().rows),int(len(addresses)==1))
            self.assertFalse(opens)
            self.assertFalse(any(image.read_bytes()))

    def test_an_idle_second_port_cannot_certify_a_single_port_station(self):
        # Same local indicators, history and counters on both sides. Only
        # the number of independently addressable target ports differs.
        direct = ("naa."+PORT,"naa."+HBA,3)
        station = LinuxLease(dedicated=True)
        station.route = SimpleNamespace(peer=direct)
        station.owner = SimpleNamespace(initial=SimpleNamespace(identity=SimpleNamespace(unit_id="naa.5")))

        def observe(*ports):
            data = {"request-sense":QUIET,"ports":page(*ports)}
            return station._link(lambda name:SimpleNamespace(clean=True,payload=data[name]))

        self.assertEqual(len(observe(port())[1].ports),1)
        self.assertEqual(station.target_errors, (0, 0, 0, 0))
        self.assertFalse(station.link_reset)
        for rate in (0,1):
            with self.assertRaisesRegex(PermissionError,"single.port"):
                observe(port(),port(2,SECOND,None,attached=0,rate=rate))
        self.assertEqual(station.target_errors, (0, 0, 0, 0))


class StationScope(TestCase):
    """Administrator-designated initiators. The system runtime folder is a private fixture."""
    def test_absent_malformed_and_different_station_cannot_admit_a_drive(self):
        from .test_station_picker import private_station
        with private_station() as (_, root, image, opens):
            folder = root/"leases"
            folder.mkdir(mode=0o700,exist_ok=True)
            path = folder/"initiators"
            good = "naa."+HBA+"\n"
            for value in (None, "", good+good, "naa."+PORT+"\n", good+"*", "no\n"):
                if value is not None:
                    path.write_text(value)
                    path.chmod(0o600)
                with self.subTest(value=value):
                    view = workshop.Workshop(root/"records",dedicated=True).refresh()
                    self.assertFalse(view.rows)
                    self.assertIn("initiator",str(view.excluded).lower())
            path.write_text(good)
            path.chmod(0o644)
            self.assertFalse(workshop.Workshop(root/"records",dedicated=True).refresh().rows)
            path.chmod(0o600)
            self.assertEqual(len(workshop.Workshop(root/"records",dedicated=True).refresh().rows),1)
            copy = folder/"another"
            path.rename(copy)
            path.symlink_to(copy)
            self.assertFalse(workshop.Workshop(root/"records",dedicated=True).refresh().rows)
            self.assertFalse(opens)
            self.assertFalse(any(image.read_bytes()))

    def test_first_run_setup_is_explicit_rechecked_and_never_opens_a_drive(self):
        from .test_station_picker import private_station
        from unittest.mock import Mock
        with private_station() as (_,root,image,opens):
            host = workshop.Workshop(root/"records", dedicated=True)
            path = root/"leases/initiators"
            with patch.object(workshop, "ask", side_effect=["exit"]), patch.object(workshop, "say") as show:
                self.assertIsNone(workshop._pick(host, Mock()))
                self.assertIn("initiator", str(show.call_args_list).lower())
            self.assertFalse(path.exists())
            with patch.object(workshop, "ask", side_effect=["setup", "exit"]), \
                    patch.object(workshop.workflow, "confirmation", return_value=""), patch.object(workshop, "say"):
                self.assertIsNone(workshop._pick(host, Mock()))
            self.assertFalse(path.exists())
            with patch.object(workshop, "ask", side_effect=["setup", "1"]), \
                    patch.object(workshop.workflow, "confirmation", return_value="1"), patch.object(workshop, "say"):
                row, station = workshop._pick(host, Mock())
            self.assertEqual(path.read_text(), "naa."+HBA+"\n")
            self.assertEqual(path.stat().st_mode & 0o777, 0o600)
            self.assertEqual(row.drive.path, "/dev/sda")
            self.assertIsNotNone(station.exclusion.bench)
            self.assertFalse(opens)
            self.assertFalse(any(image.read_bytes()))

    def test_replacing_identical_station_scope_invalidates_selection_and_owner(self):
        from .test_station_picker import private_station
        from disktest import linux_station, sas_order
        with private_station() as (_,root,image,opens):
            folder = root/"leases"
            folder.mkdir(mode=0o700,exist_ok=True)
            path = folder/"initiators"
            def install():
                new = folder/"next"
                new.write_text("naa."+HBA+"\n")
                new.chmod(0o600)
                new.replace(path)
            install()
            host = workshop.Workshop(root/"records",dedicated=True)
            old = host.refresh()
            self.assertEqual(len(old.rows),1)
            install()
            with self.assertRaisesRegex(PermissionError,"initiator"):
                host.select(old,1)
            self.assertEqual(len(opens),0)
            row, station = host.select(host.refresh(),1)
            with patch.object(linux_station,"_protect_devices"), \
                    patch.object(sas_order._Owned,"_probe_diagnostics",return_value=None) as probe:
                with sas_order.acquire_native(row,folder,host.records,station=station):
                    probe.assert_called_once_with()
                    install()
                    with self.assertRaisesRegex(PermissionError,"initiator"):
                        station.exclusion.check(row.drive)
                    self.assertFalse(station.exclusion.owner._active)
            self.assertFalse(any(image.read_bytes()))

    def test_station_setup_rejects_bad_choices_changed_wiring_and_new_site_policy(self):
        from unittest.mock import Mock
        from .test_station_picker import private_station
        with private_station() as (_,root,image,opens):
            host = workshop.Workshop(root/"records", dedicated=True)
            host.refresh()
            path = root/"leases/initiators"
            with patch.object(workshop, "say"), patch.object(workshop.workflow,"confirmation") as confirm:
                for reply in ("1 1","1 2","0","-1","01","a",""):
                    confirm.return_value = reply
                    workshop._setup(host,Mock())
                    self.assertFalse(path.exists())
                confirm.return_value = "1"
                with patch.object(workshop,"attachment",return_value=None):
                    with self.assertRaisesRegex(PermissionError,"changed"):
                        workshop._setup(host,Mock())
                self.assertFalse(path.exists())
                def install_policy(*args, **kwargs):
                    path.parent.mkdir(mode=0o700,exist_ok=True)
                    path.write_text("naa."+SECOND+"\n")
                    path.chmod(0o600)
                    return "1"
                confirm.side_effect = install_policy
                with self.assertRaises(FileExistsError):
                    workshop._setup(host,Mock())
                self.assertEqual(path.read_text(), "naa."+SECOND+"\n")
                self.assertFalse(list(path.parent.glob(".station-*")))
            self.assertFalse(opens)
            self.assertFalse(any(image.read_bytes()))

    def test_transient_scan_failure_allows_a_new_scan_without_selecting(self):
        from unittest.mock import Mock
        host = Mock(dedicated=True,adapters={})
        host.refresh.side_effect = [OSError("scan interrupted"), SimpleNamespace(rows=(),excluded=())]
        with patch.object(workshop.workflow, "choose", return_value="refresh"), \
                patch.object(workshop, "ask", side_effect=["refresh","exit"]), \
                patch.object(workshop, "say") as show, patch.object(workshop.workflow,"present_drives"):
            self.assertIsNone(workshop._pick(host, Mock()))
            self.assertIn("scan interrupted", str(show.call_args_list))
        self.assertEqual(host.refresh.call_count,2)
        host.select.assert_not_called()
