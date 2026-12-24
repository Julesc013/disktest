"""W14-03 A04/A09/A12. Exact-device admission, no host policy calls."""
from contextlib import ExitStack
from pathlib import Path
import os
import struct
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from .test_linux_station import connected, prepare, run


def allows(policy, access, device, major, minor):
    """Interpret the six instructions independently, using Linux UAPI values."""
    packet = struct.pack("<III",access<<16 | device, major, minor)
    pc, registers = 0, {}
    while pc < len(policy):
        code, args, skip, imm = struct.unpack_from("<BBhi",policy,pc)
        dst, src = args & 15, args >> 4
        pc += 8
        assert skip >= 0
        if code == 0x61:
            assert src == 1 and skip in (0,4,8)
            registers[dst], = struct.unpack_from("<I",packet,skip)
        elif code == 0x57:
            registers[dst] &= imm
        elif code == 0x55:
            if registers[dst] != imm:
                pc += 8*skip
        elif code == 0x45:
            if registers[dst] & imm:
                pc += 8*skip
        elif code == 0xb7:
            registers[dst] = imm
        else:
            assert code == 0x95 and registers[0] in (0,1)
            return bool(registers[0])
    raise AssertionError("unterminated program")


class Policy(TestCase):
    def test_same_numbers_across_names_do_not_affect_neighbours_or_mknod(self):
        from disktest.device_access import policy
        selection = frozenset({("block",(8,0)),("block",(8,1)),("char",(21,2)),("char",(248,1))})
        program = policy(selection)
        for mode in (1,2,4,6):
            for kind,key in ((1,"block"),(2,"char")):
                for major in (8,21,248,259):
                    for minor in (0,1,2,3,16,255,1048575):
                        allowed = mode==1 or (key,(major,minor)) not in selection
                        self.assertEqual(allows(program,mode,kind,major,minor),allowed)

    def test_sixteen_independent_links_and_large_partition_numbers(self):
        from disktest.device_access import policy
        programs = [policy(frozenset({("block",(259,i)),("char",(21,i))})) for i in range(16)]
        for removed in (None,4):
            for i in range(17):
                self.assertEqual(all(allows(p,6,1,259,i) for j,p in enumerate(programs) if j!=removed),
                                 i in (removed,16))
        data = policy(frozenset(("block",(259,i)) for i in range(1025)))
        self.assertFalse(allows(data,4,1,259,1024))
        self.assertTrue(allows(data,2,1,259,1025))

    def test_malformed_or_empty_scope_must_never_produce_a_policy(self):
        from disktest.device_access import policy
        for scope in ((), (("block",(8,0)),), frozenset(), frozenset({("other",(8,1))}),
                      frozenset({("char",(True,1))}), frozenset({("block",(8,2**20))})):
            with self.assertRaises(ValueError):
                policy(scope)


class Link(TestCase):
    def test_only_attached_link_for_the_expected_program_and_host_is_valid(self):
        from disktest.device_access import protect
        with TemporaryDirectory() as tmp:
            folder = Path(tmp)
            fds = []
            def attach(cgroup, program):
                self.assertTrue(os.path.samestat(os.fstat(cgroup),folder.stat()))
                self.assertFalse(allows(program,4,1,8,0))
                fds.append(os.dup(cgroup))
                return fds[-1],17
            scope = frozenset({("block",(8,0))})
            valid = (3,99,17,folder.stat().st_ino,6)
            with patch("disktest.device_access._root",lambda:os.open(folder,os.O_RDONLY)), \
                    patch("disktest.device_access._attach",attach), \
                    patch("disktest.device_access._info",return_value=valid) as info:
                with ExitStack() as stack:
                    guard = protect(stack,scope)
                    guard.check()
                    for i in range(5):
                        info.return_value = valid[:i]+(valid[i]+1,)+valid[i+1:]
                        with self.assertRaises(PermissionError):
                            guard.check()
                with self.assertRaises(OSError):
                    os.fstat(fds[-1])
                for i in (0,2,3,4):
                    info.return_value = valid[:i]+(valid[i]+1,)+valid[i+1:]
                    with ExitStack() as stack,self.assertRaises(PermissionError):
                        protect(stack,scope)
                    with self.assertRaises(OSError):
                        os.fstat(fds[-1])


class HeldEndpoints(TestCase):
    def test_lost_protection_prevents_approval_and_writes(self):
        from disktest import linux_station
        for lose in (False,True):
            with patch.object(linux_station,"_protect_devices") as protect, connected() as (order,image,*_):
                protect.assert_called_once()
                _,disk,sg,scope = protect.call_args[0]
                self.assertTrue(os.path.samestat(os.fstat(disk),image.stat()))
                self.assertIn(("block",order.drive.device),scope)
                self.assertIn(("char",order.owner.station.exclusion.route.number),scope)
                ui = prepare(order,"verify")
                if lose:
                    protect.return_value.check.side_effect = PermissionError("lost device guard")
                    with self.assertRaises(PermissionError):
                        order.start(ui,ui.preview)
                    self.assertFalse(any(image.read_bytes()))
                else:
                    self.assertEqual(run(order,ui).decision().grade,"PASS")
                    self.assertTrue(any(image.read_bytes()))

    def test_dropping_or_replacing_the_guard_handle_does_not_reenable_access(self):
        from disktest import linux_station
        for lost in (None,object()):
            with patch.object(linux_station,"_protect_devices"), connected() as (order,image,lease,*_):
                ui = prepare(order,"verify")
                lease.access = lost
                with self.assertRaises(PermissionError):
                    order.start(ui,ui.preview)
                self.assertFalse(any(image.read_bytes()))

    def test_unavailable_host_protection_prevents_even_intake(self):
        from disktest import linux_station
        with patch.object(linux_station,"_protect_devices",side_effect=PermissionError("device guard unavailable")):
            with self.assertRaisesRegex(PermissionError,"device guard unavailable"):
                with connected():
                    self.fail("entered without isolation")
