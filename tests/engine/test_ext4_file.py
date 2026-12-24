"""A11/A14/A16. Known new ordinary files only, no mount or device targets."""
import os
from struct import pack_into
from unittest import TestCase, skipUnless
from unittest.mock import patch

TOOLS = ("/usr/sbin/mke2fs", "/usr/sbin/e2fsck")


def header(identifier):
    raw = bytearray(1024)
    for offset, value in ((0, 4096), (4, 4096), (0x18, 2), (0x20, 32768), (0x60, 0x40)):
        pack_into("<I", raw, offset, value)
    pack_into("<HH", raw, 0x38, 0xef53, 1)
    raw[0x68:0x78] = identifier
    return bytes(raw)


class Ext4File(TestCase):
    def test_superblock_cannot_substitute_for_extent_identity_or_clean_state(self):
        from disktest.ext4 import validate
        run = bytes(range(16))
        raw = header(run)
        validate(raw, run, 16 << 20)
        for index in (4, 0x18, 0x38, 0x3a, 0x68, 0x150):
            with self.subTest(offset=index), self.assertRaises(ValueError):
                validate(raw[:index]+bytes([raw[index]^1])+raw[index+1:], run, 16 << 20)
        with self.assertRaises(ValueError):
            validate(raw[:1023], run, 16 << 20)

    def test_checker_must_agree_without_mutating_even_uninspected_data(self):
        from disktest import ext4
        for failure in ("none", "format", "check", "changed", "short"):
            commands = []
            def trial(tool, fd, identity):
                commands.append(tool)
                self.assertEqual(os.fstat(fd).st_size, 16 << 20)
                if tool == TOOLS[0]:
                    os.pwrite(fd, header(identity), 1024)
                    if failure == "short":
                        os.ftruncate(fd, 4096)
                    return int(failure == "format")
                with self.assertRaises(OSError):
                    os.pwrite(fd, b"q", 0)
                if failure == "changed":
                    with open("/proc/self/fd/%d" % fd, "r+b") as alternate:
                        alternate.seek(2 << 20)
                        alternate.write(b"q")
                return int(failure == "check")
            with self.subTest(failure=failure), patch.object(ext4, "_invoke", trial):
                if failure == "none":
                    self.assertEqual(ext4.exercise().size, 16 << 20)
                else:
                    with self.assertRaises((OSError, ValueError, RuntimeError)):
                        ext4.exercise()
                self.assertEqual(commands, list(TOOLS[:1] if failure in ("format", "short") else TOOLS))

    @skipUnless(all(os.access(tool, os.X_OK) for tool in TOOLS), "native e2fsprogs unavailable")
    def test_real_tools_check_one_private_image_without_mounting_it(self):
        from disktest.ext4 import exercise
        result = exercise()
        self.assertEqual(result.size, 16777216)
        self.assertEqual(len(result.digest), 64)
        self.assertEqual(result.before, result.digest)

    def test_partition_round_trip_has_exact_boundaries_and_an_independent_reader(self):
        from disktest import ext4
        size = 12 << 20
        for unit,first,end_gap in ((512,17408,16896),(4096,24576,20480)):
            with self.subTest(unit=unit):
                calls = []
                def tool(name,fd,identity):
                    info = os.fstat(fd)
                    self.assertEqual(info.st_size,size)
                    calls.append((name,info.st_dev,info.st_ino))
                    if name==TOOLS[0]:
                        raw = bytearray(header(identity))
                        pack_into("<I",raw,4,size//4096)
                        os.pwrite(fd,raw,1024)
                        os.pwrite(fd,b"begin",0)
                        os.pwrite(fd,b"end",size-3)
                    else:
                        self.assertEqual(os.pread(fd,5,0),b"begin")
                        self.assertEqual(os.pread(fd,3,size-3),b"end")
                        with self.assertRaises(OSError):
                            os.pwrite(fd,b"x",0)
                    return 0
                with patch.object(ext4,"_invoke",tool):
                    result = ext4.exercise_partition(unit)
                self.assertEqual([row[0] for row in calls],list(TOOLS))
                self.assertNotEqual(calls[0][1:],calls[1][1:])
                self.assertEqual(result.span,(first,first+size))
                self.assertEqual(result.capacity,first+size+end_gap)
                self.assertEqual(result.image.size,size)
                self.assertEqual(result.image.before,result.image.digest)
                self.assertEqual(len(result.image.digest),64)

    def test_partition_trial_cannot_accept_failed_tools_or_a_changed_medium(self):
        from disktest import ext4
        from disktest.disposable import _DisposableFile
        original = _DisposableFile.write
        size = 12 << 20
        for failure in ("format","geometry","first","last","inside","copy","checker","late"):
            with self.subTest(failure=failure):
                outer = []
                def tool(name,fd,identity):
                    if name==TOOLS[0]:
                        raw = bytearray(header(identity))
                        if failure!="geometry":
                            pack_into("<I",raw,4,size//4096)
                        os.pwrite(fd,raw,1024)
                        return int(failure=="format")
                    if failure=="late":
                        original(outer[0],17408+3,b"z")
                    return int(failure=="checker")
                def change(storage,offset,data):
                    receipt = original(storage,offset,data)
                    if storage.capacity>size and offset==17408:
                        outer.append(storage)
                        at = {"first":512,"last":storage.capacity-512,"inside":offset+7}.get(failure)
                        if at is not None:
                            original(storage,at,b"!")
                    if failure=="copy" and storage.capacity==size and offset==0:
                        original(storage,12,b"!")
                    return receipt
                with patch.object(ext4,"_invoke",tool),patch.object(_DisposableFile,"write",change):
                    with self.assertRaises((ValueError,OSError,RuntimeError)):
                        ext4.exercise_partition(512)
        for bad in (None,512.0,True,520,4097,"/dev/example"):
            with self.subTest(unit=bad),patch.object(ext4,"_invoke") as tool,self.assertRaises(ValueError):
                try:
                    ext4.exercise_partition(bad)
                finally:
                    tool.assert_not_called()

    @skipUnless(all(os.access(tool,os.X_OK) for tool in TOOLS), "native e2fsprogs unavailable")
    def test_native_filesystem_round_trip_inside_exact_temporary_gpt(self):
        from disktest.ext4 import exercise_partition
        for unit in (512,4096):
            with self.subTest(unit=unit):
                result = exercise_partition(unit)
                self.assertEqual(result.image.size,12<<20)
                self.assertEqual(result.image.before,result.image.digest)
                self.assertEqual(result.span[1]-result.span[0],12<<20)
