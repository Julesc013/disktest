"""W14-01/02. Decide admissible claims and provider equivalents before Start."""
from dataclasses import replace
import json
from unittest import TestCase

from .bench import Bench, HDD, SSD, ORDER, RULES
from disktest.controls import Command, ControlRequest
from disktest.model import LayoutObservation, LayoutState
from disktest.policy import plan


def bindings(**providers):
    return json.dumps(dict(json.loads(RULES), providers=providers))


def route(name):
    return dict(route=name, proof="setup-health", unit="target", effect="observe")


class Procedures(TestCase):
    def test_reordered_equivalent_route_is_retired_without_replacing_the_claim(self):
        order = replace(ORDER, scratch=True)
        b = Bench(SSD)
        b.admit(order, bindings(health=[route("alternate"), route("primary")]))
        b.inject("health", "unsupported")
        b.expect("baseline label activity")
        s = b.session
        self.assertEqual(s.choose(0).route, "alternate")
        b.expect("health")
        self.assertEqual(s.choose(0).route, "primary")
        self.assertIn("setup health", s.decision().missing)
        b.expect("health read clear write flush compare wear verify post review")
        self.assertEqual(s.decision().grade, "PASS")
        self.assertEqual(s.attempts["health"], 2)
        self.assertNotEqual(s.plan.scope_digest, plan(SSD, order, RULES,
                           layout=LayoutObservation(SSD, LayoutState.BLANK)).scope_digest)

    def test_one_route_exhausted_does_not_invent_a_fallback(self):
        b = Bench(SSD)
        b.admit(replace(ORDER, scratch=True), bindings(health=[route("primary")]))
        b.inject("health", "unsupported")
        b.expect("baseline label activity health read clear write flush compare wear verify post")
        s = b.session
        self.assertEqual(s.choose(0).method, "wait")
        self.assertIn("health", s.choose(0).reason)
        self.assertEqual(s.attempts["health"], 1)
        self.assertTrue(s.control(ControlRequest(s.control_revision, None, Command.END)))
        b.expect("review")
        self.assertTrue(s.control(ControlRequest(s.control_revision, None, Command.REOPEN)))
        with self.assertRaisesRegex(PermissionError, "health"):
            s.preview_reopen()
        s.refresh_routes()
        s.approve_reopen(s.preview_reopen())
        b.expect("health post review")
        self.assertEqual(s.decision().grade, "PASS")

    def test_required_route_exhaustion_and_unused_recovery_provider(self):
        for step, obligation in (("verify", "readback"), ("write", "zero"),
                                 ("auto", "compare"), ("auto", "flush"), ("auto", "post")):
            with self.subTest(step=step, obligation=obligation):
                p = plan(HDD, replace(ORDER, long_step=step), bindings(**{obligation: []}))
                self.assertTrue(p.transfer)
                self.assertIn(obligation, p.transfer)
        p = plan(HDD, ORDER, bindings(read=[]))
        self.assertFalse(p.transfer)
        self.assertEqual(p.procedure.routes("read"), ())
        self.assertEqual(p.procedure.end_content, "zero")
        self.assertEqual(p.procedure.principal_bytes, 32 * 512)
        self.assertEqual(plan(HDD, replace(ORDER, long_step="verify"), RULES).procedure.principal_bytes,
                         2 * 32 * 512)

    def test_no_equivalence_by_name_alone(self):
        good = route("primary")
        for overrides in ({"health": [good, good]}, {"health": [dict(good, proof="wear")]},
                          {"health": [dict(good, unit="blocks")]}, {"health": [dict(good, effect="write")]},
                          {"health": [dict(good, route="unreviewed")]}, {"health": [dict(good, extra=True)]},
                          {"unknown": []}, {"read": False}):
            with self.subTest(overrides=overrides), self.assertRaises(ValueError):
                plan(SSD, replace(ORDER, scratch=True), bindings(**overrides))

    def test_revised_order_cannot_change_brand_or_forget_unsettled_restoration(self):
        b = Bench()
        b.admit()
        b.expect("baseline write flush compare")
        s = b.session
        self.assertTrue(s.control(ControlRequest(s.control_revision, None, Command.END)))
        b.expect("verify post review")
        self.assertTrue(s.control(ControlRequest(s.control_revision, None, Command.REOPEN)))
        with self.assertRaises(PermissionError):
            s.preview_reopen(plan(HDD, replace(ORDER, brand="Dell"), RULES))
        self.assertIsNone(s.reopen_preview)
