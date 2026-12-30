"""W14-01/03/06 · A04–A06/A11/A28. Restricted tasks live through both surveys."""
from pathlib import Path
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import patch

from disktest import linux_view as view
from .test_station_picker import private_station
from .test_station_recovery import service


class RestrictedService(TestCase):
    def test_separate_filesystem_must_match_a_checked_host_mount(self):
        with private_station() as (host,root,image,opens):
            peer = service(root)
            original = Path.stat
            def other(path, *args, **kwargs):
                result = original(path,*args,**kwargs)
                if path == peer/"root":
                    return SimpleNamespace(st_dev=view.os.makedev(0,99),st_ino=result.st_ino)
                return result
            with patch.object(Path,"stat",other), patch.object(view,"_root_mount",create=True,return_value=67):
                host_table = root/"proc/self/mountinfo"
                source = host_table.read_text()
                for ident,dev in ((67,"0:99"),(68,"0:99"),(67,"0:98")):
                    host_table.write_text(source+"%d 31 %s / /run/isolated rw - tmpfs tmpfs rw\n"%(ident,dev))
                    if (ident,dev)==(67,"0:99"):
                        row, = host.refresh().rows
                        self.assertEqual(row.drive.path,"/dev/sda")
                    else:
                        with self.assertRaisesRegex(ValueError,"another filesystem"):
                            host.refresh()
                self.assertFalse(opens or any(image.read_bytes()))

    def test_independent_namespace_accounts_for_invisible_mounts(self):
        with private_station() as (host,root,image,opens):
            peer = service(root,"ns2")
            from disktest.simulation.host_fixture import node
            node(root,"sda1","8:1",None,None,(root/"dev/block/8:0").resolve())
            base = ((31,(253,0),"ext4"),)
            with patch.object(view,"_dev",return_value=(253,0)), patch.object(view,"_root_mount",create=True,return_value=31), \
                    patch.object(view,"_foreign_mounts",create=True,return_value=base) as tables:
                row, = host.refresh().rows
                self.assertEqual(row.drive.path,"/dev/sda")
                self.assertEqual(tables.call_count,2)
                for dev in ((8,0),(8,1)):
                    tables.return_value = base+((83,dev,"ext4"),)
                    self.assertFalse(host.refresh().rows)
                tables.return_value = base+((84,(0,90),"overlay"),)
                with self.assertRaisesRegex(PermissionError,"unresolved mounted"):
                    host.refresh()
                tables.return_value = ((55,(253,0),"ext4"),)
                with self.assertRaisesRegex(ValueError,"mountinfo"):
                    host.refresh()
                self.assertEqual((peer/"mountinfo").read_bytes(),b"")
                self.assertFalse(opens or any(image.read_bytes()))

    def test_one_key_selects_only_an_unambiguous_number(self):
        from disktest import menu
        for count,entered,expected in ((8,b"2","2"),(12,b"1",None),(12,b"12","12"),(8,b"0",None)):
            choices = {str(i):i for i in range(1,count+1)}
            with patch.object(menu,"_byte",side_effect=[bytes([c]) for c in entered]+[EOFError()]), \
                    patch.object(menu.select,"select",return_value=([],[],[])):
                try:
                    reply = next(menu._commands(1,choices,draft=True,number_keys=True))
                except EOFError:
                    reply = None
                self.assertEqual(reply,expected)

class PinnedNamespace(TestCase):
    def test_complete_stable_enumeration_including_nonroot_mount(self):
        import struct
        def observe(error):
            rounds = []
            def call(number, namespace, key, mask, data, size):
                self.assertEqual(namespace,101)
                if number==458:
                    rounds.append(1)
                    struct.pack_into("=QQ",data,0,401,402+int(error=="race" and len(rounds)>1))
                    return 1 if error=="missing" else 2
                self.assertEqual((number,mask),(457,0x63))
                struct.pack_into("=IIQII",data,0,517,0,mask,8,key-401)
                struct.pack_into("=IQQI",data,36,0,key,401,key-400)
                struct.pack_into("=Q",data,112,101+int(error=="unbound"))
                data[512:517] = b"ext4\0"
                return 0
            with patch.object(view,"_namespace_info",return_value=(2,101)), \
                    patch.object(view,"_mount_call",side_effect=call), \
                    patch.object(view.platform,"machine",return_value="x86_64"), \
                    patch.object(view.sys,"platform","linux"):
                return view._foreign_mounts(0)
        self.assertEqual(observe(None),[(1,(8,0),"ext4"),(2,(8,1),"ext4")])
        for bad in ("race","missing","unbound"):
            with self.assertRaises(ValueError):
                observe(bad)
