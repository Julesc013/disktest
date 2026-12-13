"""Shared preservation fixtures. Test cases own the expected outcomes."""
from disktest import command_contracts


def assert_preserved(test, runner, outcome):
    test.assertEqual(outcome.written_bytes, 0)
    test.assertEqual(outcome.persisted_bytes, 0)
    test.assertFalse(outcome.mutation_attempted)
    for argv in runner.history:
        test.assertEqual(command_contracts.command_effect(argv), "observe", argv)
        test.assertNotIn(argv[0], ("parted", "mkfs.ext4", "mke2fs", "blkdiscard", "sg_start", "sg_sync"), argv)
        test.assertFalse(argv[0] == "smartctl" and ("-t" in argv or "--test" in argv), argv)
        test.assertFalse(argv[:2] == ["nvme", "device-self-test"], argv)
