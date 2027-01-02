"""Independent review counterexamples for B03, B04, B07 and B09."""
from dataclasses import replace
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock, patch

from disktest import device, policy, filesystem
from disktest.command import Commands
from disktest.model import Completion, Mount, Order, Unsafe
from disktest.output import Output
from .bench import Bench, LENGTH


class Revalidate(unittest.TestCase):
    def test_change_after_first_release_prevents_second_release_and_raw_access(self):
        for event in ("replacement", "writer", "new partition", "same"):
            with self.subTest(event=event), TemporaryDirectory() as tmp:
                b = Bench()
                b.image = Path(tmp, "fictional")
                b.image.touch()
                disk = b.resolve("fictional")
                ids = frozenset({disk.dev_id, (42, 2), (42, 3)})
                mounts = tuple(Mount(i, (42, i), Path(f"/media/{i}"), "station") for i in (2, 3))
                use = replace(b.use(disk), backing_ids=ids, mounts=mounts)
                plan = policy.resolve_order(disk, use, b.observe(disk, "initial"),
                                            Order("Q", "Lab", "read", False))
                cmd = Mock(interrupted=False, waiting=False)
                cmd.log.root = Path(tmp)
                released = []
                after_release = 0

                def run(argv, **kwargs):
                    self.assertEqual(argv[0], "umount")
                    released.append(argv[-1])
                    return Completion(argv, 0, "", "")

                def observe(_):
                    nonlocal after_release
                    if len(released) == 2:
                        after_release += 1
                    members = ids | {(42, 4)} if event == "new partition" and after_release > 1 else ids
                    return replace(use, mounts=mounts[len(released):], backing_ids=members)

                def writers(_):
                    if released and event == "writer":
                        raise Unsafe("Competing writer")

                def same(*args):
                    return not (released and event == "replacement")

                cmd.run.side_effect = run
                with (patch("os.geteuid", return_value=0), patch.object(device, "same_target", same),
                      patch.object(device, "check_writers", writers), patch.object(device, "inspect_use", observe)):
                    if event == "same":
                        with device.prepare(plan, cmd):
                            self.assertEqual(released, ["/media/2", "/media/3"])
                    else:
                        with self.assertRaises(Unsafe):
                            with device.prepare(plan, cmd):
                                self.fail("Stale plan reached the writer")
                        if event != "new partition":
                            self.assertEqual(released, ["/media/2"])

    def test_recheck_after_resume_precedes_even_the_first_byte(self):
        original, ask = Commands.begin, Output.ask
        for pause in ("Write and compare sample", "Full zero"):
            for competitor in (False, True):
                with self.subTest(step=pause, writer=competitor):
                    job = Bench()
                    changed = False

                    def start(cmd, step, *args):
                        original(cmd, step, *args)
                        if step == pause:
                            cmd.interrupted = True

                    def answer(log, prompt):
                        nonlocal changed
                        if not prompt:
                            changed = competitor
                        return ask(log, prompt)

                    def verify(target):
                        if changed:
                            raise Unsafe("Competing writer at Resume")

                    job.verify = verify
                    with (patch.object(Commands, "begin", start), patch.object(Output, "ask", answer),
                          patch("select.select", return_value=([1], [], []))):
                        job.run(["--mode", "zero", "fictional"], "Q\nB\ny\ny\nr\n")
                    if competitor:
                        self.assertEqual(job.code, 2)
                        self.assertNotIn("$ dd ", job.text)
                        self.assertEqual(job.after[:512], job.before[:512])
                        if pause.startswith("Write"):
                            self.assertTrue(job.before == job.after)
                    else:
                        self.assertEqual(job.code, 0)
                        self.assertTrue(job.after == bytes(LENGTH))

    def test_last_control_response_is_consumed_before_the_terminal_is_returned(self):
        job = Bench()
        baseline = job.observe
        def observe(disk, phase, epoch, commands):
            if phase == "final":
                commands.interrupted = True
                commands.poll()
                self.assertTrue(commands.waiting)
            return baseline(disk, phase)
        job.observe = observe
        with patch("select.select", return_value=([], [], [])):
            job.run(["fictional"], "Q\nBrand\ny\ny\ne\n")
        outcome, = [r for r in map(json.loads, job.debug[0].splitlines()) if r["kind"] == "order-outcome"]
        self.assertTrue(outcome["ended"])
        self.assertIn("End testing and assess", job.logs[0])

    def test_only_the_order_mount_is_allowed_during_the_file_test(self):
        job = Bench()
        job.image = Path("fictional")
        disk = job.resolve("fictional")
        child = (42, 2)
        members = frozenset({disk.dev_id, child})
        expected = Path("/private/session/own")
        mount = Mount(7, child, expected, "station")
        target = Mock(device=disk, backing_ids=members)
        use = replace(job.use(disk), backing_ids=members, mounts=(mount,))
        with (patch.object(device, "same_target", return_value=True),
              patch.object(device, "check_writers"),
              patch.object(device, "inspect_use", return_value=use) as observed):
            device.recheck(target, mounted=mount)
            for actual in ((), (replace(mount, mount_id=8),), (replace(mount, path=Path("/other")),),
                           (replace(mount, dev_id=disk.dev_id),), (mount, mount)):
                observed.return_value = replace(use, mounts=actual)
                with self.assertRaisesRegex(Unsafe, "mount state"):
                    device.recheck(target, mounted=mount)

    def test_resumed_gpt_creation_cannot_clear_even_the_first_extent_after_a_change(self):
        cmd, target = Mock(), Mock()
        timeline = []
        def answer():
            timeline.append("resume")
            return False
        def check(_):
            timeline.append("observe")
            raise Unsafe("Competing writer")
        cmd.stop_requested.side_effect = answer
        with patch.object(device, "recheck", check), self.assertRaisesRegex(Unsafe, "writer"):
            filesystem.create_partition(target, Mock(), cmd)
        self.assertEqual(timeline, ["resume", "observe"])
        cmd.blocking.assert_not_called()

    def test_private_mount_replacement_is_neither_used_nor_detached(self):
        for event in ("none", "new ID", "wrong source", "changed before release", "skip", "wrong at mount"):
            with self.subTest(event=event), TemporaryDirectory() as tmp, TemporaryDirectory() as area:
                job = Bench()
                job.image = Path(tmp, "fictional")
                disk = job.resolve("fictional")
                child = (Path(tmp, "child"), (42, 2))
                child[0].touch()
                members = frozenset({disk.dev_id, child[1]})
                target = Mock(device=disk, backing_ids=members)
                cmd, layout = Mock(skip=False, end=False, waiting=False, interrupted=False), Mock(fs_id="expected")
                cmd.log.root = Path(area)
                mounted, compared, detached = [], [], []

                def run(argv, **kwargs):
                    if argv[0] == "mount":
                        ident = (42, 9) if event == "wrong at mount" else child[1]
                        mounted.append(Mount(104+len(detached), ident, Path(argv[-1]), "station"))
                    elif argv[0] == "umount":
                        detached.append(mounted.pop().mount_id)
                    return Completion(argv, 0, "expected" if argv[0] == "blkid" else "", "")

                def pause():
                    if mounted:
                        if event == "new ID":
                            mounted[0] = replace(mounted[0], mount_id=999)
                        if event == "wrong source":
                            mounted[0] = replace(mounted[0], dev_id=(42, 9), mount_id=999)
                        cmd.skip = event == "skip"
                    return cmd.skip

                def exercise(*_):
                    compared.append(mounted[0].mount_id)
                    if event == "changed before release":
                        mounted[0] = replace(mounted[0], mount_id=999)

                def observe(_):
                    return replace(job.use(disk), backing_ids=members, mounts=tuple(mounted))

                cmd.run.side_effect = run
                cmd.stop_requested.side_effect = pause
                with (patch.object(filesystem, "expected_child", return_value=child),
                      patch.object(filesystem, "verify_child"),
                      patch.object(filesystem, "require_clear_signature"),
                      patch.object(filesystem, "file_check", exercise),
                      patch.object(device, "pair", side_effect=lambda _: mounted[0].dev_id if mounted else (1, 1)),
                      patch.object(device, "close_raw"), patch.object(device, "acquire_raw"),
                      patch.object(device, "confirm_claim"), patch.object(device, "inspect_use", observe)):
                    if event in ("none", "skip"):
                        self.assertTrue(filesystem.exercise_filesystem(target, child, layout, cmd))
                        self.assertEqual(compared, [104, 105] if event == "none" else [])
                        self.assertEqual(detached, [104, 105] if event == "none" else [104])
                    else:
                        with self.assertRaises(Unsafe):
                            filesystem.exercise_filesystem(target, child, layout, cmd)
                        self.assertEqual(compared, [104] if event == "changed before release" else [])
                        self.assertEqual(detached, [])
