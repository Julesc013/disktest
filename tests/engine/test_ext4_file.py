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
