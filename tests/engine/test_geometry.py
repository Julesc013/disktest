"""A04/A08/A16/A28. Exercise discovery, bytes, settlement and independent replay."""
from dataclasses import replace
from unittest import TestCase

from .bench import HDD, ORDER, RULES
from disktest.simulation.host_fixture import rig, SELECTED, PAGES
from disktest.simulation.direct_fixture import trial
from .test_direct_order import prepare, run
from disktest.evidence import replay
from disktest.model import LayoutState, LayoutObservation
from disktest.policy import plan
from disktest.sas_wire import identify


class Geometry(TestCase):
    def test_512e_requires_agreement_between_queue_profile_and_capacity(self):
        with rig() as (scan, _, profile, _, node, *_):
            (node/"queue"/"physical_block_size").write_text("4096\n")
            self.assertFalse(scan().rows)
            rows = scan((replace(profile, physical=4096),)).rows
            self.assertEqual(len(rows), 1)
            disk = rows[0].drive.target
            self.assertEqual((disk.logical, disk.physical), (512, 4096))
        page = bytearray(PAGES[-1])
        page[13] = 3
        drive = replace(SELECTED, target=replace(SELECTED.target, physical=4096))
        self.assertEqual(identify(drive, PAGES[:-1]+(bytes(page),)).logical, 512)
        for index, value in ((12, 3), (13, 0), (13, 0x13), (15, 1)):
            bad = bytearray(page)
            bad[index] = value
            with self.subTest(index=index, value=value), self.assertRaises(ValueError):
                identify(drive, PAGES[:-1]+(bytes(bad),))

    def test_512e_direct_session_leaves_alignment_visible(self):
        with trial(unit=512, physical=4096, blocks=128) as (order, image, root, *_):
            s = run(order, prepare(order, "verify", tail=True))
            self.assertEqual(s.decision().grade, "PASS")
            self.assertEqual(s.plan.target.physical, 4096)
            self.assertEqual(replay(root, s.journal_witness).history.principal_bytes, 65536)

    def test_native_units_cross_the_direct_worker_and_replay(self):
        for unit in (512, 1024, 2048, 4096, 8192, 16384, 32768, 65536):
            with self.subTest(unit=unit), trial(unit=unit, blocks=129) as row:
                order, image, directory, *_ = row
                s = run(order, prepare(order, "verify", tail=True))
                self.assertEqual(s.decision().grade, "PASS")
                self.assertEqual(s.surface.coverage.count("compared"), 129)
                self.assertEqual(image.stat().st_size, unit*129)
                history = replay(directory, s.journal_witness).history
                self.assertEqual(history.principal_bytes, unit*129)
                self.assertEqual(history.sample_bytes, unit*2)

    def test_invalid_unit_or_unconfirmed_protection_stays_observation_only(self):
        for bad in (False, 0, -1, 256, 520, 528, 768, 1024.0, 1 << 61):
            d = replace(HDD, logical=bad)
            with self.subTest(bad=bad):
                self.assertTrue(plan(d, ORDER, RULES).transfer)
        protected = replace(HDD, logical=2048, pi=2)
        self.assertTrue(plan(protected, ORDER, RULES).transfer)
        confirmed = replace(protected, io_pi=2)
        self.assertIsNone(plan(confirmed, ORDER, RULES,
                               layout=LayoutObservation(confirmed, LayoutState.BLANK)).transfer)
