"""A02/A04/A07–A09/A11/A20. End effects require explicit attachment support."""
from dataclasses import replace
from unittest import TestCase

from .bench import Bench, GOOD, HDD, ORDER, RULES, SSD
from disktest.model import LayoutObservation, LayoutState
from disktest.report import lines
from disktest.echo import Echo, CONCISE
from disktest.policy import plan
from disktest.records import Preview


def prepare(target, *, discard=False):
    return plan(target, replace(ORDER, discard=discard), RULES,
                layout=LayoutObservation(target, LayoutState.BLANK))


class CapabilityScope(TestCase):
    def test_a_generic_eligible_route_cannot_prove_protected_io(self):
        self.assertFalse(prepare(HDD).transfer)
        for pi in (1, 2, 3):
            disk = replace(HDD, pi=pi)
            with self.subTest(pi=pi):
                self.assertTrue(prepare(disk).transfer)
                b = Bench(disk)
                b.admit()
                self.assertFalse(hasattr(b, "session"))
                self.assertFalse(b.calls)

    def test_a_readable_ssd_does_not_imply_deallocation_support(self):
        disk = replace(HDD, media="ssd")
        self.assertFalse(prepare(disk).transfer)
        self.assertTrue(prepare(disk, discard=True).transfer)
        self.assertFalse(prepare(SSD, discard=True).transfer)

    def test_provider_facts_have_exact_types_and_are_bound_to_the_approval(self):
        for pi in (1, 2, 3):
            disk = replace(HDD, pi=pi, io_pi=pi)
            self.assertFalse(prepare(disk).transfer)
            for wrong in (True, None, 4, pi % 3 + 1):
                self.assertTrue(prepare(replace(disk, io_pi=wrong)).transfer)
        for bad in (1, None, "true"):
            self.assertTrue(prepare(replace(SSD, discard_supported=bad), discard=True).transfer)
        initial = prepare(SSD)
        other = replace(SSD, discard_supported=False)
        self.assertNotEqual(initial.scope_digest, prepare(other).scope_digest)
        self.assertFalse(SSD.matches(other))
        self.assertFalse(SSD.matches(replace(SSD, io_pi=1)))

    def test_preview_and_export_distinguish_geometry_from_effect_approval(self):
        for requested in (False, True):
            p = prepare(SSD, discard=requested)
            preview = Preview.from_plan("test", p, GOOD)
            human = [line.plain() for line in Echo().rows(preview) if line.detail == CONCISE]
            for content in (human, lines(preview, 1)):
                shown = " ".join(" ".join(content).split())
                self.assertIn("32 blocks of 512 bytes", shown)
                self.assertIn("PI type 2", shown)
                self.assertIn("Discard " + ("required" if requested else "off"), shown)
