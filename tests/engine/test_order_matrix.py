"""A01–A04/A07–A13/A19–A21. Admission and completion are separate assertions."""
from collections import Counter
from dataclasses import replace
from itertools import product
from unittest import TestCase

from .bench import Bench, HDD, SSD, ORDER, Report
from .test_decisions import profile
from disktest.model import SelfTestOutcome, SelfTestReceipt


def expected(media, order, labelled):
    """Independent table of the current fixture policy, without engine imports."""
    operation = order.long_step
    if operation == "auto":
        operation = "read" if media == "ssd" else "write"
    if media == "hdd" and (order.scratch or order.discard):
        return "transfer"
    if operation in ("read", "smart") and labelled and not order.scratch:
        return "transfer"
    if media == "ssd" and operation in ("write", "verify") and (order.scratch or order.discard):
        return "transfer"
    return {"read":"read", "verify":"pattern", "write":"zero", "smart":None}[operation]


def addresses(spans):
    return Counter(block for lo, hi in spans for block in range(lo, hi))


class OrderMatrix(TestCase):
    def run_order(self, target, order, labelled, window, busy):
        wanted = expected(target.media, order, labelled)
        bench = Bench(target)
        bench.layout = labelled
        bench.admit(order, profile(target.media, allow_firmware_long_step=True))
        if wanted == "transfer":
            self.assertTrue(bench.plan.transfer)
            self.assertEqual(bench.calls, [])
            self.assertFalse(hasattr(bench, "session"))
            return "transfer"
        self.assertIsNone(bench.plan.transfer)
        owner = bench.session
        attempts = Counter()
        for _ in range(110):
            choice = owner.choose(bench.now)
            name = choice.method
            if name == "review":
                break
            if name == "wait":
                self.assertGreater(choice.wake, bench.now)
                bench.now = choice.wake
                continue
            limit = None
            if window and name in (wanted, "readback") and choice.span is not None:
                limit = min(window, choice.span[1]-choice.span[0])
            t = owner.launch(choice, target, bench.now, limit=limit)
            attempts[name] += 1
            if name == "extended-self-test":
                receipt = Report(target, "ok", self_test=SelfTestReceipt(t, SelfTestOutcome.PASSED))
            elif busy and attempts[name] == 1:
                receipt = Report(target, "busy")
            else:
                receipt = bench.perform(t.action)
            owner.settle(t, receipt, bench.now)
        else:
            self.fail("unsettled within the test horizon %s" % (owner.decision(),))
        self.assertEqual(owner.decision().grade, "PASS")
        self.assertEqual(bench.layout, False)
        self.assertEqual(bench.discarded, order.discard)
        self.assertFalse(bench.pending)
        self.assertEqual(bench.spans("write"), [(0, 1)])
        self.assertEqual(bench.spans("compare"), [(0, 1)])
        self.assertEqual(attempts["extended-self-test"], int(order.long_step == "smart" or order.extended_self_test))
        self.assertEqual(len(bench.spans("label")), int(order.scratch))
        self.assertEqual(len(bench.spans("clear")), int(order.scratch))
        whole = Counter(range(target.blocks))
        for method in ("zero", "pattern", "readback"):
            required = method == wanted or (method == "readback" and wanted == "pattern")
            self.assertEqual(addresses(bench.spans(method)), whole if required else Counter())
        if wanted == "read":
            self.assertEqual(addresses(bench.spans("read")), whole)
        self.assertEqual(bench.calls[-1][0], "post")
        return "pass"

    def test_6400_individually_predicted_order_and_provider_combinations(self):
        tally = Counter()
        for options in product((HDD, SSD), (512, 4096), (1, 2, 7, 16, 32),
                               ("read", "write", "verify", "auto", "smart"),
                               (True, False), (True, False), (True, False), (True, False),
                               (0, 3), (False, True)):
            base, unit, blocks, mode, label, scratch, discard, extra, window, busy = options
            disk = replace(base, logical=unit, blocks=blocks, extended_self_test_supported=True)
            order = replace(ORDER, scratch=scratch, discard=discard, long_step=mode, extended_self_test=extra)
            with self.subTest(options=options):
                tally[self.run_order(disk, order, label, window, busy)] += 1
        self.assertEqual(tally, {"transfer":4000, "pass":2400})
